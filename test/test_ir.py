from sensors import IrDock
from test.base_test import SensorTest
from test import config
from tools import NonBlockingTimer


class IRTest(SensorTest):

    name = "IrDock (Doppia Fotocellula IR AND/OR + Debounce)"

    # Configura i due pin IR, la logica AND/OR e la polarita active_low
    def __init__(
        self,
        pin_ir1=config.PIN_IR1,
        pin_ir2=config.PIN_IR2,
        logic=IrDock.LOGIC_AND,
        active_low=True,
        debounce_ms=IrDock.DEFAULT_DEBOUNCE_MS,
    ):
        self._pin_ir1 = pin_ir1
        self._pin_ir2 = pin_ir2
        self._logic = logic
        self._active_low = active_low
        self._debounce_ms = debounce_ms
        self._dock = None
        self._last_state = None
        self._print_timer = NonBlockingTimer(400, periodic=True)

    # Inizializza la doppia fotocellula IR in polling
    def setup(self):
        self._dock = IrDock(
            self._pin_ir1,
            self._pin_ir2,
            logic=self._logic,
            active_low=self._active_low,
            debounce_ms=self._debounce_ms,
        )
        self._last_state = None
        self._print_timer.start()
        print(
            f"IrDock su pin ({self._pin_ir1}, {self._pin_ir2}) | "
            f"Logica={self._logic} | active_low={self._active_low}. Inserisci un oggetto..."
        )

    # Aggiorna il debounce di entrambi i canali e stampa lo stato di presenza telefono
    def run_once(self):
        present = self._dock.update()
        ch1, ch2 = self._dock.get_channels()
        raw1, raw2 = self._dock.raw_values()
        state_tuple = (ch1, ch2, present)

        if state_tuple != self._last_state or self._print_timer.is_expired():
            self._last_state = state_tuple
            print(
                f"IR1(pin {self._pin_ir1}): raw={raw1} att={ch1} | "
                f"IR2(pin {self._pin_ir2}): raw={raw2} att={ch2} | "
                f"Telefono presente ({self._logic}): {present}"
            )

        return {"raw": (raw1, raw2), "channels": (ch1, ch2), "phone_present": present}

    # Polling rapido ogni 20ms per far lavorare correttamente il Debouncer
    def run(self, duration_ms=None, interval_ms=20):
        super().run(duration_ms=duration_ms, interval_ms=interval_ms)


if __name__ == "__main__":
    IRTest().run()
