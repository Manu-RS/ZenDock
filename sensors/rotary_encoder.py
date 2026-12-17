from machine import Pin
from tools import Debouncer, NonBlockingTimer


class RotaryEncoder:

    DEFAULT_DEBOUNCE_MS = 50
    DEFAULT_MULTI_CLICK_MS = 380
    DEFAULT_SOFT_RESET_MS = 7000

    # Inizializza l'encoder KY-040 (ISR minimale su CLK/DT, polling multi-click e hold 7s su SW)
    def __init__(
        self,
        pin_clk,
        pin_dt,
        pin_sw,
        debounce_ms=DEFAULT_DEBOUNCE_MS,
        multi_click_ms=DEFAULT_MULTI_CLICK_MS,
        soft_reset_ms=DEFAULT_SOFT_RESET_MS,
    ):
        self._clk = pin_clk if isinstance(pin_clk, Pin) else Pin(pin_clk, Pin.IN, Pin.PULL_UP)
        self._dt = pin_dt if isinstance(pin_dt, Pin) else Pin(pin_dt, Pin.IN, Pin.PULL_UP)
        self._sw = pin_sw if isinstance(pin_sw, Pin) else Pin(pin_sw, Pin.IN, Pin.PULL_UP)
        self._delta = 0
        self._last_clk = 1
        self._sw_debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)
        self._click_timer = NonBlockingTimer(multi_click_ms, periodic=False)
        self._reset_timer = NonBlockingTimer(soft_reset_ms, periodic=False)
        self._pending_clicks = 0
        self._ready_clicks = 0
        self._soft_reset_triggered = False

    # Handler ISR minimale per la rotazione: aggiorna solo interi, nessuna allocazione
    def _on_rotate_irq(self, pin):
        raise NotImplementedError

    # Aggiorna in polling lo stato del pulsante SW (1/2/3 click e hold > 7s)
    def update(self):
        raise NotImplementedError

    # Restituisce e azzera gli scatti accumulati dalla rotazione (+CW / -CCW)
    def consume_delta(self):
        raise NotImplementedError

    # Restituisce e azzera il numero di click completati (0, 1, 2 o 3+)
    def consume_clicks(self):
        raise NotImplementedError

    # Restituisce True se il pulsante e attualmente tenuto premuto
    def is_pressed(self):
        raise NotImplementedError

    # Restituisce i millisecondi di pressione continua corrente (per overlay Soft Reset)
    def get_hold_ms(self):
        raise NotImplementedError

    # Restituisce l'avanzamento verso il Soft Reset nell'intervallo [0.0; 1.0]
    def get_reset_progress(self):
        raise NotImplementedError

    # Restituisce True quando la pressione continua raggiunge o supera i 7 secondi
    def is_soft_reset_triggered(self):
        raise NotImplementedError

    # Disattiva gli interrupt hardware dell'encoder
    def deinit(self):
        raise NotImplementedError
