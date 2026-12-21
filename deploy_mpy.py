"""Assembla i moduli ZenDock in un unico bundle compatto zendock_fw.mpy (mpy-cross -O3)
e lo carica su ESP32 via mpremote.

Lascia intatta l'architettura modulare del repository (tools/, sensors/, modules/, driver/),
ma su ESP32 elimina l'overhead di ~30-40 KB dovuto a 29 dizionari di modulo e tabelle QSTR
duplicate, lasciando libero lo heap C ESP-IDF per Wi-Fi, ARP, NTP e MQTT.

Uso:
  1. Installa mpy-cross nel .venv (una sola volta):
       .\\.venv\\Scripts\\pip.exe install mpy-cross
  2. Compila e carica su ESP32 (es. COM4):
       .\\.venv\\Scripts\\python.exe deploy_mpy.py --port COM4
  3. Solo build locale in build_mpy/:
       .\\.venv\\Scripts\\python.exe deploy_mpy.py --build-only
"""

import argparse
import ast
import os
import shutil
import subprocess
import sys

BUILD_DIR = "build_mpy"

# Ordine topologico stretto (dipendenze prima dei consumer)
SOURCE_ORDER = (
    "tools/non_blocking_timer.py",
    "tools/debouncer.py",
    "tools/hysteresis_switch.py",
    "driver/ssd1306.py",
    "sensors/buzzer.py",
    "sensors/dht22.py",
    "sensors/gy2561.py",
    "sensors/hall_sensor.py",
    "sensors/ir_dock.py",
    "sensors/led.py",
    "sensors/mpu6050.py",
    "sensors/pir_sensor.py",
    "sensors/rotary_encoder.py",
    "sensors/servo.py",
    "sensors/step_motor.py",
    "sensors/ultrasonic.py",
    "modules/config_manager.py",
    "modules/stats_buffer.py",
    "modules/led_manager.py",
    "modules/sportello.py",
    "modules/clock.py",
    "modules/clock_sync.py",
    "modules/net_manager.py",
    "modules/zen_controller.py",
    "modules/alarm_controller.py",
    "modules/sleep_controller.py",
    "modules/oled_menu.py",
    "modules/app.py",
)

SKIP_CLASSES = {"SSD1306_SPI"}
INTERNAL_PREFIXES = ("tools.", "sensors.", "modules.", "driver.")

BUNDLE_HEADER = """import gc
import json
import math
import os
import select
import socket
import struct
import time
import dht
import framebuf
import machine
from machine import Pin, PWM, SoftI2C, time_pulse_us
from micropython import const
from time import sleep_us
"""

BUNDLE_MAIN = """import gc


def _idf_mem(tag):
    try:
        import esp32
        info = esp32.idf_heap_info(esp32.HEAP_DATA)
        print(tag, "py_used:", gc.mem_alloc(), "py_free:", gc.mem_free(),
              "idf_free:", sum(x[1] for x in info), "idf_blk:", max(x[2] for x in info))
    except Exception:
        pass


def _boot_wlan():
    gc.collect()
    try:
        import network
        w = network.WLAN(network.STA_IF)
        if not w.active():
            w.active(True)
        try:
            w.config(pm=w.PM_NONE)
        except Exception:
            pass
        return w
    except Exception:
        return None


_idf_mem("[mem boot]")
_EARLY_WLAN = _boot_wlan()
del _boot_wlan
gc.collect()
_idf_mem("[mem wlan]")

from zendock_fw import ZenDockApp  # noqa: E402

gc.collect()
_idf_mem("[mem post-imp]")

if __name__ == "__main__":
    import machine
    if hasattr(machine, "reset_cause"):
        print("Reset cause:", machine.reset_cause())
    app = ZenDockApp(wlan=_EARLY_WLAN)
    gc.collect()
    _idf_mem("[mem pronto]")
    app.run()
"""


