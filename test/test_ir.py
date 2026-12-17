from sensors import IR
from test.base_test import SensorTest
from test import config


class IRTest(SensorTest):

    name = "IR (Sensori Infrarossi)"

    # Configura uno o più pin IR da testare (default: entrambi PIN_IR1 e PIN_IR2 di main.py)
    def __init__(self, pins=(config.PIN_IR1, config.PIN_IR2), active_low=True, analog=False):
        if isinstance(pins, int):
            self._pins = (pins,)
        else:
            self._pins = tuple(pins)
        self._active_low = active_low
        self._analog = analog
        self._sensors = []

    # Inizializza tutti i sensori IR configurati
    def setup(self):
        self._sensors = [
            IR(pin, active_low=self._active_low, analog=self._analog)
            for pin in self._pins
        ]
        print(f"Sensori IR inizializzati sui pin {self._pins}. Avvicina un oggetto...")

    # Legge lo stato di ciascun sensore IR e stampa se rileva un ostacolo
    def run_once(self):
        parts = []
        results = []
        for idx, (pin, sensor) in enumerate(zip(self._pins, self._sensors), 1):
            raw = sensor.read_raw()
            detected = sensor.is_detected()
            parts.append(f"IR{idx}(pin {pin}): raw={raw} rilevato={detected}")
            results.append((raw, detected))

        print(" | ".join(parts))
        return results

    # Monitora i sensori IR ogni 200ms
    def run(self, duration_ms=None, interval_ms=200):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Rilascia eventuali interrupt su tutti i sensori IR
    def teardown(self):
        for sensor in self._sensors:
            sensor.deinit()
        self._sensors = []


if __name__ == "__main__":
    IRTest().run()
