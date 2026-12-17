from machine import Pin
from tools import NonBlockingTimer


class Ultrasonic:

    DEFAULT_TIMEOUT_US = 12000
    DEFAULT_SAMPLE_MS = 120
    DEFAULT_HAND_CM = 15.0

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
        self._timeout_us = int(timeout_us)
        self._hand_threshold_cm = float(hand_threshold_cm)
        self._timer = NonBlockingTimer(sample_ms, periodic=True)
        self._last_distance_cm = None
        self._hand_detected = False
        self._hand_triggered = False

    # Esegue una misura filtrata cadenzata dal timer non bloccante
    def update(self):
        raise NotImplementedError

    # Misura la distanza istantanea in centimetri (None se fuori portata/timeout)
    def measure_cm(self):
        raise NotImplementedError

    # Restituisce l'ultima distanza filtrata (mediana) in centimetri
    def get_distance_cm(self):
        raise NotImplementedError

    # Restituisce True se una mano e rilevata sotto la soglia configurata
    def is_hand_near(self, max_cm=None):
        raise NotImplementedError

    # Restituisce True sul fronte di rilevamento mano (singolo gesto di passaggio)
    def hand_triggered(self):
        raise NotImplementedError

    # Aggiorna a runtime la soglia di rilevamento mano in centimetri
    def set_hand_threshold(self, max_cm):
        raise NotImplementedError
