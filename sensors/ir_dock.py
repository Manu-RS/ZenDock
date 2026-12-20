from machine import Pin
from tools.debouncer import Debouncer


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
        self._logic = self.LOGIC_AND
        self.set_logic(logic)
        self._active_low = bool(active_low)
        self._debouncer1 = Debouncer(debounce_ms=debounce_ms, initial_state=False)
        self._debouncer2 = Debouncer(debounce_ms=debounce_ms, initial_state=False)

    # Converte il livello grezzo del singolo pin IR in rilevamento booleano
    def _is_pin_active(self, pin):
        raw = pin.value()
        return (raw == 0) if self._active_low else (raw == 1)

    # Aggiorna entrambi i canali IR con debounce software nel loop principale
    def update(self):
        self._debouncer1.update(self._is_pin_active(self._pin1))
        self._debouncer2.update(self._is_pin_active(self._pin2))
        return self.is_phone_present()

    # Restituisce True se lo smartphone e rilevato nel vano secondo la logica AND o OR
    def is_phone_present(self):
        ch1 = self._debouncer1.get_state()
        ch2 = self._debouncer2.get_state()
        if self._logic == self.LOGIC_AND:
            return ch1 and ch2
        return ch1 or ch2

    # Restituisce la tupla booleana (ir1_attivo, ir2_attivo) dopo debounce
    def get_channels(self):
        return (self._debouncer1.get_state(), self._debouncer2.get_state())

    # Restituisce i livelli logici grezzi letti sui due pin IR (raw1, raw2)
    def raw_values(self):
        return (self._pin1.value(), self._pin2.value())

    # Cambia a runtime la logica di rilevamento tra 'AND' e 'OR'
    def set_logic(self, logic):
        mode = str(logic).strip().upper()
        if mode not in (self.LOGIC_AND, self.LOGIC_OR):
            raise ValueError("Logic must be 'AND' or 'OR'.")
        self._logic = mode

    # Permette di invertire a runtime la polarita dei moduli IR (active_low True/False)
    def set_active_low(self, active_low):
        self._active_low = bool(active_low)
        self._debouncer1.reset(self._is_pin_active(self._pin1))
        self._debouncer2.reset(self._is_pin_active(self._pin2))
