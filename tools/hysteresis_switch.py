class HysteresisSwitch:

    # Inizializza un comparatore a doppia soglia (attiva sotto enter_threshold, disattiva sopra exit_threshold)
    def __init__(self, enter_threshold, exit_threshold, initial_state=False):
        enter_val = float(enter_threshold)
        exit_val = float(exit_threshold)
        if enter_val > exit_val:
            raise ValueError("enter_threshold must be less than or equal to exit_threshold.")

        self._enter_threshold = enter_val
        self._exit_threshold = exit_val
        self._state = bool(initial_state)
        self._changed = False

    # Aggiorna lo stato booleano applicando l'isteresi al valore misurato
    def update(self, value):
        val = float(value)
        prev = self._state

        if not self._state and val <= self._enter_threshold:
            self._state = True
        elif self._state and val >= self._exit_threshold:
            self._state = False

        self._changed = self._state != prev
        return self._state

    # Restituisce lo stato corrente del comparatore
    def get_state(self):
        return self._state

    # Restituisce True se lo stato e commutato nell'ultimo aggiornamento
    def changed(self):
        return self._changed

    # Aggiorna dinamicamente le soglie di ingresso e uscita
    def set_thresholds(self, enter_threshold, exit_threshold):
        enter_val = float(enter_threshold)
        exit_val = float(exit_threshold)
        if enter_val > exit_val:
            raise ValueError("enter_threshold must be less than or equal to exit_threshold.")
        self._enter_threshold = enter_val
        self._exit_threshold = exit_val
