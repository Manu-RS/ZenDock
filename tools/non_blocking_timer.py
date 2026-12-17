import time


class NonBlockingTimer:

    # Inizializza un timer non bloccante (periodico o one-shot) basato su ticks_ms
    def __init__(self, interval_ms, periodic=True, auto_start=False):
        self._interval_ms = int(interval_ms)
        self._periodic = bool(periodic)
        self._running = False
        self._start_ms = 0
        if auto_start:
            self.start()

    # Avvia o riavvia il timer dal timestamp corrente
    def start(self):
        raise NotImplementedError

    # Arresta il timer senza scattare
    def stop(self):
        raise NotImplementedError

    # Reimposta il conteggio del timer dall'istante corrente
    def reset(self):
        raise NotImplementedError

    # Restituisce True se il timer e attualmente attivo
    def is_running(self):
        raise NotImplementedError

    # Verifica se l'intervallo e scaduto (riarma se periodico, ferma se one-shot)
    def is_expired(self):
        raise NotImplementedError

    # Aggiorna dinamicamente la durata dell'intervallo in millisecondi
    def set_interval(self, interval_ms):
        raise NotImplementedError

    # Restituisce i millisecondi trascorsi dall'ultimo avvio o reset
    def elapsed_ms(self):
        raise NotImplementedError

    # Restituisce i millisecondi rimanenti prima della scadenza
    def remaining_ms(self):
        raise NotImplementedError
