from machine import Pin
from tools.debouncer import Debouncer


class HallSensor:

    DEFAULT_DEBOUNCE_MS = 80

    # Inizializza il sensore a effetto Hall 49E su uscita digitale DO in polling con debounce (1=chiuso, 0=aperto)
    def __init__(self, pin, active_low=False, debounce_ms=DEFAULT_DEBOUNCE_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.IN)
        self._active_low = bool(active_low)
        self._debouncer = Debouncer(debounce_ms=debounce_ms, initial_state=False)

    # Converte il livello logico grezzo del pin DO in stato booleano chiuso/aperto
    def _is_raw_closed(self):
        raw = self._pin.value()
        return (raw == 0) if self._active_low else (raw == 1)

    # Aggiorna lo stato fisico dello sportello tramite polling e debounce software
    def update(self):
        return self._debouncer.update(self._is_raw_closed())

    # Restituisce True se lo sportello risulta fisicamente chiuso (magnete rilevato)
    def is_closed(self):
        return self._debouncer.get_state()

    # Restituisce True se lo sportello risulta fisicamente aperto
    def is_open(self):
        return not self._debouncer.get_state()

    # Restituisce True se lo stato fisico e cambiato nell'ultimo update
    def changed(self):
        return self._debouncer.changed()

    # Restituisce il livello logico grezzo letto sul pin DO (0 o 1)
    def raw_value(self):
        return self._pin.value()

    # Permette di invertire a runtime la polarita del pin DO (active_low True/False)
    def set_active_low(self, active_low):
        self._active_low = bool(active_low)
        self._debouncer.reset(self._is_raw_closed())
