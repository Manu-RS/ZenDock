from sensors import Ultrasonic
from test.base_test import SensorTest
from test import config


class UltrasonicTest(SensorTest):

    name = "Ultrasonic (HC-SR04)"

    # Configura i pin TRIG ed ECHO del sensore ad ultrasuoni
    def __init__(self, trig_pin=config.PIN_ULTRASONIC_TRIG, echo_pin=config.PIN_ULTRASONIC_ECHO, samples=3):
        self._trig_pin = trig_pin
        self._echo_pin = echo_pin
        self._samples = samples
        self._sensor = None

    # Inizializza il sensore ad ultrasuoni HC-SR04
    def setup(self):
        self._sensor = Ultrasonic(self._trig_pin, self._echo_pin)
        print(f"HC-SR04 inizializzato (TRIG={self._trig_pin}, ECHO={self._echo_pin}).")

    # Misura la distanza in centimetri e millimetri
    def run_once(self):
        distance_cm = self._sensor.read_distance_cm(samples=self._samples)
        if distance_cm is None:
            print("Distanza: fuori portata / timeout")
            return None

        distance_mm = round(distance_cm * 10.0, 1)
        near = distance_cm <= 15.0
        print(f"Distanza: {distance_cm:6.1f} cm ({distance_mm:7.1f} mm) | Vicino (<=15cm): {near}")
        return distance_cm

    # Esegue letture ogni 300ms
    def run(self, duration_ms=None, interval_ms=300):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    UltrasonicTest().run()
