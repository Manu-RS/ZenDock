from machine import Pin, time_pulse_us
from time import sleep_us
from tools.non_blocking_timer import NonBlockingTimer


class Ultrasonic:

    DEFAULT_TIMEOUT_US = 12000
    DEFAULT_SAMPLE_MS = 150
    DEFAULT_HAND_CM = 10.0
    MIN_HAND_CM = 5.0
    MAX_HAND_CM = 20.0
    SOUND_SPEED_CM_PER_US = 0.0343
    MIN_VALID_CM = 1.5
    MAX_VALID_CM = 400.0
    MEDIAN_WINDOW_SIZE = 3
    MAX_MISSES_BEFORE_CLEAR = 2

    # Inizializza il sensore ultrasuoni HC-SR04 (ECHO input-only, timeout breve non bloccante)
    def __init__(
        self,
        pin_trig,
        pin_echo,
        sample_ms=DEFAULT_SAMPLE_MS,
        timeout_us=DEFAULT_TIMEOUT_US,
        hand_threshold_cm=DEFAULT_HAND_CM,
    ):
        self._trig = pin_trig if isinstance(pin_trig, Pin) else Pin(pin_trig, Pin.OUT)
        self._echo = pin_echo if isinstance(pin_echo, Pin) else Pin(pin_echo, Pin.IN)
        self._trig.value(0)
        self._timeout_us = int(timeout_us)
        self._hand_threshold_cm = float(hand_threshold_cm)
        self._timer = NonBlockingTimer(sample_ms, periodic=True)
        self._window = []
        self._miss_count = 0
        self._last_distance_cm = None
        self._hand_detected = False
        self._hand_triggered = False

    # Misura la distanza istantanea in centimetri (None se fuori portata/timeout)
    def measure_cm(self):
        self._trig.value(0)
        sleep_us(2)
        self._trig.value(1)
        sleep_us(10)
        self._trig.value(0)

        duration = time_pulse_us(self._echo, 1, self._timeout_us)
        if duration < 0:
            return None

        cm = round((duration / 2.0) * self.SOUND_SPEED_CM_PER_US, 1)
        if cm < self.MIN_VALID_CM or cm > self.MAX_VALID_CM:
            return None
        return cm

    # Calcola la mediana sulla finestra scorrevole di letture valide
    def _median(self, values):
        n = len(values)
        if n == 1:
            return values[0]
        if n == 2:
            return round((values[0] + values[1]) / 2.0, 1)
        if n == 3:
            a, b, c = values[0], values[1], values[2]
            if a > b:
                a, b = b, a
            if b > c:
                b = c
            return b if a <= b else a
        ordered = sorted(values)
        mid = n // 2
        if n % 2 == 1:
            return ordered[mid]
        return round((ordered[mid - 1] + ordered[mid]) / 2.0, 1)

    # Esegue una misura filtrata cadenzata dal timer non bloccante
    def update(self):
        self._hand_triggered = False

        should_read = (not self._timer.is_running()) or self._timer.is_expired()
        if not should_read:
            return False

        if not self._timer.is_running():
            self._timer.start()

        cm = self.measure_cm()
        if cm is not None:
            self._miss_count = 0
            self._window.append(cm)
            if len(self._window) > self.MEDIAN_WINDOW_SIZE:
                self._window.pop(0)
            self._last_distance_cm = self._median(self._window)
        else:
            self._miss_count += 1
            if self._miss_count >= self.MAX_MISSES_BEFORE_CLEAR:
                self._window = []
                self._last_distance_cm = None

        now_near = (
            self._last_distance_cm is not None
            and self._last_distance_cm <= self._hand_threshold_cm
        )
        self._hand_triggered = now_near and (not self._hand_detected)
        self._hand_detected = now_near
        return True

    # Restituisce l'ultima distanza filtrata (mediana) in centimetri
    def get_distance_cm(self):
        return self._last_distance_cm

    # Restituisce True se una mano e rilevata sotto la soglia configurata
    def is_hand_near(self, max_cm=None):
        if self._last_distance_cm is None:
            return False
        limit = self._hand_threshold_cm if max_cm is None else float(max_cm)
        return self._last_distance_cm <= limit

    # Restituisce True sul fronte di rilevamento mano (singolo gesto di passaggio)
    def hand_triggered(self):
        return self._hand_triggered

    # Aggiorna a runtime la soglia di rilevamento mano in centimetri
    def set_hand_threshold(self, max_cm):
        limit = float(max_cm)
        if limit <= 0:
            raise ValueError("max_cm must be strictly positive.")
        self._hand_threshold_cm = limit
