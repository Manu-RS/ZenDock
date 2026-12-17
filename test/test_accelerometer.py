from machine import I2C, Pin
from sensors import Mpu6050
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class AccelerometerTest(SensorTest):

    name = "Mpu6050 (Accelerometro Shake / Tamper)"

    # Configura il bus I2C e le soglie di test per MPU-6050
    def __init__(
        self,
        sda=config.PIN_SDA,
        scl=config.PIN_SCL,
        addr=Mpu6050.DEFAULT_ADDR,
        i2c=None,
    ):
        self._sda = sda
        self._scl = scl
        self._addr = addr
        self._i2c = i2c
        self._sensor = None
        self._print_timer = NonBlockingTimer(300, periodic=True)

    # Inizializza il bus I2C e risveglia il sensore MPU-6050
    def setup(self):
        i2c = self._i2c or I2C(0, sda=Pin(self._sda), scl=Pin(self._scl), freq=400000)
        devices = [hex(d) for d in i2c.scan()]
        print(f"Dispositivi I2C rilevati: {devices}")

        self._sensor = Mpu6050(i2c, addr=self._addr, sample_ms=50)
        ok = self._sensor.init_sensor()
        print(f"MPU-6050 inizializzato (addr=0x{self._addr:02X}): {ok}")
        self._print_timer.start()

    # Aggiorna il sensore e segnala subito eventuali eventi di shake o tamper
    def run_once(self):
        self._sensor.update()
        ax, ay, az = self._sensor.get_last_accel()
        shaken = self._sensor.is_shaken()
        tampered = self._sensor.is_tampered()

        if shaken or tampered or self._print_timer.is_expired():
            print(
                f"Accel(g)=({ax:+.3f}, {ay:+.3f}, {az:+.3f}) | "
                f"Shake={shaken} | Tamper={tampered}"
            )
            if shaken or tampered:
                self._sensor.reset_events()

        return {"accel": (ax, ay, az), "shaken": shaken, "tampered": tampered}

    # Esegue il campionamento rapido ogni 50ms
    def run(self, duration_ms=None, interval_ms=50):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Mette in sleep l'accelerometro al termine del test
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    AccelerometerTest().run()
