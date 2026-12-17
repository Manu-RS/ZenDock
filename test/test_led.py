from time import sleep_ms
from sensors import Led
from test.base_test import SensorTest
from test import config


class LedTest(SensorTest):

    name = "Led (PWM + Animazioni)"

    # Configura pin e frequenza PWM del LED
    def __init__(self, pin=config.PIN_LED, frequency=Led.DEFAULT_FREQUENCY):
        self._pin = pin
        self._frequency = frequency
        self._led = None

    # Inizializza il LED sul pin PWM
    def setup(self):
        self._led = Led(self._pin, frequency=self._frequency)

    # Avanza un'animazione non bloccante del LED fino al completamento
    def _wait_animation(self):
        while self._led.is_animating():
            self._led.update()
            sleep_ms(10)

    # Esegue la sequenza completa: on/off, livelli percentuali, fade e blink
    def run_once(self):
        print("1. Accensione 100% e spegnimento...")
        self._led.on()
        sleep_ms(400)
        self._led.off()
        sleep_ms(300)

        print("2. Livelli percentuali: 25%, 50%, 100%...")
        for pct in (25, 50, 100):
            self._led.set_percentage(pct)
            print(f"   Luminosità impostata: {self._led.get_percentage():.1f}%")
            sleep_ms(350)

        print("3. Fade-out (100% -> 0%) e fade-in (0% -> 100%)...")
        self._led.fade_to(0, duration_ms=600)
        self._wait_animation()
        self._led.fade_to(100, duration_ms=600)
        self._wait_animation()

        print("4. Blink non bloccante (3 lampeggi)...")
        self._led.blink(on_ms=200, off_ms=200, count=3)
        self._wait_animation()

        self._led.off()
        print("Sequenza LED completata.")
        return True

    # Esegue la sequenza del LED una volta (o in ciclo se repeat=True)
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

    # Spegne il LED e rilascia la risorsa PWM
    def teardown(self):
        if self._led is not None:
            self._led.deinit()
            self._led = None


if __name__ == "__main__":
    LedTest().run()
