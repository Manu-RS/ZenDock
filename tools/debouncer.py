from tools.non_blocking_timer import NonBlockingTimer


class Debouncer:

    DEFAULT_DEBOUNCE_MS = 80

    # Inizializza il filtro software antirimbalzo / anti-glitch per ingressi digitali in polling
    def __init__(self, debounce_ms=DEFAULT_DEBOUNCE_MS, initial_state=False):
        self._debounce_ms = max(0, int(debounce_ms))
        self._stable_state = bool(initial_state)
        self._last_raw = bool(initial_state)
        self._timer = NonBlockingTimer(self._debounce_ms, periodic=False)
        self._changed = False
        self._rose = False
        self._fell = False

    # Aggiorna lo stato filtrato a partire dalla lettura grezza corrente
    def update(self, raw_state):
        raw = bool(raw_state)
        self._changed = False
        self._rose = False
        self._fell = False

        if raw != self._last_raw:
            self._last_raw = raw
            if raw != self._stable_state:
                if self._debounce_ms == 0:
                    self._stable_state = raw
                    self._changed = True
                    self._rose = raw
                    self._fell = not raw
                else:
                    self._timer.start()
            else:
                self._timer.stop()
        elif raw != self._stable_state:
            if not self._timer.is_running():
                self._timer.start()
            if self._timer.is_expired():
                self._stable_state = raw
                self._changed = True
                self._rose = raw
                self._fell = not raw

        return self._stable_state

    # Restituisce lo stato booleano stabile dopo il debounce
    def get_state(self):
        return self._stable_state

    # Restituisce True se lo stato stabile e cambiato nell'ultimo update
    def changed(self):
        return self._changed

    # Restituisce True sul fronte di salita (False -> True) nell'ultimo update
    def rose(self):
        return self._rose

    # Restituisce True sul fronte di discesa (True -> False) nell'ultimo update
    def fell(self):
        return self._fell

    # Reimposta forzatamente lo stato stabile del debouncer
    def reset(self, state=False):
        val = bool(state)
        self._stable_state = val
        self._last_raw = val
        self._timer.stop()
        self._changed = False
        self._rose = False
        self._fell = False
