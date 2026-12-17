from sensors import Dht22Sensor
from test.base_test import SensorTest
from test import config


class DHT22Test(SensorTest):

    name = "Dht22Sensor (Temperatura e Umidita)"

    # Configura il pin e l'intervallo di campionamento del DHT22
    def __init__(self, pin=config.PIN_DHT, read_interval_ms=Dht22Sensor.MIN_READ_INTERVAL_MS):
        self._pin = pin
        self._read_interval_ms = read_interval_ms
        self._sensor = None

    # Inizializza il driver Dht22Sensor
    def setup(self):
        self._sensor = Dht22Sensor(self._pin, read_interval_ms=self._read_interval_ms)
        print(f"DHT22 inizializzato su pin {self._pin} (intervallo {self._read_interval_ms}ms).")

    # Esegue una lettura non bloccante e stampa temperatura, umidita ed eventuali errori
    def run_once(self):
        updated = self._sensor.update()
        temp, hum = self._sensor.get_readings()
        errors = self._sensor.get_error_count()

        if temp is not None and hum is not None:
            print(f"Temperatura: {temp:.1f}°C | Umidita: {hum:.1f}% | Errori: {errors}")
        else:
            print(f"Nessuna lettura valida (updated={updated}, errori={errors})")
        return (temp, hum, errors)

    # Esegue letture cadenzate rispettando l'intervallo minimo del DHT22
    def run(self, duration_ms=None, interval_ms=2600):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    DHT22Test().run()
