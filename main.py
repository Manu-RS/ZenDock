import gc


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

from modules.app import ZenDockApp  # noqa: E402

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
