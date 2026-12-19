from machine import Pin, PWM
from tools import NonBlockingTimer


class Buzzer:

    DEFAULT_FREQUENCY = 880
    MIN_FREQUENCY = 600
    MAX_FREQUENCY = 2400
    DEFAULT_DUTY = 512
    MIN_DUTY = 0
    MAX_DUTY = 1023
    DEFAULT_NOTE_MS = 200
    DEFAULT_PAUSE_MS = 30
    DEFAULT_LOOP_PAUSE_MS = 400
    DEFAULT_MELODY = "classic"

    # Set di melodie pre-programmate selezionabili anche da Dashboard Node-RED
    MELODIES = {
        "classic": "A5:180 REST:80 A5:180 REST:80 A5:250",
        "chime": "E5:160 G5:160 C6:280",
        "arpeggio": "C5:120 E5:120 G5:120 C6:240",
        "urgent": "C6:100 REST:60 A5:100 REST:60 C6:100 REST:60 A5:100",
        "zen": "G5:220 E5:220 C5:320",
    }

    # Frequenze standard (Hz) per facilitare la scrittura delle melodie
    NOTES = {
        "REST": 0, "P": 0,
        "C4": 262, "CS4": 277, "D4": 294, "DS4": 311, "E4": 330, "F4": 349,
        "FS4": 370, "G4": 392, "GS4": 415, "A4": 440, "AS4": 466, "B4": 494,
        "C5": 523, "CS5": 554, "D5": 587, "DS5": 622, "E5": 659, "F5": 698,
        "FS5": 740, "G5": 784, "GS5": 831, "A5": 880, "AS5": 932, "B5": 988,
        "C6": 1047,
    }

    # Inizializza il buzzer passivo sul pin PWM con coda toni/melodie 100% non bloccante
    def __init__(
        self,
        pin,
        default_duty=DEFAULT_DUTY,
        default_freq=DEFAULT_FREQUENCY,
        default_melody=DEFAULT_MELODY,
        timer_id=-1,
    ):
        self._default_freq = self.DEFAULT_FREQUENCY
        self._default_duty = self.DEFAULT_DUTY
        self._default_melody = self.DEFAULT_MELODY
        self.set_default_frequency(default_freq)
        self.set_default_duty(default_duty)
        self.set_default_melody(default_melody)

        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.OUT)
        self._pwm = PWM(self._pin, freq=self._default_freq, duty=0)

        self._step_timer = NonBlockingTimer(0, periodic=False)
        self._queue = []
        self._loop = False
        self._loop_pattern = None
        self._playing = False
        self._muted = False

    # Converte il nome della nota (es. 'A5') o un intero nella frequenza in Hz
    def _resolve_frequency(self, note):
        if isinstance(note, str):
            freq = self.NOTES.get(note.strip().upper())
            if freq is None:
                raise ValueError(f"Unknown note: {note}")
            return freq
        freq = int(note)
        if freq < 0:
            raise ValueError("Frequency must be non-negative.")
        return freq

    # Valida un duty cycle PWM (0 - 1023)
    def _validate_duty(self, duty):
        val = int(duty)
        if not (self.MIN_DUTY <= val <= self.MAX_DUTY):
            raise ValueError(
                f"Duty cycle must be in range [{self.MIN_DUTY}; {self.MAX_DUTY}]."
            )
        return val

    # Analizza una melodia in formato stringa ('C4:200 E4:200') o lista di tuple/note
    def _parse_melody(self, melody, default_duration):
        if isinstance(melody, str):
            parsed = []
            for token in melody.split():
                if ":" in token:
                    note_part, dur_part = token.split(":", 1)
                    parsed.append((note_part, int(dur_part)))
                else:
                    parsed.append((token, int(default_duration)))
            return parsed

        parsed = []
        for item in melody:
            if isinstance(item, (tuple, list)):
                parsed.append((item[0], int(item[1])))
            else:
                parsed.append((item, int(default_duration)))
        return parsed

    # Avanza allo step successivo della coda (o ricarica il loop se attivo)
    def _start_next_step(self):
        while True:
            if not self._queue:
                if self._loop and self._loop_pattern:
                    self._queue = list(self._loop_pattern)
                else:
                    self._pwm.duty(0)
                    self._step_timer.stop()
                    self._playing = False
                    return False

            freq, duration_ms, pwm_duty = self._queue.pop(0)
            if duration_ms <= 0:
                continue

            if not self._muted and freq > 0 and pwm_duty > 0:
                self._pwm.freq(freq)
                self._pwm.duty(pwm_duty)
            else:
                self._pwm.duty(0)

            self._step_timer.set_interval(duration_ms)
            self._step_timer.start()
            self._playing = True
            return True

    # Imposta la frequenza predefinita per toni/beep nel range ammesso (600 - 2400 Hz)
    def set_default_frequency(self, freq_hz):
        freq = int(freq_hz)
        if not (self.MIN_FREQUENCY <= freq <= self.MAX_FREQUENCY):
            raise ValueError(
                f"Default frequency must be in range [{self.MIN_FREQUENCY}; {self.MAX_FREQUENCY}]."
            )
        self._default_freq = freq

    # Restituisce la frequenza predefinita configurata in Hz
    def get_default_frequency(self):
        return self._default_freq

    # Imposta il duty cycle predefinito del PWM (0 - 1023)
    def set_default_duty(self, duty):
        self._default_duty = self._validate_duty(duty)

    # Restituisce il duty cycle predefinito configurato
    def get_default_duty(self):
        return self._default_duty

    # Imposta la melodia predefinita scegliendo tra i preset di MELODIES
    def set_default_melody(self, name):
        key = str(name).strip().lower()
        if key not in self.MELODIES:
            raise ValueError(f"Unknown melody preset: {name}")
        self._default_melody = key

    # Restituisce il nome della melodia predefinita configurata
    def get_default_melody(self):
        return self._default_melody

    # Attiva o disattiva la modalita silenziosa senza alterare il resto del codice
    def set_muted(self, muted):
        self._muted = bool(muted)
        if self._muted:
            self.stop()

    # Restituisce True se il buzzer e attualmente silenziato
    def is_muted(self):
        return self._muted

    # Restituisce True se un tono o una melodia e in riproduzione
    def is_playing(self):
        return self._playing

    # Silenzia immediatamente il buzzer e svuota la coda non bloccante
    def stop(self):
        self._queue = []
        self._loop = False
        self._loop_pattern = None
        self._playing = False
        self._step_timer.stop()
        self._pwm.duty(0)

    # Accoda un singolo tono in modo 100% non bloccante (replace=True interrompe il suono corrente)
    def play_tone(self, duration_ms, frequency=None, duty=None, replace=True):
        duration = int(duration_ms)
        if duration <= 0:
            raise ValueError("Duration must be strictly positive.")

        if replace:
            self.stop()

        if self._muted:
            return

        freq = self._default_freq if frequency is None else self._resolve_frequency(frequency)
        pwm_duty = self._default_duty if duty is None else self._validate_duty(duty)
        self._queue.append((freq, duration, pwm_duty))

        if not self._playing:
            self._start_next_step()

    # Alias retrocompatibile di play_tone (ora 100% non bloccante via update())
    def play_tone_async(self, duration_ms, frequency=None, duty=None):
        self.play_tone(duration_ms, frequency=frequency, duty=duty, replace=True)

    # Accoda uno o piu beep brevi separati da pausa (es. feedback UI, Hall fault, telefono assente)
    def play_beep(
        self,
        duration_ms=120,
        count=1,
        pause_ms=80,
        frequency=None,
        duty=None,
        replace=True,
    ):
        duration = int(duration_ms)
        beeps = int(count)
        pause = int(pause_ms)
        if duration <= 0 or beeps <= 0 or pause < 0:
            raise ValueError("Invalid beep parameters.")

        if replace:
            self.stop()

        if self._muted:
            return

        freq = self._default_freq if frequency is None else self._resolve_frequency(frequency)
        pwm_duty = self._default_duty if duty is None else self._validate_duty(duty)

        for idx in range(beeps):
            self._queue.append((freq, duration, pwm_duty))
            if pause > 0 and idx < beeps - 1:
                self._queue.append((0, pause, 0))

        if not self._playing:
            self._start_next_step()

    # Riproduce una melodia (preset MELODIES, stringa o lista) in modo 100% non bloccante
    def play_melody(
        self,
        melody=None,
        note_duration_ms=DEFAULT_NOTE_MS,
        pause_ms=DEFAULT_PAUSE_MS,
        duty=None,
        loop=False,
        loop_pause_ms=DEFAULT_LOOP_PAUSE_MS,
        replace=True,
    ):
        if melody is None:
            resolved_melody = self.MELODIES[self._default_melody]
        elif isinstance(melody, str) and melody.strip().lower() in self.MELODIES:
            resolved_melody = self.MELODIES[melody.strip().lower()]
        else:
            resolved_melody = melody

        pwm_duty = self._default_duty if duty is None else self._validate_duty(duty)
        pause = int(pause_ms)
        loop_pause = int(loop_pause_ms)
        if pause < 0 or loop_pause < 0:
            raise ValueError("Pause durations must be non-negative.")

        raw_steps = self._parse_melody(resolved_melody, note_duration_ms)
        steps = []
        total = len(raw_steps)
        for idx, (note, duration) in enumerate(raw_steps):
            freq = self._resolve_frequency(note)
            dur = int(duration)
            if dur <= 0:
                continue
            steps.append((freq, dur, pwm_duty if freq > 0 else 0))

            # Aggiunge una breve separazione tra note sonore consecutive senza alterare le pause REST
            if pause > 0 and freq > 0 and idx < total - 1:
                next_freq = self._resolve_frequency(raw_steps[idx + 1][0])
                if next_freq > 0:
                    steps.append((0, pause, 0))

        if replace:
            self.stop()

        if self._muted or not steps:
            return

        if loop:
            pattern = list(steps)
            if loop_pause > 0:
                pattern.append((0, loop_pause, 0))
            self._loop = True
            self._loop_pattern = pattern
            self._queue.extend(pattern)
        else:
            self._queue.extend(steps)

        if not self._playing:
            self._start_next_step()

    # Avanza la coda toni/melodie nel loop principale; restituisce True mentre sta suonando
    def update(self):
        if not self._playing:
            return False

        if self._muted:
            self.stop()
            return False

        if self._step_timer.is_expired():
            return self._start_next_step()

        return True

    # Ferma il suono e rilascia la risorsa PWM
    def deinit(self):
        self.stop()
        self._pwm.deinit()
