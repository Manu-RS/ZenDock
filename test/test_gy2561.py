from machine import I2C, Pin
from sensors import Gy2561
from test.base_test import SensorTest
from test import config


class GY2561Test(SensorTest):

    name = "Gy2561 (TSL2561 Luminosita + Isteresi Giorno/Notte)"

    # Configura i parametri I2C e le soglie Giorno/Notte del sensore GY-2561
    def __init__(
        self,
        sda=config.PIN_SDA,
        scl=config.PIN_SCL,
        addr=Gy2561.DEFAULT_ADDR,
        i2c=None,
        read_interval_ms=500,
    ):
        self._sda = sda
        self._scl = scl
        self._addr = addr
        self._i2c = i2c
        self._read_interval_ms = read_interval_ms
        self._sensor = None

    # Inizializza il bus I2C e il sensore TSL2561
    def setup(self):
        i2c = self._i2c or I2C(0, sda=Pin(self._sda), scl=Pin(self._scl), freq=400000)
        devices = [hex(d) for d in i2c.scan()]
        print(f"Dispositivi I2C rilevati: {devices}")

        self._sensor = Gy2561(i2c, addr=self._addr, read_interval_ms=self._read_interval_ms)
        ok = self._sensor.init_sensor()
        print(f"GY-2561 inizializzato (addr=0x{self._addr:02X}): {ok}")

    # Aggiorna la lettura Lux e stampa stato Giorno/Notte con isteresi
    def run_once(self):
        self._sensor.update()
        lux = self._sensor.get_lux()
        night = self._sensor.is_night_mode()
        changed = self._sensor.mode_changed()
        mode_str = "NOTTE" if night else "GIORNO"
        print(f"Lux: {lux:7.2f} | Modalita: {mode_str} | Cambio stato: {changed}")
        return {"lux": lux, "night_mode": night, "mode_changed": changed}

    # Esegue letture ogni 500ms
    def run(self, duration_ms=None, interval_ms=500):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Spegne il sensore TSL2561 al termine del test
    def teardown(self):
        if self._sensor is not None:
            self._sensor.deinit()
            self._sensor = None


if __name__ == "__main__":
    GY2561Test().run()
