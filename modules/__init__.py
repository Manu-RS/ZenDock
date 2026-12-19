_EXPORTS = {
    "AlarmController": "modules.alarm_controller",
    "Clock": "modules.clock",
    "ClockSync": "modules.clock_sync",
    "ConfigManager": "modules.config_manager",
    "LedManager": "modules.led_manager",
    "NetManager": "modules.net_manager",
    "OledMenu": "modules.oled_menu",
    "SleepController": "modules.sleep_controller",
    "Sportello": "modules.sportello",
    "StatsBuffer": "modules.stats_buffer",
    "ZenController": "modules.zen_controller",
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name):
    mod_path = _EXPORTS.get(name)
    if mod_path is None:
        raise AttributeError(name)
    mod = __import__(mod_path, None, None, (name,))
    val = getattr(mod, name)
    globals()[name] = val
    return val
