from sensors import PIR
from test.base_test import SensorTest
from test import config


class PIRTest(SensorTest):

    name = "PIR (Sensore di Movimento)"

    # Configura il pin del sensore di movimento PIR
    def __init__(self, pin=config.PIN_PIR, active_high=True):
        self._pin = pin
        self._active_high = active_high
        self._sensor = None

    # Inizializza il sensore PIR
    def setup(self):
        self._sensor = PIR(self._pin, active_high=self._active_high)
        print(f"PIR inizializzato su pin {self._pin}. Muoviti davanti al sensore...")

    # Legge lo stato del sensore PIR e stampa se viene rilevato movimento
    def run_once(self):
        raw = self._sensor.read_raw()
        motion = self._sensor.is_motion_detected()
        print(f"Raw: {raw} | Movimento rilevato: {motion}")
        return (raw, motion)

    # Esegue letture periodiche ogni 300ms
    def run(self, duration_ms=None, interval_ms=300):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Disattiva eventuali interrupt registrati sul sensore PIR
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    PIRTest().run()
