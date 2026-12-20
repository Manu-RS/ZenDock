from machine import Pin, PWM
from tools.non_blocking_timer import NonBlockingTimer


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

    MELODIES = {
        "classic": "A5:180 REST:80 A5:180 REST:80 A5:250",
        "chime": "E5:160 G5:160 C6:280",
        "arpeggio": "C5:120 E5:120 G5:120 C6:240",
        "urgent": "C6:100 REST:60 A5:100 REST:60 C6:100 REST:60 A5:100",
        "zen": "G5:220 E5:220 C5:320",
    }

    NOTES = {
        "REST": 0, "P": 0,
        "C4": 262, "CS4": 277, "D4": 294, "DS4": 311, "E4": 330, "F4": 349,
        "FS4": 370, "G4": 392, "GS4": 415, "A4": 440, "AS4": 466, "B4": 494,
        "C5": 523, "CS5": 554, "D5": 587, "DS5": 622, "E5": 659, "F5": 698,
        "FS5": 740, "G5": 784, "GS5": 831, "A5": 880, "AS5": 932, "B5": 988,
        "C6": 1047,
    }

    def __init__(self, pin, default_duty=DEFAULT_DUTY, default_freq=DEFAULT_FREQUENCY, default_melody=DEFAULT_MELODY, timer_id=-1):
        self._freq = self.DEFAULT_FREQUENCY
        self._duty = self.DEFAULT_DUTY
        self._mel = self.DEFAULT_MELODY
        self.set_default_frequency(default_freq)
        self.set_default_duty(default_duty)
        self.set_default_melody(default_melody)
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.OUT)
        self._pwm = PWM(self._pin, freq=self._freq, duty=0)
        self._t = NonBlockingTimer(0, periodic=False)
        self._q = []
        self._loop = False
        self._pat = None
        self._play = False
        self._muted = False

    def _res_f(self, note):
        if isinstance(note, str):
            f = self.NOTES.get(note.strip().upper())
            if f is None:
                raise ValueError(note)
            return f
        f = int(note)
        if f < 0:
            raise ValueError("freq")
        return f

    def _val_d(self, duty):
        v = int(duty)
        if not (0 <= v <= 1023):
            raise ValueError("duty")
        return v

    def _parse(self, mel, dur):
        if isinstance(mel, str):
            out = []
            for tok in mel.split():
                if ":" in tok:
                    n, d = tok.split(":", 1)
                    out.append((n, int(d)))
                else:
                    out.append((tok, int(dur)))
            return out
        return [(x[0], int(x[1])) if isinstance(x, (tuple, list)) else (x, int(dur)) for x in mel]

    def _next(self):
        while True:
            if not self._q:
                if self._loop and self._pat:
                    self._q = list(self._pat)
                else:
                    self._pwm.duty(0)
                    self._t.stop()
                    self._play = False
                    return False
            f, d, du = self._q.pop(0)
            if d <= 0:
                continue
            if not self._muted and f > 0 and du > 0:
                self._pwm.freq(f)
                self._pwm.duty(du)
            else:
                self._pwm.duty(0)
            self._t.set_interval(d)
            self._t.start()
            self._play = True
            return True

    def set_default_frequency(self, freq_hz):
        f = int(freq_hz)
        if not (self.MIN_FREQUENCY <= f <= self.MAX_FREQUENCY):
            raise ValueError("freq")
        self._freq = f

    def get_default_frequency(self):
        return self._freq

    def set_default_duty(self, duty):
        self._duty = self._val_d(duty)

    def get_default_duty(self):
        return self._duty

    def set_default_melody(self, name):
        k = str(name).strip().lower()
        if k not in self.MELODIES:
            raise ValueError("melody")
        self._mel = k

    def get_default_melody(self):
        return self._mel

    def set_muted(self, muted):
        self._muted = bool(muted)
        if self._muted:
            self.stop()

    def is_muted(self):
        return self._muted

    def is_playing(self):
        return self._play

    def stop(self):
        self._q = []
        self._loop = False
        self._pat = None
        self._play = False
        self._t.stop()
        self._pwm.duty(0)

    def play_tone(self, duration_ms, frequency=None, duty=None, replace=True):
        d = int(duration_ms)
        if d <= 0:
            raise ValueError("dur")
        if replace:
            self.stop()
        if self._muted:
            return
        self._q.append((self._freq if frequency is None else self._res_f(frequency), d, self._duty if duty is None else self._val_d(duty)))
        if not self._play:
            self._next()

    def play_tone_async(self, duration_ms, frequency=None, duty=None):
        self.play_tone(duration_ms, frequency=frequency, duty=duty, replace=True)

    def play_beep(self, duration_ms=120, count=1, pause_ms=80, frequency=None, duty=None, replace=True):
        d, n, p = int(duration_ms), int(count), int(pause_ms)
        if d <= 0 or n <= 0 or p < 0:
            raise ValueError("beep")
        if replace:
            self.stop()
        if self._muted:
            return
        f = self._freq if frequency is None else self._res_f(frequency)
        du = self._duty if duty is None else self._val_d(duty)
        for i in range(n):
            self._q.append((f, d, du))
            if p > 0 and i < n - 1:
                self._q.append((0, p, 0))
        if not self._play:
            self._next()

    def play_melody(self, melody=None, note_duration_ms=DEFAULT_NOTE_MS, pause_ms=DEFAULT_PAUSE_MS, duty=None, loop=False, loop_pause_ms=DEFAULT_LOOP_PAUSE_MS, replace=True):
        if melody is None:
            mel = self.MELODIES[self._mel]
        elif isinstance(melody, str) and melody.strip().lower() in self.MELODIES:
            mel = self.MELODIES[melody.strip().lower()]
        else:
            mel = melody
        du, p, lp = self._duty if duty is None else self._val_d(duty), int(pause_ms), int(loop_pause_ms)
        if p < 0 or lp < 0:
            raise ValueError("pause")
        raw = self._parse(mel, note_duration_ms)
        steps = []
        for i, (note, dur) in enumerate(raw):
            f = self._res_f(note)
            if dur <= 0:
                continue
            steps.append((f, dur, du if f > 0 else 0))
            if p > 0 and f > 0 and i < len(raw) - 1 and self._res_f(raw[i + 1][0]) > 0:
                steps.append((0, p, 0))
        if replace:
            self.stop()
        if self._muted or not steps:
            return
        if loop:
            pat = list(steps) + ([(0, lp, 0)] if lp > 0 else [])
            self._loop = True
            self._pat = pat
            self._q.extend(pat)
        else:
            self._q.extend(steps)
        if not self._play:
            self._next()

    def update(self):
        if not self._play:
            return False
        if self._muted:
            self.stop()
            return False
        return self._next() if self._t.is_expired() else True

    def deinit(self):
        self.stop()
        self._pwm.deinit()
