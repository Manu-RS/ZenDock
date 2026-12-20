import time
from machine import Pin
from tools.non_blocking_timer import NonBlockingTimer


class PirSensor:

    DEFAULT_DEBOUNCE_MS = 80
    DEFAULT_MIN_PULSE_MS = 1500
    DEFAULT_MAX_PULSE_MS = 3700
    DEFAULT_COOLDOWN_MS = 0

    # Inizializza il sensore di movimento PIR (GPIO 39 VN) con finestra temporale [min_pulse_ms, max_pulse_ms]
    def __init__(
        self,
        pin,
        debounce_ms=DEFAULT_DEBOUNCE_MS,
        min_pulse_ms=DEFAULT_MIN_PULSE_MS,
        max_pulse_ms=DEFAULT_MAX_PULSE_MS,
        cooldown_ms=DEFAULT_COOLDOWN_MS,
    ):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.IN)
        self._debounce_ms = max(0, int(debounce_ms))
        self._min_pulse_ms = max(0, int(min_pulse_ms))
        self._max_pulse_ms = None if max_pulse_ms is None else int(max_pulse_ms)
        if self._max_pulse_ms is not None and self._max_pulse_ms < self._min_pulse_ms:
            raise ValueError("max_pulse_ms must be greater than or equal to min_pulse_ms.")

        self._cooldown_ms = max(0, int(cooldown_ms))
        self._cooldown_timer = NonBlockingTimer(self._cooldown_ms, periodic=False)

        self._raw_high = False
        self._pulse_start_ms = 0
        self._last_pulse_ms = 0
        self._pulse_triggered = False
        self._motion_detected = False
        self._triggered = False

    # Restituisce il livello logico grezzo letto sul pin del PIR (0 o 1)
    def raw_value(self):
        return self._pin.value()

    # Aggiorna lo stato del PIR valutando la finestra di durata impulso [min_pulse_ms, max_pulse_ms]
    def update(self):
        raw_high = self._pin.value() == 1
        now = time.ticks_ms()

        if raw_high and not self._raw_high:
            self._raw_high = True
            self._pulse_start_ms = now
            self._pulse_triggered = False
        elif not raw_high and self._raw_high:
            self._raw_high = False
            elapsed = time.ticks_diff(now, self._pulse_start_ms)
            self._last_pulse_ms = elapsed if elapsed > 0 else 0
            self._pulse_triggered = False

        active_ms = self.get_active_pulse_ms()
        in_window = (
            self._raw_high
            and active_ms >= self._min_pulse_ms
            and (self._max_pulse_ms is None or active_ms <= self._max_pulse_ms)
        )

        self._triggered = False
        if in_window and not self._pulse_triggered:
            self._pulse_triggered = True
            cooldown_active = (
                self._cooldown_ms > 0
                and self._cooldown_timer.is_running()
                and not self._cooldown_timer.is_expired()
            )
            if not cooldown_active:
                self._triggered = True
                if self._cooldown_ms > 0:
                    self._cooldown_timer.start()

        self._motion_detected = in_window
        return self._motion_detected

    # Restituisce True se il PIR si trova attualmente dentro la finestra valida di presenza
    def is_motion_detected(self):
        return self._motion_detected

    # Restituisce True sul fronte di ingresso nella finestra valida (risveglio display OLED)
    def motion_triggered(self):
        return self._triggered

    # Restituisce la durata in ms dell'impulso HIGH attualmente in corso (0 se LOW)
    def get_active_pulse_ms(self):
        if not self._raw_high:
            return 0
        elapsed = time.ticks_diff(time.ticks_ms(), self._pulse_start_ms)
        return elapsed if elapsed > 0 else 0

    # Restituisce la durata in ms dell'ultimo impulso HIGH grezzo completato
    def get_last_pulse_ms(self):
        return self._last_pulse_ms

    # Aggiorna a runtime la finestra temporale [min_pulse_ms, max_pulse_ms] di validazione PIR
    def set_pulse_window(self, min_pulse_ms, max_pulse_ms=None):
        min_val = max(0, int(min_pulse_ms))
        max_val = None if max_pulse_ms is None else int(max_pulse_ms)
        if max_val is not None and max_val < min_val:
            raise ValueError("max_pulse_ms must be greater than or equal to min_pulse_ms.")
        self._min_pulse_ms = min_val
        self._max_pulse_ms = max_val
