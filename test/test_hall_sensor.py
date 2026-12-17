from sensors import HallSensor
from test.base_test import SensorTest
from test import config


class HallSensorTest(SensorTest):

    name = "HallSensor (Effetto Hall E49)"

    # Configura pin e modalità (digitale di default su GPIO 23, oppure analogica)
    def __init__(self, pin=config.PIN_HALL_SENSOR, analog=False, active_low=True):
        self._pin = pin
        self._analog = analog
        self._active_low = active_low
        self._sensor = None

    # Inizializza il sensore Hall ed esegue la calibrazione in modalità analogica
    def setup(self):
        self._sensor = HallSensor(
            self._pin,
            active_low=self._active_low,
            analog=self._analog,
        )
        if self._analog:
            baseline = self._sensor.calibrate()
            print(f"HallSensor calibrato (baseline ADC={baseline}). Avvicina un magnete...")
        else:
            print(f"HallSensor digitale su pin {self._pin}. Avvicina un magnete...")

    # Legge il valore grezzo e verifica se è presente un campo magnetico
    def run_once(self):
        raw = self._sensor.read_raw(samples=3 if self._analog else 1)
        detected = self._sensor.is_magnet_detected()
        if self._analog:
            delta = self._sensor.read_field_delta()
            print(f"Raw: {raw} | Delta: {delta:+d} | Magnete rilevato: {detected}")
        else:
            print(f"Raw: {raw} | Magnete rilevato: {detected}")
        return (raw, detected)

    # Esegue letture frequenti per rilevare subito il magnete
    def run(self, duration_ms=None, interval_ms=200):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Disattiva eventuali interrupt del sensore Hall
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    HallSensorTest().run()
