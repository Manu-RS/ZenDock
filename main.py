import gc

# Attiva il Wi-Fi all'avvio, prima degli import, per riservare RAM contigua nell'heap
def _boot_wlan():
    gc.collect()
    try:
        import network
        w = network.WLAN(network.STA_IF)
        if not w.active():
            w.active(True)
        try:
            # Disabilita il risparmio energetico Wi-Fi per evitare latenze/disconnessioni MQTT
            w.config(pm=w.PM_NONE)
        except Exception:
            pass
        return w
    except Exception:
        return None


_EARLY_WLAN = _boot_wlan()
# Funzione non più necessaria dopo il boot: rimossa dalla RAM con gc.collect()
del _boot_wlan
gc.collect()


from modules.app import ZenDockApp

gc.collect()

# stampa la causa dell'ultimo reset, crea ZenDockApp con il Wi-Fi già acceso,
# pulisce la RAM e avvia il loop principale con app.run()
if __name__ == "__main__":
    import machine
    if hasattr(machine, "reset_cause"):
        print("Reset cause:", machine.reset_cause())
    app = ZenDockApp(wlan=_EARLY_WLAN)
    gc.collect()
    app.run()