from time import sleep_ms
from sensors import StepMotor
from test.base_test import SensorTest
from test import config


class StepMotorTest(SensorTest):

    name = "StepMotor (Motore Passo-Passo Non Bloccante)"

    # Configura i 4 pin del motore passo-passo, velocita e angolo di test
    def __init__(self, pins=config.PIN_STEPPER, delay=0.003, half_step=False, test_degrees=90):
        self._pins = pins
        self._delay = delay
        self._half_step = half_step
        self._test_degrees = test_degrees
        self._motor = None

    # Inizializza il motore passo-passo con le bobine spente
    def setup(self):
        self._motor = StepMotor(self._pins, delay=self._delay, half_step=self._half_step)

    # Avanza il motore non bloccante fino al completamento della corsa
    def _wait_motor(self):
        while self._motor.is_moving():
            self._motor.update()
            sleep_ms(1)

    # Ruota in senso orario e poi torna indietro in senso antiorario spegnendo le bobine
    def run_once(self):
        print(f"1. Rotazione oraria (CW) non bloccante di {self._test_degrees}°...")
        self._motor.rotate_degrees(self._test_degrees, direction=StepMotor.CW, auto_off=True)
        self._wait_motor()
        sleep_ms(400)

        print(f"2. Rotazione antioraria (CCW) non bloccante di {self._test_degrees}°...")
        self._motor.rotate_degrees(self._test_degrees, direction=StepMotor.CCW, auto_off=True)
        self._wait_motor()
        sleep_ms(300)

        print(
            f"Sequenza StepMotor completata (posizione netta: {self._motor.get_position_steps()} passi)."
        )
        return True

    # Esegue la sequenza del motore una volta (o in ciclo se repeat=True)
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

    # Garantisce che tutte le bobine vengano spente al termine del test
    def teardown(self):
        if self._motor is not None:
            self._motor.deinit()
            self._motor = None


if __name__ == "__main__":
    StepMotorTest().run()
