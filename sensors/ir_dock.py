from machine import Pin
from tools import Debouncer


class IrDock:

    LOGIC_AND = "AND"
    LOGIC_OR = "OR"
    DEFAULT_DEBOUNCE_MS = 100

    # Inizializza la doppia fotocellula IR in polling (pin input-only, anti-glitch Wi-Fi)
    def __init__(
        self,
        pin_ir1,
        pin_ir2,
        logic=LOGIC_AND,
        active_low=True,
        debounce_ms=DEFAULT_DEBOUNCE_MS,
    ):
        self._pin1 = pin_ir1 if isinstance(pin_ir1, Pin) else Pin(pin_ir1, Pin.IN)
        self._pin2 = pin_ir2 if isinstance(pin_ir2, Pin) else Pin(pin_ir2, Pin.IN)
        self._logic = logic
        self._active_low = bool(active_low)
        self._debouncer1 = Debouncer(debounce_ms=debounce_ms, initial_state=False)
        self._debouncer2 = Debouncer(debounce_ms=debounce_ms, initial_state=False)

    # Aggiorna entrambi i canali IR con debounce software nel loop principale
    def update(self):
        raise NotImplementedError

    # Restituisce True se lo smartphone e rilevato nel vano secondo la logica AND o OR
    def is_phone_present(self):
        raise NotImplementedError

    # Restituisce la tupla booleana (ir1_attivo, ir2_attivo) dopo debounce
    def get_channels(self):
        raise NotImplementedError

    # Cambia a runtime la logica di rilevamento tra 'AND' e 'OR'
    def set_logic(self, logic):
        raise NotImplementedError

    # Permette di invertire a runtime la polarita dei moduli IR (active_low True/False)
    def set_active_low(self, active_low):
        raise NotImplementedError
