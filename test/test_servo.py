from time import sleep_ms
from sensors import Servo
from test.base_test import SensorTest
from test import config


class ServoTest(SensorTest):

    name = "Servo (Servomotore)"

    # Configura pin e ritardo tra le posizioni di test del servomotore
    def __init__(self, pin=config.PIN_SERVO, step_delay_ms=600):
        self._pin = pin
        self._step_delay_ms = step_delay_ms
        self._servo = None

    # Inizializza il servomotore in posizione centrale (90°)
    def setup(self):
        self._servo = Servo(self._pin, initial_degree=90)

    # Esegue una sequenza di movimento su 0°, 90°, 180°, incremento relativo e ritorno a 90°
    def run_once(self):
        print("1. Spostamento a 0° (min)...")
        self._servo.move_to_min()
        print(f"   Angolo attuale: {self._servo.get_degree()}°")
        sleep_ms(self._step_delay_ms)

        print("2. Spostamento a 90° (centro)...")
        self._servo.move_center()
        print(f"   Angolo attuale: {self._servo.get_degree()}°")
        sleep_ms(self._step_delay_ms)

        print("3. Spostamento a 180° (max)...")
        self._servo.move_to_max()
        print(f"   Angolo attuale: {self._servo.get_degree()}°")
        sleep_ms(self._step_delay_ms)

        print("4. Spostamento relativo di -45° e ritorno al centro...")
        self._servo.move_by(-45)
        print(f"   Angolo attuale: {self._servo.get_degree()}°")
        sleep_ms(self._step_delay_ms)

        self._servo.move_center()
        print(f"   Angolo finale: {self._servo.get_degree()}°")
        return self._servo.get_degree()

    # Esegue la sequenza del servo una volta (o in ciclo se repeat=True)
    def run(self, duration_ms=None, interval_ms=500, repeat=False):
        if repeat or duration_ms is not None:
            super().run(duration_ms=duration_ms, interval_ms=interval_ms)
            return

        print(f"=== Avvio test: {self.name} ===")
        self.setup()
        try:
            self.run_once()
        except KeyboardInterrupt:
            print(f"\nTest {self.name} interrotto dall'utente.")
        finally:
            self.teardown()
            print(f"=== Fine test: {self.name} ===")

    # Rilascia la risorsa PWM del servomotore
    def teardown(self):
        if self._servo is not None:
            self._servo.deinit()
            self._servo = None


if __name__ == "__main__":
    ServoTest().run()
