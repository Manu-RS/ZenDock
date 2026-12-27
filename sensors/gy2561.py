from tools.non_blocking_timer import NonBlockingTimer


class Gy2561:

    DEFAULT_ADDR = 0x39
    DEFAULT_READ_INTERVAL_MS = 5000
    DEFAULT_LUX_NIGHT_THRESHOLD = 15.0
    DEFAULT_LUX_HYSTERESIS = 5.0
    MIN_LUX_THRESHOLD = 10.0
    MAX_LUX_THRESHOLD = 50.0

    # Registri e costanti del chip TSL2561
    CMD_BIT = 0x80
    REG_CONTROL = 0x00
    REG_TIMING = 0x01
    REG_ID = 0x0A
    REG_DATA0LOW = 0x0C
    REG_DATA1LOW = 0x0E

    POWER_ON = 0x03
    POWER_OFF = 0x00

    GAIN_1X = 0x00
    GAIN_16X = 0x10

    INTEGRATION_13MS = 0x00
    INTEGRATION_101MS = 0x01
    INTEGRATION_402MS = 0x02

    _INTEGRATION_SCALE = {
        INTEGRATION_13MS: 402.0 / 13.7,
        INTEGRATION_101MS: 402.0 / 101.0,
        INTEGRATION_402MS: 1.0,
    }

    # Inizializza il sensore di luminosita I2C GY-2561 (TSL2561) con isteresi Giorno/Notte
    def __init__(
        self,
        i2c,
        addr=DEFAULT_ADDR,
        read_interval_ms=DEFAULT_READ_INTERVAL_MS,
        lux_night_threshold=DEFAULT_LUX_NIGHT_THRESHOLD,
        lux_hysteresis=DEFAULT_LUX_HYSTERESIS,
        gain=GAIN_1X,
        integration_time=INTEGRATION_101MS,
    ):
        self._i2c = i2c
        self._addr = addr
        self._has_read_into = hasattr(i2c, "readfrom_mem_into")
        self._reg_buf = bytearray(1)
        self._data_buf = bytearray(2)
        self._gain = gain
        self._integration_time = integration_time
        self._timer = NonBlockingTimer(read_interval_ms, periodic=True)
        enter = float(lux_night_threshold)
        self._enter_threshold = enter
        self._exit_threshold = enter + max(0.0, float(lux_hysteresis))
        self._last_lux = 0.0
        self._available = False
        self._night_mode = False
        self._mode_changed = False

    # Scrive un byte nel registro TSL2561 specificato
    def _write_reg(self, reg, value):
        self._reg_buf[0] = value
        self._i2c.writeto_mem(self._addr, self.CMD_BIT | reg, self._reg_buf)

    # Legge una parola a 16 bit little-endian dal registro TSL2561
    def _read_u16(self, reg):
        if self._has_read_into:
            self._i2c.readfrom_mem_into(self._addr, self.CMD_BIT | reg, self._data_buf)
            data = self._data_buf
        else:
            data = self._i2c.readfrom_mem(self._addr, self.CMD_BIT | reg, 2)
        return data[0] | (data[1] << 8)

    # Configura i registri di accensione, gain e tempo di integrazione del TSL2561
    def init_sensor(self):
        try:
            self._write_reg(self.REG_CONTROL, self.POWER_ON)
            self._write_reg(self.REG_TIMING, self._gain | self._integration_time)
            self._available = True
            return True
        except OSError:
            self._available = False
            return False

    # Restituisce True se il sensore I2C e stato inizializzato correttamente
    def is_available(self):
        return self._available

    # Legge i due canali grezzi a 16 bit: (broadband_ch0, infrared_ch1)
    def read_raw(self):
        broadband = self._read_u16(self.REG_DATA0LOW)
        infrared = self._read_u16(self.REG_DATA1LOW)
        return (broadband, infrared)

    # Legge i canali broadband (CH0) e infrarosso (CH1) e calcola i Lux
    def read_lux(self):
        try:
            broadband, infrared = self.read_raw()
        except OSError:
            self._available = False
            return None

        if broadband == 0:
            self._last_lux = 0.0
            return 0.0

        scale = self._INTEGRATION_SCALE.get(self._integration_time, 1.0)
        if self._gain == self.GAIN_1X:
            scale *= 16.0

        ch0 = broadband * scale
        ch1 = infrared * scale
        ratio = ch1 / ch0

        if ratio <= 0.50:
            lux = (0.0304 * ch0) - (0.062 * ch0 * (ratio ** 1.4))
        elif ratio <= 0.61:
            lux = (0.0224 * ch0) - (0.031 * ch1)
        elif ratio <= 0.80:
            lux = (0.0128 * ch0) - (0.0153 * ch1)
        elif ratio <= 1.30:
            lux = (0.00146 * ch0) - (0.00112 * ch1)
        else:
            lux = 0.0

        self._last_lux = round(max(0.0, lux), 2)
        return self._last_lux

    # Aggiorna periodicamente la lettura Lux in modo non bloccante
    def update(self):
        self._mode_changed = False

        should_read = (not self._timer.is_running()) or self._timer.is_expired()
        if not should_read:
            return False

        if not self._timer.is_running():
            self._timer.start()

        if not self._available:
            if not self.init_sensor():
                return False

        lux = self.read_lux()
        if lux is None:
            return False

        prev_mode = self._night_mode
        if not self._night_mode and lux <= self._enter_threshold:
            self._night_mode = True
        elif self._night_mode and lux >= self._exit_threshold:
            self._night_mode = False

        self._mode_changed = self._night_mode != prev_mode
        return True

    # Restituisce l'ultimo valore valido in Lux
    def get_lux(self):
        return self._last_lux

    # Restituisce True se il sistema e in modalita Notte (sfondo OLED nero)
    def is_night_mode(self):
        return self._night_mode

    # Restituisce True se lo stato Day/Night e cambiato nell'ultimo update
    def mode_changed(self):
        return self._mode_changed

    # Aggiorna a runtime soglia Lux notte e banda di isteresi
    def set_thresholds(self, lux_night_threshold, lux_hysteresis):
        hyst = float(lux_hysteresis)
        if hyst < 0:
            raise ValueError("lux_hysteresis must be non-negative.")
        enter = float(lux_night_threshold)
        self._enter_threshold = enter
        self._exit_threshold = enter + hyst

    # Spegne il chip TSL2561 al termine dell'utilizzo
    def deinit(self):
        if self._available:
            try:
                self._write_reg(self.REG_CONTROL, self.POWER_OFF)
            except OSError:
                pass
            self._available = False
