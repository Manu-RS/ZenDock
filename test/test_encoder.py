from sensors import Encoder
from test.base_test import SensorTest
from test import config


class EncoderTest(SensorTest):

    name = "Encoder Rotativo"

    # Configura i pin CLK, DT e BTN dell'encoder rotativo
    def __init__(
        self,
        pin_clk=config.PIN_ENCODER_CLK,
        pin_dt=config.PIN_ENCODER_DT,
        pin_btn=config.PIN_ENCODER_BTN,
        min_value=None,
        max_value=None,
    ):
        self._pin_clk = pin_clk
        self._pin_dt = pin_dt
        self._pin_btn = pin_btn
        self._min_value = min_value
        self._max_value = max_value
        self._encoder = None
        self._last_printed = None

    # Inizializza l'encoder con gestione interrupt
    def setup(self):
        self._encoder = Encoder(
            self._pin_clk,
            self._pin_dt,
            pin_btn=self._pin_btn,
            min_value=self._min_value,
            max_value=self._max_value,
        )
        self._last_printed = None
        print("Ruota l'encoder o premi il pulsante per verificare gli eventi...")

    # Stampa lo stato quando cambia la posizione o viene premuto il pulsante
    def run_once(self):
        value = self._encoder.get_value()
        delta = self._encoder.get_delta()
        clicked = self._encoder.was_button_clicked()

        if value != self._last_printed or clicked:
            print(
                f"Valore: {value} (delta={delta:+d}) | "
                f"Pulsante cliccato: {clicked} | Click totali: {self._encoder.get_click_count()}"
            )
            self._last_printed = value

        return (value, clicked)

    # Esegue il monitoraggio reattivo dell'encoder ogni 50ms
    def run(self, duration_ms=None, interval_ms=50):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)

    # Disattiva gli interrupt dell'encoder al termine del test
    def teardown(self):
        if self._encoder is not None:
            self._encoder.deinit()
            self._encoder = None


if __name__ == "__main__":
    EncoderTest().run()
