from machine import Pin, PWM
from tools.non_blocking_timer import NonBlockingTimer


class Servo:

    DEFAULT_FREQ = 50
    MIN_DUTY = 26
    MAX_DUTY = 123
    MIN_DEGREE = 0
    MAX_DEGREE = 180
    DEFAULT_RELEASE_MS = 600

    # Inizializza il servomotore sul pin PWM con auto-release non bloccante del segnale
    def __init__(self, pin, initial_degree=MIN_DEGREE, auto_release_ms=DEFAULT_RELEASE_MS):
        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.OUT)
        self._pwm = PWM(self._pin, freq=self.DEFAULT_FREQ, duty=0)
        self._auto_release_ms = self._validate_release_ms(auto_release_ms)
        self._release_timer = NonBlockingTimer(self._auto_release_ms or 0, periodic=False)
        self._energized = False
        self._current_degree = self.MIN_DEGREE
        self.set_angle(initial_degree)

    # Valida il timeout di auto-release PWM in millisecondi (None o 0 = disabilitato)
    def _validate_release_ms(self, release_ms):
        if release_ms is None:
            return None
        value = int(release_ms)
        if value < 0:
            raise ValueError("auto_release_ms must be non-negative or None.")
        return value if value > 0 else None

    # Imposta direttamente il duty cycle verificando i limiti meccanici
    def _set_duty(self, value):
        if not (self.MIN_DUTY <= value <= self.MAX_DUTY):
            raise ValueError(
                f"Duty cycle must be in range [{self.MIN_DUTY}; {self.MAX_DUTY}]."
            )
        self._pwm.duty(value)

    # Restituisce l'angolo corrente del servomotore (0 - 180)
    def get_degree(self):
        return self._current_degree

    # Imposta l'angolo del servomotore (0 - 180) e avvia il timer di auto-release se abilitato
    def set_angle(self, degree, hold=False):
        if not (self.MIN_DEGREE <= degree <= self.MAX_DEGREE):
            raise ValueError(
                f"Degree must be in range [{self.MIN_DEGREE}; {self.MAX_DEGREE}]."
            )

        duty = int((degree / self.MAX_DEGREE) * (self.MAX_DUTY - self.MIN_DUTY) + self.MIN_DUTY)
        self._set_duty(duty)
        self._current_degree = degree
        self._energized = True

        if not hold and self._auto_release_ms is not None:
            self._release_timer.set_interval(self._auto_release_ms)
            self._release_timer.start()
        else:
            self._release_timer.stop()

    # Sposta il servomotore nella posizione minima (0 gradi)
    def move_to_min(self):
        self.set_angle(self.MIN_DEGREE)

    # Sposta il servomotore nella posizione centrale (90 gradi)
    def move_center(self):
        self.set_angle((self.MIN_DEGREE + self.MAX_DEGREE) // 2)

    # Sposta il servomotore nella posizione massima (180 gradi)
    def move_to_max(self):
        self.set_angle(self.MAX_DEGREE)

    # Sposta il servomotore di un incremento relativo rispetto all'angolo attuale
    def move_by(self, delta_degree):
        target = max(self.MIN_DEGREE, min(self.MAX_DEGREE, self._current_degree + delta_degree))
        self.set_angle(target)

    # Toglie il segnale PWM (duty=0) per evitare ronzii e surriscaldamento a riposo
    def release(self):
        self._release_timer.stop()
        self._pwm.duty(0)
        self._energized = False

    # Aggiorna il timer di auto-release nel loop principale; restituisce True quando rilascia il PWM
    def update(self):
        if self._energized and self._release_timer.is_expired():
            self.release()
            return True
        return False

    # Restituisce True se il segnale PWM del servomotore e attualmente attivo
    def is_energized(self):
        return self._energized

    # Restituisce True se il servomotore e nella finestra temporale di posizionamento
    def is_moving(self):
        return self._release_timer.is_running()

    # Aggiorna dinamicamente il timeout di auto-release PWM (None o 0 per disabilitare)
    def set_auto_release(self, release_ms):
        self._auto_release_ms = self._validate_release_ms(release_ms)
        if self._auto_release_ms is None:
            self._release_timer.stop()
        else:
            self._release_timer.set_interval(self._auto_release_ms)

    # Rilascia la risorsa PWM disalimentando il segnale del servo
    def deinit(self):
        self.release()
        self._pwm.deinit()
