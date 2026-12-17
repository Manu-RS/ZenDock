from sensors import GY2561
from test.base_test import SensorTest
from test import config


class GY2561Test(SensorTest):

    name = "GY-2561 (TSL2561 Luminosità)"

    # Configura i parametri I2C del sensore di luminosità GY-2561
    def __init__(self, sda=config.PIN_SDA, scl=config.PIN_SCL, addr=GY2561.DEFAULT_ADDR, i2c=None):
        self._sda = sda
        self._scl = scl
        self._addr = addr
        self._i2c = i2c
        self._sensor = None

    # Inizializza il sensore e verifica la connessione sul bus I2C
    def setup(self):
        self._sensor = GY2561(i2c=self._i2c, sda=self._sda, scl=self._scl, addr=self._addr)
        connected = self._sensor.is_connected()
        print(f"GY-2561 connesso (addr=0x{self._addr:02X}): {connected}")

    # Legge i canali grezzi (broadband, IR), calcola i Lux e verifica se è buio
    def run_once(self):
        broadband, infrared = self._sensor.read_raw()
        lux = self._sensor.read_lux()
        dark = self._sensor.is_dark()
        print(f"Broadband: {broadband} | IR: {infrared} | Lux: {lux:.2f} | Buio: {dark}")
        return {"broadband": broadband, "infrared": infrared, "lux": lux, "dark": dark}

    # Spegne il sensore al termine del test
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    GY2561Test().run(interval_ms=500)
