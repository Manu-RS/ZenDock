from tools import HysteresisSwitch, NonBlockingTimer


class Gy2561:

    DEFAULT_ADDR = 0x39
    DEFAULT_READ_INTERVAL_MS = 2000
    DEFAULT_LUX_NIGHT_THRESHOLD = 30.0
    DEFAULT_LUX_HYSTERESIS = 10.0

    # Inizializza il sensore di luminosita I2C GY-2561 (TSL2561) con isteresi Giorno/Notte
    def __init__(
        self,
        i2c,
        addr=DEFAULT_ADDR,
        read_interval_ms=DEFAULT_READ_INTERVAL_MS,
        lux_night_threshold=DEFAULT_LUX_NIGHT_THRESHOLD,
        lux_hysteresis=DEFAULT_LUX_HYSTERESIS,
    ):
        self._i2c = i2c
        self._addr = addr
        self._timer = NonBlockingTimer(read_interval_ms, periodic=True)
        self._hysteresis = HysteresisSwitch(
            lux_night_threshold,
            lux_night_threshold + lux_hysteresis,
            initial_state=False,
        )
        self._last_lux = 0.0
        self._available = False

    # Configura i registri di accensione, gain e tempo di integrazione del TSL2561
    def init_sensor(self):
        raise NotImplementedError

    # Aggiorna periodicamente la lettura Lux in modo non bloccante
    def update(self):
        raise NotImplementedError

    # Legge i canali broadband (CH0) e infrarosso (CH1) e calcola i Lux
    def read_lux(self):
        raise NotImplementedError

    # Restituisce l'ultimo valore valido in Lux
    def get_lux(self):
        raise NotImplementedError

    # Restituisce True se il sistema e in modalita Notte (sfondo OLED nero)
    def is_night_mode(self):
        raise NotImplementedError

    # Restituisce True se lo stato Day/Night e cambiato nell'ultimo update
    def mode_changed(self):
        raise NotImplementedError

    # Aggiorna a runtime soglia Lux notte e banda di isteresi
    def set_thresholds(self, lux_night_threshold, lux_hysteresis):
        raise NotImplementedError
