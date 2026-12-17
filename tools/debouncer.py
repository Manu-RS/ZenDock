from tools.non_blocking_timer import NonBlockingTimer


class Debouncer:

    DEFAULT_DEBOUNCE_MS = 80

    # Inizializza il filtro software antirimbalzo / anti-glitch per ingressi digitali in polling
    def __init__(self, debounce_ms=DEFAULT_DEBOUNCE_MS, initial_state=False):
        self._debounce_ms = int(debounce_ms)
        self._stable_state = bool(initial_state)
        self._last_raw = bool(initial_state)
        self._timer = NonBlockingTimer(self._debounce_ms, periodic=False)
        self._changed = False
        self._rose = False
        self._fell = False

    # Aggiorna lo stato filtrato a partire dalla lettura grezza corrente
    def update(self, raw_state):
        raise NotImplementedError

    # Restituisce lo stato booleano stabile dopo il debounce
    def get_state(self):
        raise NotImplementedError

    # Restituisce True se lo stato stabile e cambiato nell'ultimo update
    def changed(self):
        raise NotImplementedError

    # Restituisce True sul fronte di salita (False -> True) nell'ultimo update
    def rose(self):
        raise NotImplementedError

    # Restituisce True sul fronte di discesa (True -> False) nell'ultimo update
    def fell(self):
        raise NotImplementedError

    # Reimposta forzatamente lo stato stabile del debouncer
    def reset(self, state=False):
        raise NotImplementedError