def find_mpy_cross():
    venv_dir = os.path.dirname(sys.executable)
    for name in ("mpy-cross.exe", "mpy-cross"):
        cand = os.path.join(venv_dir, name)
        if os.path.exists(cand):
            return [cand]
    found = shutil.which("mpy-cross")
    if found:
        return [found]
    return [sys.executable, "-m", "mpy_cross"]


def _strip_internal_imports(source_lines):
    out = []
    for line in source_lines:
        stripped = line.strip()
        if stripped.startswith("from ") and any(
            stripped.startswith("from " + p) for p in INTERNAL_PREFIXES
        ):
            continue
        out.append(line)
    return out


def _optimize_bundle_ast(bundle_code):
    tree = ast.parse(bundle_code, filename="zendock_fw.py")

    # 1. Rimuove docstring e messaggi lunghi di eccezione (>14 char)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                node.body.pop(0)
                if not node.body:
                    node.body.append(ast.Pass())
        elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            if (
                len(node.exc.args) == 1
                and isinstance(node.exc.args[0], ast.Constant)
                and isinstance(node.exc.args[0].value, str)
                and len(node.exc.args[0].value) > 14
            ):
                node.exc.args = []

    # Classi coinvolte in ereditarieta (da non toccare con inline/rename)
    inh_classes = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.bases:
            inh_classes.add(node.name)
            for b in node.bases:
                if isinstance(b, ast.Name):
                    inh_classes.add(b.id)

    # 2. Inline costanti scalari di classe (int/float/str/bool) mai riassegnate
    mutated_attrs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Attribute):
                    mutated_attrs.add(t.attr)
                elif isinstance(t, (ast.Tuple, ast.List)):
                    for el in t.elts:
                        if isinstance(el, ast.Attribute):
                            mutated_attrs.add(el.attr)

    cls_consts = {}
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef) or cls.name in inh_classes:
            continue
        consts = {}
        for item in cls.body:
            if (
                isinstance(item, ast.Assign)
                and len(item.targets) == 1
                and isinstance(item.targets[0], ast.Name)
                and isinstance(item.value, ast.Constant)
                and isinstance(item.value.value, (int, float, str, bool))
            ):
                cname = item.targets[0].id
                if cname not in mutated_attrs and not cname.startswith("__"):
                    consts[cname] = item.value.value
        if consts:
            cls_consts[cls.name] = consts

    class _InlineConsts(ast.NodeTransformer):
        def __init__(self):
            self.cur_cls = None
            self.in_func_body = False

        def visit_ClassDef(self, node):
            prev = self.cur_cls
            prev_f = self.in_func_body
            self.cur_cls = node.name
            self.in_func_body = False
            self.generic_visit(node)
            self.cur_cls = prev
            self.in_func_body = prev_f
            return node

        def visit_FunctionDef(self, node):
            # Default args sono valutati nello scope della classe!
            node.args.defaults = [self.visit(d) for d in node.args.defaults]
            node.args.kw_defaults = [self.visit(d) if d is not None else None for d in node.args.kw_defaults]
            prev_f = self.in_func_body
            self.in_func_body = True
            node.body = [self.visit(s) for s in node.body]
            self.in_func_body = prev_f
            return node

        def visit_Name(self, node):
            if (
                not self.in_func_body
                and isinstance(node.ctx, ast.Load)
                and self.cur_cls in cls_consts
                and node.id in cls_consts[self.cur_cls]
            ):
                return ast.copy_location(ast.Constant(cls_consts[self.cur_cls][node.id]), node)
            return node

        def visit_Attribute(self, node):
            self.generic_visit(node)
            if isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name):
                owner = node.value.id
                if owner == "self" and self.cur_cls in cls_consts and node.attr in cls_consts[self.cur_cls]:
                    return ast.copy_location(ast.Constant(cls_consts[self.cur_cls][node.attr]), node)
                if owner in cls_consts and node.attr in cls_consts[owner]:
                    return ast.copy_location(ast.Constant(cls_consts[owner][node.attr]), node)
            return node

    tree = _InlineConsts().visit(tree)

    # Rimuove le assegnazioni di classe non piu referenziate altrove (ne' attr ne' Name Load)
    remaining_refs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    remaining_refs.update(
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    )
    for cls in tree.body:
        if isinstance(cls, ast.ClassDef) and cls.name in cls_consts:
            consts = cls_consts[cls.name]
            cls.body = [
                item for item in cls.body
                if not (
                    isinstance(item, ast.Assign)
                    and len(item.targets) == 1
                    and isinstance(item.targets[0], ast.Name)
                    and item.targets[0].id in consts
                    and item.targets[0].id not in remaining_refs
                )
            ]

    # 3. Rimozione metodi non raggiungibili da ZenDockApp (punto fisso)
    roots = {
        "run", "step", "deinit", "perform_soft_reset",
        "show", "poweroff", "poweron", "contrast", "invert",
        "rotate", "write_cmd", "write_data", "init_display",
        "fill", "text", "rect", "fill_rect", "hline", "vline", "line", "pixel",
    }
    for _ in range(12):
        used = set(roots)
        for cls in tree.body:
            if isinstance(cls, ast.ClassDef):
                for n in ast.walk(cls):
                    if isinstance(n, ast.Attribute):
                        used.add(n.attr)
                    elif isinstance(n, ast.Name):
                        used.add(n.id)
                    elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                        used.add(n.value)
        changed = False
        for cls in tree.body:
            if isinstance(cls, ast.ClassDef):
                new_body = []
                for item in cls.body:
                    if isinstance(item, ast.FunctionDef) and not item.name.startswith("__") and item.name not in used:
                        changed = True
                    else:
                        new_body.append(item)
                cls.body = new_body
        if not changed:
            break

    # 4. Compattazione nomi privati (_foo -> _0, _1...) riutilizzando gli stessi QSTR tra tutte le classi
    str_lits = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    ext_priv = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and n.attr.startswith("_") and not n.attr.startswith("__"):
            if not (isinstance(n.value, ast.Name) and n.value.id == "self"):
                ext_priv.add(n.attr)

    pool = [f"_{i}" for i in range(64)]
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef) or cls.name in inh_classes:
            continue
        privs = set()
        for n in ast.walk(cls):
            if isinstance(n, ast.FunctionDef) and n.name.startswith("_") and not n.name.startswith("__"):
                privs.add(n.name)
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self":
                if n.attr.startswith("_") and not n.attr.startswith("__"):
                    privs.add(n.attr)
        for item in cls.body:
            if isinstance(item, ast.Assign):
                for t in item.targets:
                    if isinstance(t, ast.Name) and t.id.startswith("_") and not t.id.startswith("__"):
                        privs.add(t.id)
        privs = sorted(p for p in privs if p not in ext_priv and p not in str_lits)
        if not privs or len(privs) > len(pool):
            continue
        mapping = {old: pool[idx] for idx, old in enumerate(privs)}
        for item in cls.body:
            if isinstance(item, ast.Assign):
                for t in item.targets:
                    if isinstance(t, ast.Name) and t.id in mapping:
                        t.id = mapping[t.id]
        for n in ast.walk(cls):
            if isinstance(n, ast.FunctionDef) and n.name in mapping:
                n.name = mapping[n.name]
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" and n.attr in mapping:
                n.attr = mapping[n.attr]

    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n"


