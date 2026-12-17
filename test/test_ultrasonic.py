from sensors import Ultrasonic
from test.base_test import SensorTest
from test import config


class UltrasonicTest(SensorTest):

    name = "Ultrasonic (HC-SR04 Mediana + Rilevamento Mano)"

    # Configura i pin TRIG/ECHO e la soglia di rilevamento mano
    def __init__(
        self,
        trig_pin=config.PIN_ULTRASONIC_TRIG,
        echo_pin=config.PIN_ULTRASONIC_ECHO,
        hand_threshold_cm=Ultrasonic.DEFAULT_HAND_CM,
    ):
        self._trig_pin = trig_pin
        self._echo_pin = echo_pin
        self._hand_threshold_cm = hand_threshold_cm
        self._sensor = None

    # Inizializza il sensore ad ultrasuoni HC-SR04 non bloccante
    def setup(self):
        self._sensor = Ultrasonic(
            self._trig_pin,
            self._echo_pin,
            hand_threshold_cm=self._hand_threshold_cm,
        )
        print(
            f"HC-SR04 inizializzato (TRIG={self._trig_pin}, ECHO={self._echo_pin}, "
            f"soglia mano={self._hand_threshold_cm:.1f}cm)."
        )

    # Aggiorna il filtro mediano e stampa distanza e stato passaggio mano
    def run_once(self):
        self._sensor.update()
        distance_cm = self._sensor.get_distance_cm()
        near = self._sensor.is_hand_near()
        triggered = self._sensor.hand_triggered()

        if distance_cm is None:
            print("Distanza: fuori portata / timeout | Mano vicina: False")
        else:
            print(
                f"Distanza (mediana): {distance_cm:6.1f} cm | "
                f"Mano vicina: {near} | Trigger gesto: {triggered}"
            )
        return {"distance_cm": distance_cm, "hand_near": near, "hand_triggered": triggered}

    # Campiona ogni 120ms in linea con Ultrasonic.DEFAULT_SAMPLE_MS
    def run(self, duration_ms=None, interval_ms=Ultrasonic.DEFAULT_SAMPLE_MS):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    UltrasonicTest().run()
