class HysteresisSwitch:

    # Inizializza un comparatore a doppia soglia (attiva sotto enter_threshold, disattiva sopra exit_threshold)
    def __init__(self, enter_threshold, exit_threshold, initial_state=False):
        self._enter_threshold = float(enter_threshold)
        self._exit_threshold = float(exit_threshold)
        self._state = bool(initial_state)
        self._changed = False

    # Aggiorna lo stato booleano applicando l'isteresi al valore misurato
    def update(self, value):
        raise NotImplementedError

    # Restituisce lo stato corrente del comparatore
    def get_state(self):
        raise NotImplementedError

    # Restituisce True se lo stato e commutato nell'ultimo aggiornamento
    def changed(self):
        raise NotImplementedError

    # Aggiorna dinamicamente le soglie di ingresso e uscita
    def set_thresholds(self, enter_threshold, exit_threshold):
        raise NotImplementedError
