from sensors import PirSensor
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class PIRTest(SensorTest):

    name = "PirSensor (Sensore di Movimento + Debounce)"

    # Configura il pin e il tempo di debounce del sensore PIR
    def __init__(self, pin=config.PIN_PIR, debounce_ms=PirSensor.DEFAULT_DEBOUNCE_MS):
        self._pin = pin
        self._debounce_ms = debounce_ms
        self._sensor = None
        self._print_timer = NonBlockingTimer(400, periodic=True)

    # Inizializza il sensore PIR in polling anti-glitch Wi-Fi
    def setup(self):
        self._sensor = PirSensor(self._pin, debounce_ms=self._debounce_ms)
        self._print_timer.start()
        print(f"PirSensor su pin {self._pin} (debounce={self._debounce_ms}ms). Muoviti davanti al sensore...")

    # Aggiorna il debounce e segnala subito il fronte di movimento (risveglio OLED)
    def run_once(self):
        self._sensor.update()
        raw = self._sensor.raw_value()
        motion = self._sensor.is_motion_detected()
        triggered = self._sensor.motion_triggered()

        if triggered or self._print_timer.is_expired():
            print(f"Raw: {raw} | Movimento: {motion} | Trigger fronte: {triggered}")

        return {"raw": raw, "motion": motion, "triggered": triggered}

    # Polling rapido ogni 20ms per debounce preciso
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    PIRTest().run()
