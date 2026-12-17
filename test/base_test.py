from time import sleep_ms, ticks_ms, ticks_diff


class SensorTest:

    name = "SensorTest"

    # Prepara le risorse hardware del sensore prima di avviare il test
    def setup(self):
        raise NotImplementedError("Subclasses must implement setup().")

    # Esegue una singola lettura o un singolo ciclo di verifica del sensore
    def run_once(self):
        raise NotImplementedError("Subclasses must implement run_once().")

    # Rilascia in sicurezza tutte le risorse hardware usate dal test
    def teardown(self):
        pass

    # Avvia il test in loop continuo (o per una durata fissa) con pulizia garantita
    def run(self, duration_ms=None, interval_ms=500):
        print(f"=== Avvio test: {self.name} ===")
        if duration_ms is None:
            print("Premi Ctrl+C per interrompere il test.")

        self.setup()
        start_ms = ticks_ms()

        try:
            while True:
                self.run_once()

                if duration_ms is not None and ticks_diff(ticks_ms(), start_ms) >= duration_ms:
                    break

                if interval_ms > 0:
                    sleep_ms(interval_ms)
        except KeyboardInterrupt:
            print(f"\nTest {self.name} interrotto dall'utente.")
        finally:
            self.teardown()
            print(f"=== Fine test: {self.name} ===")
