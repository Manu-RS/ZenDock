from machine import Pin
from tools.debouncer import Debouncer
from tools.non_blocking_timer import NonBlockingTimer


class RotaryEncoder:

    DEFAULT_DEBOUNCE_MS = 50
    DEFAULT_MULTI_CLICK_MS = 380
    DEFAULT_SOFT_RESET_MS = 7000
    LONG_PRESS_CANCEL_CLICK_MS = 1000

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
        self._last_clk = self._clk.value()
        self._soft_reset_ms = int(soft_reset_ms)
        self._sw_debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)
        self._click_timer = NonBlockingTimer(multi_click_ms, periodic=False)
        self._reset_timer = NonBlockingTimer(self._soft_reset_ms, periodic=False)
        self._pending_clicks = 0
        self._ready_clicks = 0
        self._soft_reset_triggered = False

        self._clk.irq(trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, handler=self._on_rotate_irq)

    # Handler ISR minimale per la rotazione: aggiorna solo interi, nessuna allocazione (+CW / -CCW)
    def _on_rotate_irq(self, pin):
        clk_val = self._clk.value()
        if clk_val != self._last_clk:
            self._last_clk = clk_val
            if clk_val == 0:
                if self._dt.value() == clk_val:
                    self._delta += 1
                else:
                    self._delta -= 1

    # Aggiorna in polling lo stato del pulsante SW (1/2/3 click e hold > 7s)
    def update(self):
        pressed_raw = self._sw.value() == 0
        self._sw_debouncer.update(pressed_raw)

        if self._sw_debouncer.rose():
            self._soft_reset_triggered = False
            self._reset_timer.start()
            self._click_timer.stop()

        if self._sw_debouncer.get_state():
            if not self._soft_reset_triggered and self._reset_timer.is_expired():
                self._soft_reset_triggered = True
                self._pending_clicks = 0
                self._click_timer.stop()

        if self._sw_debouncer.fell():
            hold_ms = self._reset_timer.elapsed_ms()
            self._reset_timer.stop()
            if not self._soft_reset_triggered and hold_ms < self.LONG_PRESS_CANCEL_CLICK_MS:
                self._pending_clicks += 1
                self._click_timer.start()
            elif not self._soft_reset_triggered:
                self._pending_clicks = 0
                self._click_timer.stop()

        if not self._sw_debouncer.get_state() and self._pending_clicks > 0:
            if self._click_timer.is_expired():
                self._ready_clicks += self._pending_clicks
                self._pending_clicks = 0

    # Restituisce e azzera gli scatti accumulati dalla rotazione (+CW / -CCW)
    def consume_delta(self):
        delta = self._delta
        self._delta -= delta
        return delta

    # Restituisce e azzera il numero di click completati (0, 1, 2 o 3+)
    def consume_clicks(self):
        clicks = self._ready_clicks
        self._ready_clicks = 0
        return clicks

    # Restituisce True se il pulsante e attualmente tenuto premuto
    def is_pressed(self):
        return self._sw_debouncer.get_state()

    # Restituisce i millisecondi di pressione continua corrente (per overlay Soft Reset)
    def get_hold_ms(self):
        if not self.is_pressed():
            return 0
        if self._soft_reset_triggered:
            return self._soft_reset_ms
        return self._reset_timer.elapsed_ms()

    # Restituisce l'avanzamento verso il Soft Reset nell'intervallo [0.0; 1.0]
    def get_reset_progress(self):
        if not self.is_pressed():
            return 0.0
        if self._soft_reset_triggered or self._soft_reset_ms <= 0:
            return 1.0
        progress = self._reset_timer.elapsed_ms() / float(self._soft_reset_ms)
        return 1.0 if progress > 1.0 else progress

    # Restituisce True quando la pressione continua raggiunge o supera i 7 secondi
    def is_soft_reset_triggered(self):
        return self._soft_reset_triggered

    # Disattiva gli interrupt hardware dell'encoder
    def deinit(self):
        self._clk.irq(handler=None)
