import gc


def _boot_wlan():
    gc.collect()
    try:
        import network
        try:
            ap = network.WLAN(network.AP_IF)
            if ap.active():
                ap.active(False)
        except Exception:
            pass
        w = network.WLAN(network.STA_IF)
        if not w.active():
            w.active(True)
        return w
    except Exception:
        return None


_EARLY_WLAN = _boot_wlan()
del _boot_wlan
gc.collect()

for _m in (
    "modules.oled_menu",
    "modules.net_manager",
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
    "modules.app",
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
    if hasattr(gc, "mem_free"):
        print("ZenDock boot - RAM libera:", gc.mem_free(), "byte")
    app = ZenDockApp(wlan=_EARLY_WLAN)
    if hasattr(gc, "mem_free"):
        print("ZenDock pronto - RAM libera:", gc.mem_free(), "byte")
    app.run()
