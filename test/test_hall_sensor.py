from sensors import HallSensor
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class HallSensorTest(SensorTest):

    name = "HallSensor (Effetto Hall 49E DO + Debounce)"

    # Configura pin, polarita active_low (False = 1 chiuso / 0 aperto) e tempo di debounce del sensore Hall
    def __init__(
        self,
        pin=config.PIN_HALL_SENSOR,
        active_low=False,
        debounce_ms=HallSensor.DEFAULT_DEBOUNCE_MS,
    ):
        self._pin = pin
        self._active_low = active_low
        self._debounce_ms = debounce_ms
        self._sensor = None
        self._print_timer = NonBlockingTimer(400, periodic=True)

    # Inizializza il sensore Hall in polling con debounce software
    def setup(self):
        self._sensor = HallSensor(
            self._pin,
            active_low=self._active_low,
            debounce_ms=self._debounce_ms,
        )
        self._print_timer.start()
        print(
            f"HallSensor su pin {self._pin} (active_low={self._active_low}, "
            f"debounce={self._debounce_ms}ms). Avvicina un magnete..."
        )

    # Aggiorna il debounce e stampa su ogni cambio stato o periodicamente
    def run_once(self):
        self._sensor.update()
        raw = self._sensor.raw_value()
        closed = self._sensor.is_closed()
        changed = self._sensor.changed()

        if changed or self._print_timer.is_expired():
            stato = "CHIUSO (magnete)" if closed else "APERTO"
            print(f"Raw DO: {raw} | Stato: {stato} | Changed: {changed}")

        return {"raw": raw, "is_closed": closed, "changed": changed}

    # Polling rapido ogni 20ms per far lavorare correttamente il Debouncer
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    HallSensorTest().run()
