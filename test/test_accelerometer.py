from sensors import Accelerometer
from test.base_test import SensorTest
from test import config


class AccelerometerTest(SensorTest):

    name = "Accelerometer (MPU6050)"

    # Configura i parametri I2C per il test dell'accelerometro
    def __init__(self, sda=config.PIN_SDA, scl=config.PIN_SCL, addr=Accelerometer.DEFAULT_ADDR, i2c=None):
        self._sda = sda
        self._scl = scl
        self._addr = addr
        self._i2c = i2c
        self._sensor = None

    # Inizializza l'accelerometro e verifica la presenza sul bus I2C
    def setup(self):
        self._sensor = Accelerometer(i2c=self._i2c, sda=self._sda, scl=self._scl, addr=self._addr)
        connected = self._sensor.is_connected()
        print(f"MPU6050 connesso (addr=0x{self._addr:02X}): {connected}")

    # Legge accelerazione, giroscopio, inclinazione e temperatura interna
    def run_once(self):
        data = self._sensor.read_all()
        ax, ay, az = data["accel"]
        gx, gy, gz = data["gyro"]
        pitch, roll = self._sensor.get_tilt_angles()
        shaken = self._sensor.is_shaken()

        print(
            f"Accel(g)=({ax:+.2f}, {ay:+.2f}, {az:+.2f}) | "
            f"Gyro(dps)=({gx:+.1f}, {gy:+.1f}, {gz:+.1f}) | "
            f"Tilt=({pitch:+.1f}°, {roll:+.1f}°) | "
            f"Temp={data['temp']:.1f}°C | Scosso={shaken}"
        )
        return data

    # Mette in sleep l'accelerometro al termine del test
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    AccelerometerTest().run(interval_ms=300)
