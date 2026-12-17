from time import ticks_ms, ticks_diff


class NonBlockingTimer:

    # Inizializza un timer software non bloccante basato su ticks_ms()
    def __init__(self, duration_ms, callback=None, repeat=False, auto_start=False):
        self._duration_ms = self._validate_duration(duration_ms)
        self._callback = self._validate_callback(callback)
        self._repeat = bool(repeat)

        self._start_ms = 0
        self._elapsed_before_pause_ms = 0
        self._running = False
        self._paused = False
        self._expired = False

        if auto_start:
            self.start()

    # Valida e converte la durata in un intero positivo di millisecondi
    def _validate_duration(self, duration_ms):
        if isinstance(duration_ms, bool):
            raise ValueError("Duration must be a positive integer in milliseconds.")
        value = int(duration_ms)
        if value <= 0:
            raise ValueError("Duration must be a positive integer in milliseconds.")
        return value

    # Verifica che la callback sia invocabile oppure None
    def _validate_callback(self, callback):
        if callback is not None and not callable(callback):
            raise TypeError("Callback must be callable or None.")
        return callback

    # Avvia il timer da zero, opzionalmente aggiornandone la durata
    def start(self, duration_ms=None):
        if duration_ms is not None:
            self._duration_ms = self._validate_duration(duration_ms)

        self._start_ms = ticks_ms()
        self._elapsed_before_pause_ms = 0
        self._running = True
        self._paused = False
        self._expired = False

    # Ferma e azzera completamente il timer
    def stop(self):
        self._running = False
        self._paused = False
        self._expired = False
        self._elapsed_before_pause_ms = 0

    # Azzera il tempo trascorso mantenendo lo stato corrente (avviato, in pausa o fermo)
    def reset(self):
        self._elapsed_before_pause_ms = 0
        self._expired = False
        if self._running:
            self._start_ms = ticks_ms()

    # Riavvia il timer da zero (alias esplicito di start)
    def restart(self, duration_ms=None):
        self.start(duration_ms)

    # Mette in pausa il timer conservando il tempo già trascorso
    def pause(self):
        if not self._running:
            return

        self._elapsed_before_pause_ms += ticks_diff(ticks_ms(), self._start_ms)
        self._running = False
        self._paused = True

    # Riprende un timer messo in pausa dal punto in cui si era fermato
    def resume(self):
        if not self._paused:
            return

        self._start_ms = ticks_ms()
        self._running = True
        self._paused = False

    # Controlla lo stato nel loop principale; restituisce True ed esegue la callback allo scadere
    def update(self):
        if not self._running:
            return False

        now = ticks_ms()
        elapsed = self._elapsed_before_pause_ms + ticks_diff(now, self._start_ms)

        if elapsed < self._duration_ms:
            return False

        if self._repeat:
            self._start_ms = now
            self._elapsed_before_pause_ms = 0
        else:
            self._running = False
            self._paused = False
            self._expired = True
            self._elapsed_before_pause_ms = self._duration_ms

        if self._callback is not None:
            self._callback()

        return True

    # Restituisce True se il timer è attualmente in esecuzione
    def is_running(self):
        return self._running

    # Restituisce True se il timer è attualmente in pausa
    def is_paused(self):
        return self._paused

    # Restituisce True se un timer one-shot è scaduto
    def is_expired(self):
        if self._expired:
            return True
        if self._running and not self._repeat:
            elapsed = self._elapsed_before_pause_ms + ticks_diff(ticks_ms(), self._start_ms)
            return elapsed >= self._duration_ms
        return False

    # Restituisce il tempo trascorso in millisecondi (limitato alla durata impostata)
    def elapsed_ms(self):
        if self._running:
            elapsed = self._elapsed_before_pause_ms + ticks_diff(ticks_ms(), self._start_ms)
        elif self._paused or self._expired:
            elapsed = self._elapsed_before_pause_ms
        else:
            return 0

        if elapsed < 0:
            return 0
        if elapsed > self._duration_ms:
            return self._duration_ms
        return elapsed

    # Restituisce il tempo rimanente in millisecondi
    def remaining_ms(self):
        return max(0, self._duration_ms - self.elapsed_ms())

    # Restituisce l'avanzamento del timer nell'intervallo [0.0; 1.0]
    def progress(self):
        return self.elapsed_ms() / self._duration_ms

    # Restituisce la durata configurata in millisecondi
    def get_duration(self):
        return self._duration_ms

    # Aggiorna la durata del timer in millisecondi
    def set_duration(self, duration_ms):
        self._duration_ms = self._validate_duration(duration_ms)

    # Attiva o disattiva la modalità ripetitiva (periodica)
    def set_repeat(self, repeat):
        self._repeat = bool(repeat)

    # Imposta o rimuove la funzione di callback eseguita allo scadere
    def set_callback(self, callback):
        self._callback = self._validate_callback(callback)
