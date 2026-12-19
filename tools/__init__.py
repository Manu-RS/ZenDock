_EXPORTS = {
    "Debouncer": "tools.debouncer",
    "HysteresisSwitch": "tools.hysteresis_switch",
    "NonBlockingTimer": "tools.non_blocking_timer",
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
