import time
from machine import Pin
from tools import Debouncer, NonBlockingTimer


class PirSensor:

    DEFAULT_DEBOUNCE_MS = 150
    DEFAULT_COOLDOWN_MS = 0

    # Inizializza il sensore di movimento PIR (HW-416-B su GPIO 39 VN) in polling anti-glitch Wi-Fi
    def __init__(
        self,
        pin,
        debounce_ms=DEFAULT_DEBOUNCE_MS,
        cooldown_ms=DEFAULT_COOLDOWN_MS,
    ):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.IN)
        self._debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)
        self._cooldown_ms = max(0, int(cooldown_ms))
        self._cooldown_timer = NonBlockingTimer(self._cooldown_ms, periodic=False)
        self._triggered = False

        # Telemetria durata impulsi grezzi HIGH per taratura software del PIR
        self._raw_high = False
        self._pulse_start_ms = 0
        self._last_pulse_ms = 0

    # Restituisce il livello logico grezzo letto sul pin del PIR (0 o 1)
    def raw_value(self):
        return self._pin.value()

    # Aggiorna lo stato del PIR nel loop principale applicando debounce e cooldown opzionale
    def update(self):
        raw_high = self._pin.value() == 1
        now = time.ticks_ms()

        if raw_high and not self._raw_high:
            self._raw_high = True
            self._pulse_start_ms = now
        elif not raw_high and self._raw_high:
            self._raw_high = False
            elapsed = time.ticks_diff(now, self._pulse_start_ms)
            self._last_pulse_ms = elapsed if elapsed > 0 else 0

        state = self._debouncer.update(raw_high)
        self._triggered = False

        if self._debouncer.rose():
            cooldown_active = (
                self._cooldown_ms > 0
                and self._cooldown_timer.is_running()
                and not self._cooldown_timer.is_expired()
            )
            if not cooldown_active:
                self._triggered = True
                if self._cooldown_ms > 0:
                    self._cooldown_timer.start()

        return state

    # Restituisce True se il PIR sta attualmente rilevando presenza
    def is_motion_detected(self):
        return self._debouncer.get_state()

    # Restituisce True sul fronte di rilevamento movimento (risveglio display OLED)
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
