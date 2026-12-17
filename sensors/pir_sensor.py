from machine import Pin
from tools import Debouncer


class PirSensor:

    DEFAULT_DEBOUNCE_MS = 80

    # Inizializza il sensore di movimento PIR (HW-416-B su GPIO 39 VN) in polling anti-glitch Wi-Fi
    def __init__(self, pin, debounce_ms=DEFAULT_DEBOUNCE_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.IN)
        self._debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)

    # Restituisce il livello logico grezzo letto sul pin del PIR (0 o 1)
    def raw_value(self):
        return self._pin.value()

    # Aggiorna lo stato del PIR nel loop principale applicando debounce software
    def update(self):
        return self._debouncer.update(self._pin.value() == 1)

    # Restituisce True se il PIR sta attualmente rilevando presenza
    def is_motion_detected(self):
        return self._debouncer.get_state()

    # Restituisce True sul fronte di rilevamento movimento (risveglio display OLED)
    def motion_triggered(self):
        return self._debouncer.rose()
