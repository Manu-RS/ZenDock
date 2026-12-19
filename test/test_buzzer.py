from time import sleep_ms
from sensors import Buzzer
from test.base_test import SensorTest
from test import config


class BuzzerTest(SensorTest):

    name = "Buzzer (Coda Non Bloccante + Melodie)"

    # Configura il pin del buzzer da testare
    def __init__(self, pin=config.PIN_BUZZER):
        self._pin = pin
        self._buzzer = None

    # Inizializza il buzzer sul pin configurato
    def setup(self):
        self._buzzer = Buzzer(self._pin)

    # Avanza la riproduzione non bloccante del buzzer fino al completamento
    def _wait_playback(self):
        while self._buzzer.is_playing():
            self._buzzer.update()
            sleep_ms(10)

    # Esegue una sequenza di test: tono default, beep multiplo, melodie preset e mute
    def run_once(self):
        print(f"1. Tono default {self._buzzer.get_default_frequency()}Hz (250ms)...")
        self._buzzer.play_tone(250)
        self._wait_playback()
        sleep_ms(150)

        print("2. Doppio beep 1200Hz...")
        self._buzzer.play_beep(duration_ms=120, count=2, pause_ms=80, frequency=1200)
        self._wait_playback()
        sleep_ms(150)

        print("3. Melodia preset 'classic'...")
        self._buzzer.play_melody("classic")
        self._wait_playback()
        sleep_ms(150)

        print("4. Melodia preset 'chime'...")
        self._buzzer.play_melody("chime")
        self._wait_playback()
        sleep_ms(150)

        print("5. Verifica modalita mute...")
        self._buzzer.set_muted(True)
        self._buzzer.play_tone(150, frequency=1000)
        self._wait_playback()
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

    # Ferma il suono e rilascia PWM
    def teardown(self):
        if self._buzzer is not None:
            self._buzzer.deinit()
            self._buzzer = None


if __name__ == "__main__":
    BuzzerTest().run()
