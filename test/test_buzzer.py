from time import sleep_ms
from sensors import Buzzer
from test.base_test import SensorTest
from test import config


class BuzzerTest(SensorTest):

    name = "Buzzer"

    # Configura il pin del buzzer da testare
    def __init__(self, pin=config.PIN_BUZZER):
        self._pin = pin
        self._buzzer = None

    # Inizializza il buzzer sul pin configurato
    def setup(self):
        self._buzzer = Buzzer(self._pin)

    # Esegue una sequenza di test: tono bloccante, tono asincrono, melodia e mute
    def run_once(self):
        print("1. Tono singolo 440Hz (250ms)...")
        self._buzzer.play_tone(250, frequency=440)
        sleep_ms(150)

        print("2. Tono asincrono 880Hz (250ms)...")
        self._buzzer.play_tone_async(250, frequency=880)
        sleep_ms(350)

        print("3. Melodia di prova (C4 E4 G4 C5)...")
        self._buzzer.play_melody("C4:150 E4:150 G4:150 C5:300")
        sleep_ms(150)

        print("4. Verifica modalità mute...")
        self._buzzer.set_muted(True)
        self._buzzer.play_tone(100, frequency=1000)
        self._buzzer.set_muted(False)
        print("Sequenza buzzer completata.")
        return True

    # Esegue la sequenza del buzzer una volta (o in ciclo se repeat=True)
    def run(self, duration_ms=None, interval_ms=1000, repeat=False):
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

    # Ferma il suono e rilascia PWM e Timer
    def teardown(self):
        if self._buzzer is not None:
            self._buzzer.deinit()
            self._buzzer = None


if __name__ == "__main__":
    BuzzerTest().run()
