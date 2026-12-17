from sensors import DHT22
from test.base_test import SensorTest
from test import config


class DHT22Test(SensorTest):

    name = "DHT22 (Temperatura e Umidità)"

    # Configura il pin del sensore DHT22
    def __init__(self, pin=config.PIN_DHT):
        self._pin = pin
        self._sensor = None

    # Inizializza il sensore DHT22
    def setup(self):
        self._sensor = DHT22(self._pin)

    # Legge temperatura e umidità gestendo eventuali errori temporanei di comunicazione
    def run_once(self):
        try:
            temp, hum = self._sensor.read()
            print(f"Temperatura: {temp:.1f}°C | Umidità: {hum:.1f}%")
            return (temp, hum)
        except OSError as exc:
            print(f"Errore lettura DHT22: {exc}")
            return None

    # Esegue letture periodiche rispettando i 2 secondi minimi del DHT22
    def run(self, duration_ms=None, interval_ms=2200):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    DHT22Test().run()
