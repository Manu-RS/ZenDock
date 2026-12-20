import gc
import json


def _boot_wlan():
    gc.collect()
    try:
        import network
        w = network.WLAN(network.STA_IF)
        if not w.active():
            w.active(True)
        ssid = None
        try:
            with open("wifi.json", "r") as fp:
                nets = json.load(fp).get("networks", [])
            if nets and nets[0].get("ssid"):
                ssid = str(nets[0]["ssid"])
                pw = str(nets[0].get("password", ""))
                if not w.isconnected():
                    print("[boot] WiFi ->", ssid)
                    w.connect(ssid, pw)
        except Exception as e:
            print("[boot] WiFi init:", e)
        return (w, ssid)
    except Exception:
        return (None, None)


_EARLY_WLAN, _EARLY_SSID = _boot_wlan()
del _boot_wlan
gc.collect()

for _m in (
    "modules.oled_menu",
    "modules.net_manager",
    "modules.app",
    "modules.zen_controller",
    "modules.config_manager",
    "modules.alarm_controller",
    "sensors.buzzer",
    "modules.clock",
    "modules.clock_sync",
    "modules.stats_buffer",
    "modules.sportello",
    "sensors.led",
    "sensors.step_motor",
    "modules.sleep_controller",
    "driver.ssd1306",
    "sensors.gy2561",
    "sensors.mpu6050",
    "modules.led_manager",
    "sensors.rotary_encoder",
    "sensors.servo",
    "sensors.pir_sensor",
    "sensors.ultrasonic",
    "sensors.ir_dock",
    "sensors.dht22",
    "sensors.hall_sensor",
):
    try:
        __import__(_m)
    except MemoryError as _e:
        if hasattr(gc, "mem_free"):
            print("OOM su", _m, "RAM libera:", gc.mem_free())
        raise _e
    gc.collect()

del _m
from modules.app import ZenDockApp  # noqa: E402

gc.collect()

if __name__ == "__main__":
    import machine
    if hasattr(machine, "reset_cause"):
        print("Reset cause:", machine.reset_cause())
    if hasattr(gc, "mem_free"):
        print("ZenDock boot - RAM libera:", gc.mem_free(), "byte")
    app = ZenDockApp(wlan=_EARLY_WLAN, initial_ssid=_EARLY_SSID)
    if hasattr(gc, "mem_free"):
        print("ZenDock pronto - RAM libera:", gc.mem_free(), "byte")
    try:
        import esp32
        info = esp32.idf_heap_info(esp32.HEAP_DATA)
        print("IDF C-heap free:", sum(x[1] for x in info), "max_blk:", max(x[2] for x in info))
    except Exception:
        pass
    app.run()
