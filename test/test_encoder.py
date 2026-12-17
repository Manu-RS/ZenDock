from sensors import RotaryEncoder
from test.base_test import SensorTest
from test import config


class EncoderTest(SensorTest):

    name = "RotaryEncoder (Rotazione, Multi-Click 1/2/3 e Hold 7s)"

    # Configura i pin CLK, DT e SW dell'encoder rotativo
    def __init__(
        self,
        pin_clk=config.PIN_ENCODER_CLK,
        pin_dt=config.PIN_ENCODER_DT,
        pin_sw=config.PIN_ENCODER_BTN,
    ):
        self._pin_clk = pin_clk
        self._pin_dt = pin_dt
        self._pin_sw = pin_sw
        self._encoder = None
        self._position = 0
        self._last_hold_bucket = 0

    # Inizializza l'encoder KY-040 con ISR rotazione e polling pulsante
    def setup(self):
        self._encoder = RotaryEncoder(self._pin_clk, self._pin_dt, self._pin_sw)
        self._position = 0
        self._last_hold_bucket = 0
        print("Ruota l'encoder, prova 1/2/3 click oppure tieni premuto 7s per Soft Reset...")

    # Aggiorna polling del pulsante e stampa eventi di rotazione, multi-click e hold
    def run_once(self):
        self._encoder.update()
        delta = self._encoder.consume_delta()
        clicks = self._encoder.consume_clicks()
        hold_ms = self._encoder.get_hold_ms()
        progress = self._encoder.get_reset_progress()
        soft_reset = self._encoder.is_soft_reset_triggered()

        if delta != 0:
            self._position += delta
            print(f"Rotazione: delta={delta:+d} | Posizione={self._position}")

        if clicks > 0:
            print(f"Multi-Click rilevato: {clicks} click")

        if hold_ms >= 500:
            bucket = hold_ms // 500
            if bucket != self._last_hold_bucket:
                self._last_hold_bucket = bucket
                print(
                    f"Pressione continua: {hold_ms}ms "
                    f"({progress * 100:.0f}%) | SoftReset={soft_reset}"
                )
        else:
            self._last_hold_bucket = 0

        return {
            "position": self._position,
            "delta": delta,
            "clicks": clicks,
            "hold_ms": hold_ms,
            "soft_reset": soft_reset,
        }

    # Polling rapido ogni 20ms per debounce e multi-click precisi
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Disattiva gli interrupt dell'encoder al termine del test
    def teardown(self):
        if self._encoder is not None:
            self._encoder.deinit()
            self._encoder = None


if __name__ == "__main__":
    EncoderTest().run()
