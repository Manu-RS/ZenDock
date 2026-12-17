from machine import Pin
from tools import Debouncer


class HallSensor:

    DEFAULT_DEBOUNCE_MS = 80

    # Inizializza il sensore a effetto Hall 49E su uscita digitale DO in polling con debounce
    def __init__(self, pin, active_low=True, debounce_ms=DEFAULT_DEBOUNCE_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.IN)
        self._active_low = bool(active_low)
        self._debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)

    # Aggiorna lo stato fisico dello sportello tramite polling e debounce software
    def update(self):
        raise NotImplementedError

    # Restituisce True se lo sportello risulta fisicamente chiuso (magnete rilevato)
    def is_closed(self):
        raise NotImplementedError

    # Restituisce True se lo sportello risulta fisicamente aperto
    def is_open(self):
        raise NotImplementedError

    # Restituisce True se lo stato fisico e cambiato nell'ultimo update
    def changed(self):
        raise NotImplementedError

    # Restituisce il livello logico grezzo letto sul pin DO (0 o 1)
    def raw_value(self):
        raise NotImplementedError

    # Permette di invertire a runtime la polarita del pin DO (active_low True/False)
    def set_active_low(self, active_low):
        raise NotImplementedError