def generate_bundle():
    if os.path.exists(BUILD_DIR):
        shutil.rmtree(BUILD_DIR)
    os.makedirs(BUILD_DIR)

    parts = [BUNDLE_HEADER]
    total_src = 0

    for rel_path in SOURCE_ORDER:
        with open(rel_path, "r", encoding="utf-8") as fp:
            src = fp.read()
        total_src += len(src.encode("utf-8"))
        lines = src.splitlines()
        tree = ast.parse(src, filename=rel_path)

        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.ClassDef) and node.name in SKIP_CLASSES:
                continue
            chunk = lines[node.lineno - 1:node.end_lineno]
            if rel_path == "modules/app.py":
                chunk = _strip_internal_imports(chunk)
            parts.append("\n".join(chunk))

    raw_code = "\n\n".join(parts) + "\n"
    bundle_code = _optimize_bundle_ast(raw_code)
    bundle_py = os.path.join(BUILD_DIR, "zendock_fw.py")
    with open(bundle_py, "w", encoding="utf-8") as fp:
        fp.write(bundle_code)

    # Verifica sintattica immediata del bundle Python generato
    compile(bundle_code, bundle_py, "exec")

    with open(os.path.join(BUILD_DIR, "main.py"), "w", encoding="utf-8") as fp:
        fp.write(BUNDLE_MAIN)

    if os.path.exists("wifi.json"):
        shutil.copy2("wifi.json", os.path.join(BUILD_DIR, "wifi.json"))

    print(f"Bundle generato: {bundle_py} ({len(bundle_code.encode('utf-8'))} B da {len(SOURCE_ORDER)} file, {total_src} B originali)")
    return bundle_py


