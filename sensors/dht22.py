from machine import Pin
from tools import NonBlockingTimer


class Dht22Sensor:

    MIN_READ_INTERVAL_MS = 2500
    DEFAULT_READ_INTERVAL_MS = 10000

    # Inizializza il sensore temperatura/umidita DHT22 sul pin specificato
    def __init__(self, pin, read_interval_ms=DEFAULT_READ_INTERVAL_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin)
        interval = max(self.MIN_READ_INTERVAL_MS, int(read_interval_ms))
        self._timer = NonBlockingTimer(interval, periodic=True)
        self._sensor = None
        self._temperature = None
        self._humidity = None
        self._error_count = 0

    # Esegue una lettura temporizzata non bloccante gestendo eventuali OSError
    def update(self):
        raise NotImplementedError

    # Restituisce l'ultima temperatura valida in gradi Celsius (o None)
    def get_temperature(self):
        raise NotImplementedError

    # Restituisce l'ultima umidita relativa valida in percentuale (o None)
    def get_humidity(self):
        raise NotImplementedError

    # Restituisce la tupla (temperatura, umidita) cached
    def get_readings(self):
        raise NotImplementedError

    # Restituisce il numero cumulativo di errori di lettura rilevati
    def get_error_count(self):
        raise NotImplementedError
