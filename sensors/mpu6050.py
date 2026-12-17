from tools import NonBlockingTimer


class Mpu6050:

    DEFAULT_ADDR = 0x68
    DEFAULT_SAMPLE_MS = 50
    DEFAULT_SHAKE_THRESHOLD_G = 1.2
    DEFAULT_TAMPER_THRESHOLD_G = 0.45

    # Inizializza l'accelerometro I2C MPU-6050 per Shake-to-Stop e Anti-Tamper
    def __init__(
        self,
        i2c,
        addr=DEFAULT_ADDR,
        sample_ms=DEFAULT_SAMPLE_MS,
        shake_threshold_g=DEFAULT_SHAKE_THRESHOLD_G,
        tamper_threshold_g=DEFAULT_TAMPER_THRESHOLD_G,
    ):
        self._i2c = i2c
        self._addr = addr
        self._timer = NonBlockingTimer(sample_ms, periodic=True)
        self._shake_threshold_g = float(shake_threshold_g)
        self._tamper_threshold_g = float(tamper_threshold_g)
        self._last_accel = (0.0, 0.0, 1.0)
        self._shaken = False
        self._tampered = False

    # Risveglia il sensore MPU-6050 dallo stato di sleep
    def init_sensor(self):
        raise NotImplementedError

    # Campiona periodicamente l'accelerazione e valuta shake e tamper
    def update(self):
        raise NotImplementedError

    # Legge i tre assi di accelerazione (ax, ay, az) espressi in g
    def read_accel_g(self):
        raise NotImplementedError

    # Restituisce True se e stato rilevato uno scuotimento (Shake-to-Stop)
    def is_shaken(self):
        raise NotImplementedError

    # Restituisce True se e stata rilevata una manomissione fisica (Anti-Tamper)
    def is_tampered(self):
        raise NotImplementedError

    # Azzera i flag di shake e tamper dopo la loro gestione
    def reset_events(self):
        raise NotImplementedError

    # Aggiorna a runtime le soglie di rilevamento in g
    def set_thresholds(self, shake_threshold_g=None, tamper_threshold_g=None):
        raise NotImplementedError
