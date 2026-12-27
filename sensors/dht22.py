import dht
from machine import Pin
from tools.non_blocking_timer import NonBlockingTimer


class Dht22Sensor:

    MIN_READ_INTERVAL_MS = 2500
    DEFAULT_READ_INTERVAL_MS = 10000

    # Inizializza il sensore temperatura/umidita DHT22 sul pin specificato
    def __init__(self, pin, read_interval_ms=DEFAULT_READ_INTERVAL_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin)
        interval = max(self.MIN_READ_INTERVAL_MS, int(read_interval_ms))
        self._timer = NonBlockingTimer(interval, periodic=True)
        self._sensor = dht.DHT22(self._pin)
        self._temperature = None
        self._humidity = None
        self._error_count = 0

    # Esegue una lettura temporizzata non bloccante gestendo eventuali OSError
    def update(self, force=False):
        should_read = force or (not self._timer.is_running()) or self._timer.is_expired()
        if not should_read:
            return False

        if not self._timer.is_running() or force:
            self._timer.start()

        try:
            self._sensor.measure()
            self._temperature = round(float(self._sensor.temperature()), 1)
            self._humidity = round(float(self._sensor.humidity()), 1)
            return True
        except OSError:
            self._error_count += 1
            return False

    # Restituisce l'ultima temperatura valida in gradi Celsius (o None)
    def get_temperature(self):
        return self._temperature

    # Restituisce l'ultima umidita relativa valida in percentuale (o None)
    def get_humidity(self):
        return self._humidity

    # Restituisce la tupla (temperatura, umidita) cached
    def get_readings(self):
        return (self._temperature, self._humidity)

    # Restituisce il numero cumulativo di errori di lettura rilevati
    def get_error_count(self):
        return self._error_count