def compile_mpy(bundle_py):
    mpy_cmd = find_mpy_cross()
    bundle_mpy = os.path.join(BUILD_DIR, "zendock_fw.mpy")
    res = subprocess.run(mpy_cmd + ["-O3", "-o", bundle_mpy, bundle_py], capture_output=True, text=True)
    if res.returncode != 0:
        print(f"ERRORE compilazione {bundle_py}:\n{res.stderr or res.stdout}")
        sys.exit(1)
    print(f"Compilato {bundle_mpy}: {os.path.getsize(bundle_mpy)} B (.mpy -O3)")
    return bundle_mpy


def deploy_esp32(port, bundle_mpy):
    mpremote = [sys.executable, "-m", "mpremote", "connect", port]

    clean_code = (
        "import os\n"
        "for d in ('tools','sensors','modules','driver'):\n"
        "  try:\n"
        "    for f in os.listdir(d):\n"
        "      os.remove(d + '/' + f)\n"
        "    os.rmdir(d)\n"
        "  except OSError:\n"
        "    pass\n"
        "for f in ('zendock_fw.py','zendock_fw.mpy'):\n"
        "  try: os.remove(f)\n"
        "  except OSError: pass\n"
    )
    print(f"Pulizia vecchi moduli su {port}...")
    subprocess.run(mpremote + ["exec", clean_code], check=True)

    print(f"Upload zendock_fw.mpy e main.py su {port}...")
    subprocess.run(mpremote + ["fs", "cp", bundle_mpy, ":zendock_fw.mpy"], check=True)
    subprocess.run(mpremote + ["fs", "cp", os.path.join(BUILD_DIR, "main.py"), ":main.py"], check=True)
    wifi_local = os.path.join(BUILD_DIR, "wifi.json")
    if os.path.exists(wifi_local):
        subprocess.run(mpremote + ["fs", "cp", wifi_local, ":wifi.json"], check=True)

    print("Upload completato! Eseguo reset ESP32...")
    subprocess.run(mpremote + ["reset"], check=True)


def main():
    parser = argparse.ArgumentParser(description="Genera bundle zendock_fw.mpy (-O3) e carica su ESP32.")
    parser.add_argument("--port", default="COM4", help="Porta seriale ESP32 (default: COM4)")
    parser.add_argument("--bundle-only", action="store_true", help="Genera solo build_mpy/zendock_fw.py")
    parser.add_argument("--build-only", action="store_true", help="Compila build_mpy/zendock_fw.mpy senza upload")
    args = parser.parse_args()

    bundle_py = generate_bundle()
    if args.bundle_only:
        return
    bundle_mpy = compile_mpy(bundle_py)
    if not args.build_only:
        deploy_esp32(args.port, bundle_mpy)


if __name__ == "__main__":
    main()
