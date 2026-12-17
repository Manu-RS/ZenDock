from sensors import Potentiometer
from test.base_test import SensorTest
from test import config


class PotentiometerTest(SensorTest):

    name = "Potentiometer (ADC)"

    # Configura il pin analogico e l'attenuazione del potenziometro
    def __init__(self, pin=config.PIN_POTENTIOMETER, attn=Potentiometer.DEFAULT_ATTN):
        self._pin = pin
        self._attn = attn
        self._pot = None

    # Inizializza il potenziometro sul pin ADC configurato
    def setup(self):
        self._pot = Potentiometer(self._pin, attn=self._attn)
        print(f"Potentiometer inizializzato su pin {self._pin}. Ruota la manopola...")

    # Legge valore grezzo, tensione in Volt e percentuale
    def run_once(self):
        raw = self._pot.read_raw(samples=4)
        voltage = self._pot.read_voltage(samples=4)
        pct = self._pot.read_percentage(samples=4)
        print(f"Raw: {raw:4d} | Tensione: {voltage:.3f}V | Percentuale: {pct:5.1f}%")
        return {"raw": raw, "voltage": voltage, "percentage": pct}

    # Monitora il potenziometro ogni 250ms
    def run(self, duration_ms=None, interval_ms=250):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    PotentiometerTest().run()
