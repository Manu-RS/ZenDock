from machine import I2C, Pin
from driver.ssd1306 import SSD1306_I2C
from sensors import PirSensor
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class PirOledTest(SensorTest):

    name = "PirSensor + OLED (Risveglio Display & Telemetria Impulsi)"

    DEFAULT_OLED_ADDR = 0x3C
    DEFAULT_SLEEP_SEC = 15
    DEFAULT_DEBOUNCE_MS = 250
    DEFAULT_COOLDOWN_MS = 1000

    # Configura PIR, display OLED 128x64 e timer di spegnimento automatico per simulazione reale
    def __init__(
        self,
        pin_pir=config.PIN_PIR,
        sda=config.PIN_SDA,
        scl=config.PIN_SCL,
        oled_addr=DEFAULT_OLED_ADDR,
        i2c=None,
        sleep_sec=DEFAULT_SLEEP_SEC,
        debounce_ms=DEFAULT_DEBOUNCE_MS,
        cooldown_ms=DEFAULT_COOLDOWN_MS,
    ):
        self._pin_pir = pin_pir
        self._sda = sda
        self._scl = scl
        self._oled_addr = oled_addr
        self._i2c = i2c
        self._sleep_sec = max(3, int(sleep_sec))
        self._debounce_ms = int(debounce_ms)
        self._cooldown_ms = int(cooldown_ms)

        self._pir = None
        self._oled = None
        self._display_on = True
        self._wake_count = 0
        self._last_raw = 0
        self._sleep_timer = NonBlockingTimer(self._sleep_sec * 1000, periodic=False)
        self._render_timer = NonBlockingTimer(250, periodic=True)

    # Disegna la schermata diagnostica sull'OLED 128x64
    def _render_oled(self):
        if self._oled is None or not self._display_on:
            return

        rem_s = (self._sleep_timer.remaining_ms() + 999) // 1000
        motion_txt = "MOVIMENTO" if self._pir.is_motion_detected() else "FERMO"
        active_ms = self._pir.get_active_pulse_ms()
        pulse_ms = active_ms if active_ms > 0 else self._pir.get_last_pulse_ms()

        self._oled.fill(0)
        self._oled.text("ZenDock PIR+OLED", 0, 0, 1)
        self._oled.text("----------------", 0, 10, 1)
        self._oled.text(f"OLED: ON  ({rem_s:2d}s)", 0, 22, 1)
        self._oled.text(f"PIR : {motion_txt}", 0, 34, 1)
        self._oled.text(f"Wake: #{self._wake_count}", 0, 46, 1)
        self._oled.text(f"Puls: {pulse_ms}ms", 0, 56, 1)
        self._oled.show()

    # Accende fisicamente il display OLED e riavvia il timer di spegnimento
    def _wake_display(self, reason="PIR"):
        was_off = not self._display_on
        if was_off:
            self._oled.poweron()
            self._display_on = True
            self._wake_count += 1
            print(
                f"[OLED] ACCESO ({reason}) | Wake #{self._wake_count} | "
                f"Impulso attivo={self._pir.get_active_pulse_ms()}ms"
            )
        self._sleep_timer.start()
        self._render_oled()

    # Spegne fisicamente il pannello OLED per inattivita
    def _sleep_display(self):
        if self._display_on:
            self._oled.fill(0)
            self._oled.show()
            self._oled.poweroff()
            self._display_on = False
            print(
                f"[OLED] SPENTO dopo {self._sleep_sec}s di inattivita. "
                "In attesa di movimento dal PIR..."
            )

    # Inizializza bus I2C, display OLED SSD1306 e sensore PIR con filtro software
    def setup(self):
        i2c = self._i2c or I2C(0, sda=Pin(self._sda), scl=Pin(self._scl), freq=400000)
        devices = [hex(d) for d in i2c.scan()]
        print(f"Dispositivi I2C rilevati: {devices}")

        self._oled = SSD1306_I2C(128, 64, i2c, addr=self._oled_addr)
        self._pir = PirSensor(
            self._pin_pir,
            debounce_ms=self._debounce_ms,
            cooldown_ms=self._cooldown_ms,
        )
        self._display_on = True
        self._wake_count = 0
        self._last_raw = self._pir.raw_value()
        self._sleep_timer.start()
        self._render_timer.start()

        print(
            f"Test PIR+OLED pronto | PIR pin={self._pin_pir} | "
            f"debounce={self._debounce_ms}ms | cooldown={self._cooldown_ms}ms | "
            f"sleep_test={self._sleep_sec}s"
        )
        print("Osserva le durate degli impulsi RAW da vicino vs lontano per tarare il filtro.")
        self._render_oled()

    # Esegue polling PIR, logga ogni impulso grezzo e gestisce accensione/spegnimento OLED
    def run_once(self):
        self._pir.update()
        raw = self._pir.raw_value()
        motion = self._pir.is_motion_detected()
        triggered = self._pir.motion_triggered()

        # Logga i fronti grezzi per misurare durata impulsi vicino vs lontano
        if raw != self._last_raw:
            oled_state = "ON" if self._display_on else "OFF"
            if raw == 1:
                print(f"[PIR] RAW 0 -> 1 (inizio impulso | OLED={oled_state})")
            else:
                print(
                    f"[PIR] RAW 1 -> 0 (durata impulso: {self._pir.get_last_pulse_ms()}ms "
                    f"| OLED={oled_state})"
                )
            self._last_raw = raw

        if triggered:
            self._wake_display(reason="PIR fronte")
        elif motion and self._display_on:
            # Mantiene acceso il display finche rileva presenza davanti a ZenDock
            self._sleep_timer.reset()

        if self._display_on:
            if self._sleep_timer.is_expired():
                self._sleep_display()
            elif self._render_timer.is_expired():
                self._render_oled()

        return {
            "raw": raw,
            "motion": motion,
            "triggered": triggered,
            "display_on": self._display_on,
            "wake_count": self._wake_count,
            "last_pulse_ms": self._pir.get_last_pulse_ms(),
        }

    # Polling rapido ogni 20ms per misure precise della durata degli impulsi PIR
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Pulisce e spegne il display OLED al termine del test
    def teardown(self):
        if self._oled is not None:
            try:
                self._oled.fill(0)
                self._oled.show()
                self._oled.poweroff()
            except OSError:
                pass
            self._oled = None
        self._pir = None


if __name__ == "__main__":
    PirOledTest().run()
