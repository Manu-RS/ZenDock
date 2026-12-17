import time


class NonBlockingTimer:

    # Inizializza un timer non bloccante (periodico o one-shot) basato su ticks_ms
    def __init__(self, interval_ms, periodic=True, auto_start=False):
        interval = int(interval_ms)
        if interval < 0:
            raise ValueError("interval_ms must be non-negative.")
        self._interval_ms = interval
        self._periodic = bool(periodic)
        self._running = False
        self._start_ms = 0
        if auto_start:
            self.start()

    # Avvia o riavvia il timer dal timestamp corrente
    def start(self):
        self._start_ms = time.ticks_ms()
        self._running = True

    # Arresta il timer senza scattare
    def stop(self):
        self._running = False

    # Reimposta il conteggio del timer dall'istante corrente
    def reset(self):
        self._start_ms = time.ticks_ms()

    # Restituisce True se il timer e attualmente attivo
    def is_running(self):
        return self._running

    # Verifica se l'intervallo e scaduto (riarma se periodico, ferma se one-shot)
    def is_expired(self):
        if not self._running:
            return False

        now = time.ticks_ms()
        if time.ticks_diff(now, self._start_ms) >= self._interval_ms:
            if self._periodic:
                self._start_ms = now
            else:
                self._running = False
            return True
        return False

    # Aggiorna dinamicamente la durata dell'intervallo in millisecondi
    def set_interval(self, interval_ms):
        interval = int(interval_ms)
        if interval < 0:
            raise ValueError("interval_ms must be non-negative.")
        self._interval_ms = interval

    # Restituisce i millisecondi trascorsi dall'ultimo avvio o reset
    def elapsed_ms(self):
        if not self._running:
            return 0
        elapsed = time.ticks_diff(time.ticks_ms(), self._start_ms)
        return elapsed if elapsed > 0 else 0

    # Restituisce i millisecondi rimanenti prima della scadenza
    def remaining_ms(self):
        if not self._running:
            return 0
        remaining = self._interval_ms - self.elapsed_ms()
        return remaining if remaining > 0 else 0
