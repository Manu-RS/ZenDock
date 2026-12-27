import math
import struct
from tools.non_blocking_timer import NonBlockingTimer


class Mpu6050:

    DEFAULT_ADDR = 0x68
    DEFAULT_SAMPLE_MS = 100
    DEFAULT_SHAKE_THRESHOLD_G = 0.8
    DEFAULT_TAMPER_THRESHOLD_G = 0.45

    # Registri principali MPU-6050
    REG_ACCEL_CONFIG = 0x1C
    REG_ACCEL_XOUT_H = 0x3B
    REG_PWR_MGMT_1 = 0x6B
    REG_WHO_AM_I = 0x75

    ACCEL_SCALE_2G = 16384.0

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
        self._has_read_into = hasattr(i2c, "readfrom_mem_into")
        self._buf = bytearray(6)
        self._timer = NonBlockingTimer(sample_ms, periodic=True)
        self._shake_threshold_g = float(shake_threshold_g)
        self._tamper_threshold_g = float(tamper_threshold_g)
        self._last_accel = (0.0, 0.0, 1.0)
        self._shaken = False
        self._tampered = False
        self._available = False
        self._seeded = False

    # Risveglia il sensore MPU-6050 dallo stato di sleep
    def init_sensor(self):
        try:
            self._i2c.writeto_mem(self._addr, self.REG_PWR_MGMT_1, b"\x00")
            self._i2c.writeto_mem(self._addr, self.REG_ACCEL_CONFIG, b"\x00")
            self._available = True
            accel = self.read_accel_g()
            if accel is not None:
                self._last_accel = accel
                self._seeded = True
            return True
        except OSError:
            self._available = False
            return False

    # Restituisce True se il sensore MPU-6050 e inizializzato sul bus I2C
    def is_available(self):
        return self._available

    # Legge i tre assi di accelerazione (ax, ay, az) espressi in g
    def read_accel_g(self):
        try:
            if self._has_read_into:
                self._i2c.readfrom_mem_into(self._addr, self.REG_ACCEL_XOUT_H, self._buf)
                data = self._buf
            else:
                data = self._i2c.readfrom_mem(self._addr, self.REG_ACCEL_XOUT_H, 6)
        except OSError:
            self._available = False
            return None

        ax, ay, az = struct.unpack(">hhh", data)
        return (
            round(ax / self.ACCEL_SCALE_2G, 3),
            round(ay / self.ACCEL_SCALE_2G, 3),
            round(az / self.ACCEL_SCALE_2G, 3),
        )

    # Restituisce l'ultima terna (ax, ay, az) campionata in g
    def get_last_accel(self):
        return self._last_accel

    # Campiona periodicamente l'accelerazione e valuta shake e tamper
    def update(self):
        should_read = (not self._timer.is_running()) or self._timer.is_expired()
        if not should_read:
            return False

        if not self._timer.is_running():
            self._timer.start()

        if not self._available:
            if not self.init_sensor():
                return False

        accel = self.read_accel_g()
        if accel is None:
            return False

        ax, ay, az = accel
        if not self._seeded:
            self._last_accel = accel
            self._seeded = True
            return True

        prev_x, prev_y, prev_z = self._last_accel
        self._last_accel = accel

        mag = math.sqrt((ax * ax) + (ay * ay) + (az * az))
        dyn_g = abs(mag - 1.0)
        dx = ax - prev_x
        dy = ay - prev_y
        dz = az - prev_z
        delta_g = math.sqrt((dx * dx) + (dy * dy) + (dz * dz))

        motion_g = dyn_g if dyn_g >= delta_g else delta_g

        if motion_g >= self._shake_threshold_g:
            self._shaken = True
        if motion_g >= self._tamper_threshold_g:
            self._tampered = True

        return True

    # Restituisce True se e stato rilevato uno scuotimento (Shake-to-Stop)
    def is_shaken(self):
        return self._shaken

    # Restituisce True se e stata rilevata una manomissione fisica (Anti-Tamper)
    def is_tampered(self):
        return self._tampered

    # Azzera i flag di shake e tamper dopo la loro gestione
    def reset_events(self):
        self._shaken = False
        self._tampered = False

    # Aggiorna a runtime le soglie di rilevamento in g
    def set_thresholds(self, shake_threshold_g=None, tamper_threshold_g=None):
        if shake_threshold_g is not None:
            val = float(shake_threshold_g)
            if val <= 0:
                raise ValueError("shake_threshold_g must be strictly positive.")
            self._shake_threshold_g = val

        if tamper_threshold_g is not None:
            val = float(tamper_threshold_g)
            if val <= 0:
                raise ValueError("tamper_threshold_g must be strictly positive.")
            self._tamper_threshold_g = val

    # Mette il sensore MPU-6050 in sleep a basso consumo
    def deinit(self):
        if self._available:
            try:
                self._i2c.writeto_mem(self._addr, self.REG_PWR_MGMT_1, b"\x40")
            except OSError:
                pass
            self._available = False
