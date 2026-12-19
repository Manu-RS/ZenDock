from time import sleep_ms
from sensors import Servo
from test.base_test import SensorTest
from test import config


class ServoTest(SensorTest):

    name = "Servo (Servomotore + Auto-Release PWM)"

    # Configura pin e ritardo tra le posizioni di test del servomotore
    def __init__(self, pin=config.PIN_SERVO, step_delay_ms=700, auto_release_ms=Servo.DEFAULT_RELEASE_MS):
        self._pin = pin
        self._step_delay_ms = step_delay_ms
        self._auto_release_ms = auto_release_ms
        self._servo = None

    # Inizializza il servomotore in posizione centrale (90°) con auto-release PWM attivo
    def setup(self):
        self._servo = Servo(
            self._pin,
            initial_degree=90,
            auto_release_ms=self._auto_release_ms,
        )

    # Attende il completamento dell'auto-release PWM eseguendo update() in polling
    def _wait_release(self):
        elapsed = 0
        while elapsed < self._step_delay_ms:
            self._servo.update()
            sleep_ms(20)
            elapsed += 20

    # Esegue una sequenza di movimento su 0°, 90°, 180°, incremento relativo e ritorno a 90°
    def run_once(self):
        print("1. Spostamento a 0° (min)...")
        self._servo.move_to_min()
        self._wait_release()
        print(f"   Angolo: {self._servo.get_degree()}° | PWM attivo: {self._servo.is_energized()}")

        print("2. Spostamento a 90° (centro)...")
        self._servo.move_center()
        self._wait_release()
        print(f"   Angolo: {self._servo.get_degree()}° | PWM attivo: {self._servo.is_energized()}")

        print("3. Spostamento a 180° (max)...")
        self._servo.move_to_max()
        self._wait_release()
        print(f"   Angolo: {self._servo.get_degree()}° | PWM attivo: {self._servo.is_energized()}")

        print("4. Spostamento relativo di -45° e ritorno al centro...")
        self._servo.move_by(-45)
        self._wait_release()
        print(f"   Angolo: {self._servo.get_degree()}° | PWM attivo: {self._servo.is_energized()}")

        self._servo.move_center()
        self._wait_release()
        print(f"   Angolo finale: {self._servo.get_degree()}° | PWM attivo: {self._servo.is_energized()}")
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
