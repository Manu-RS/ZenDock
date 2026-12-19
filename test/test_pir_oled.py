from machine import I2C, Pin
from driver.ssd1306 import SSD1306_I2C
from sensors import PirSensor, RotaryEncoder
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class PirOledTest(SensorTest):

    name = "PirSensor + Encoder + OLED (Risveglio 1500-3700ms & Reset)"

    DEFAULT_OLED_ADDR = 0x3C
    DEFAULT_SLEEP_SEC = 15
    DEFAULT_MIN_PULSE_MS = PirSensor.DEFAULT_MIN_PULSE_MS
    DEFAULT_MAX_PULSE_MS = PirSensor.DEFAULT_MAX_PULSE_MS
    DEFAULT_COOLDOWN_MS = 1000

    # Configura PIR (finestra 1500-3700ms), Encoder rotativo+pulsante e OLED 128x64
    def __init__(
        self,
        pin_pir=config.PIN_PIR,
        pin_clk=config.PIN_ENCODER_CLK,
        pin_dt=config.PIN_ENCODER_DT,
        pin_sw=config.PIN_ENCODER_BTN,
        sda=config.PIN_SDA,
        scl=config.PIN_SCL,
        oled_addr=DEFAULT_OLED_ADDR,
        i2c=None,
        sleep_sec=DEFAULT_SLEEP_SEC,
        min_pulse_ms=DEFAULT_MIN_PULSE_MS,
        max_pulse_ms=DEFAULT_MAX_PULSE_MS,
        cooldown_ms=DEFAULT_COOLDOWN_MS,
    ):
        self._pin_pir = pin_pir
        self._pin_clk = pin_clk
        self._pin_dt = pin_dt
        self._pin_sw = pin_sw
        self._sda = sda
        self._scl = scl
        self._oled_addr = oled_addr
        self._i2c = i2c
        self._sleep_sec = max(3, int(sleep_sec))
        self._min_pulse_ms = int(min_pulse_ms)
        self._max_pulse_ms = None if max_pulse_ms is None else int(max_pulse_ms)
        self._cooldown_ms = int(cooldown_ms)

        self._pir = None
        self._encoder = None
        self._oled = None
        self._display_on = True
        self._wake_pir_count = 0
        self._wake_enc_count = 0
        self._last_source = "AVVIO"
        self._enc_pos = 0
        self._last_clicks = 0
        self._last_raw = 0
        self._sleep_timer = NonBlockingTimer(self._sleep_sec * 1000, periodic=False)
        self._render_timer = NonBlockingTimer(250, periodic=True)

    # Disegna la schermata diagnostica sull'OLED 128x64 con stato PIR ed Encoder
    def _render_oled(self):
        if self._oled is None or not self._display_on:
            return

        rem_s = (self._sleep_timer.remaining_ms() + 999) // 1000
        active_ms = self._pir.get_active_pulse_ms()
        pulse_ms = active_ms if active_ms > 0 else self._pir.get_last_pulse_ms()

        self._oled.fill(0)
        self._oled.text("ZenDock WakeTest", 0, 0, 1)
        self._oled.text("----------------", 0, 10, 1)
        self._oled.text(f"OLED: ON  ({rem_s:2d}s)", 0, 20, 1)
        self._oled.text(f"Src : {self._last_source}", 0, 31, 1)
        self._oled.text(f"Enc : {self._enc_pos:+d} C:{self._last_clicks}", 0, 42, 1)
        self._oled.text(f"PIR : {pulse_ms}ms", 0, 53, 1)
        self._oled.show()

    # Accende fisicamente il display OLED (se spento) e riavvia il timer di spegnimento
    def _wake_display(self, source):
        was_off = not self._display_on
        self._last_source = source
        if was_off:
            self._oled.poweron()
            self._display_on = True
            if source == "PIR":
                self._wake_pir_count += 1
                print(
                    f"[OLED] ACCESO da PIR | Wake PIR=#{self._wake_pir_count} | "
                    f"Impulso={self._pir.get_active_pulse_ms()}ms"
                )
            else:
                self._wake_enc_count += 1
                print(
                    f"[OLED] ACCESO da ENCODER ({source}) | "
                    f"Wake ENC=#{self._wake_enc_count}"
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
                f"In attesa di PIR ({self._min_pulse_ms}-{self._max_pulse_ms}ms) o Encoder..."
            )

    # Inizializza bus I2C, display OLED SSD1306, sensore PIR e RotaryEncoder
    def setup(self):
        i2c = self._i2c or I2C(0, sda=Pin(self._sda), scl=Pin(self._scl), freq=400000)
        devices = [hex(d) for d in i2c.scan()]
        print(f"Dispositivi I2C rilevati: {devices}")

        self._oled = SSD1306_I2C(128, 64, i2c, addr=self._oled_addr)
        self._pir = PirSensor(
            self._pin_pir,
            min_pulse_ms=self._min_pulse_ms,
            max_pulse_ms=self._max_pulse_ms,
            cooldown_ms=self._cooldown_ms,
        )
        self._encoder = RotaryEncoder(self._pin_clk, self._pin_dt, self._pin_sw)

        self._display_on = True
        self._wake_pir_count = 0
        self._wake_enc_count = 0
        self._last_source = "AVVIO"
        self._enc_pos = 0
        self._last_clicks = 0
        self._last_raw = self._pir.raw_value()
        self._sleep_timer.start()
        self._render_timer.start()

        print(
            f"Test PIR+Encoder+OLED pronto | Finestra PIR={self._min_pulse_ms}-{self._max_pulse_ms}ms | "
            f"cooldown={self._cooldown_ms}ms | sleep_test={self._sleep_sec}s"
        )
        print("Muoviti davanti al PIR oppure ruota/premi l'encoder per svegliare o resettare il timer.")
        self._render_oled()

    # Esegue polling di PIR ed Encoder, logga impulsi e gestisce risveglio/reset timer OLED
    def run_once(self):
        self._pir.update()
        self._encoder.update()

        raw = self._pir.raw_value()
        motion = self._pir.is_motion_detected()
        pir_triggered = self._pir.motion_triggered()

        delta = self._encoder.consume_delta()
        clicks = self._encoder.consume_clicks()
        pressed = self._encoder.is_pressed()
        encoder_event = (delta != 0) or (clicks > 0) or pressed

        # Telemetria impulsi grezzi PIR con classificazione rispetto alla finestra [min, max]
        if raw != self._last_raw:
            oled_state = "ON" if self._display_on else "OFF"
            if raw == 1:
                print(f"[PIR] RAW 0 -> 1 (inizio impulso | OLED={oled_state})")
            else:
                dur = self._pir.get_last_pulse_ms()
                if dur < self._min_pulse_ms:
                    esito = f"SCARTATO (< {self._min_pulse_ms}ms)"
                elif self._max_pulse_ms is not None and dur > self._max_pulse_ms:
                    esito = f"OLTRE FINESTRA (> {self._max_pulse_ms}ms)"
                else:
                    esito = "VALIDO IN FINESTRA"
                print(f"[PIR] RAW 1 -> 0 (durata={dur}ms | {esito} | OLED={oled_state})")
            self._last_raw = raw

        # Gestione attivita Encoder (sveglia OLED da spento e resetta timer da acceso)
        if delta != 0:
            self._enc_pos += delta
            print(f"[ENC] Rotazione delta={delta:+d} | Pos={self._enc_pos} | Reset timer OLED")
        if clicks > 0:
            self._last_clicks = clicks
            print(f"[ENC] Click rilevati={clicks} | Reset timer OLED")

        if encoder_event:
            if not self._display_on:
                self._wake_display(source="ENC")
            else:
                self._last_source = "ENC"
                self._sleep_timer.reset()
                if delta != 0 or clicks > 0:
                    self._render_oled()

        # Gestione attivita PIR (solo dentro la finestra configurata)
        if pir_triggered:
            self._wake_display(source="PIR")
        elif motion and self._display_on:
            self._last_source = "PIR"
            self._sleep_timer.reset()

        if self._display_on:
            if self._sleep_timer.is_expired():
                self._sleep_display()
            elif self._render_timer.is_expired():
                self._render_oled()

        return {
            "raw": raw,
            "motion": motion,
            "pir_triggered": pir_triggered,
            "enc_delta": delta,
            "enc_clicks": clicks,
            "enc_pressed": pressed,
            "display_on": self._display_on,
            "wake_pir_count": self._wake_pir_count,
            "wake_enc_count": self._wake_enc_count,
            "last_pulse_ms": self._pir.get_last_pulse_ms(),
        }

    # Polling rapido ogni 20ms per misure precise di PIR ed Encoder
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Disattiva gli interrupt dell'encoder e spegne il display OLED al termine del test
    def teardown(self):
        if self._encoder is not None:
            self._encoder.deinit()
            self._encoder = None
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
