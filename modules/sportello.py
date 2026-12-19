from sensors.servo import Servo
from tools.non_blocking_timer import NonBlockingTimer


class Sportello:

    DEFAULT_ANGOLO_CHIUSO = 180
    DEFAULT_ANGOLO_APERTO = 10
    DEFAULT_CONFIRM_MS = 1500

    STATE_OPEN = "OPEN"
    STATE_CLOSING = "CLOSING"
    STATE_CLOSED = "CLOSED"
    STATE_FAULT = "FAULT"

    FAULT_CLOSE_TIMEOUT = "close_timeout"
    FAULT_UNEXPECTED_OPEN = "unexpected_open"

    # Inizializza lo sportello (servo + verifica fisica opzionale HallSensor: 1=chiuso, 0=aperto)
    def __init__(
        self,
        pin,
        angolo_chiuso=DEFAULT_ANGOLO_CHIUSO,
        angolo_aperto=DEFAULT_ANGOLO_APERTO,
        inizia_aperto=False,
        hall_sensor=None,
        confirm_ms=DEFAULT_CONFIRM_MS,
        auto_release_ms=Servo.DEFAULT_RELEASE_MS,
        auto_reopen_on_fault=True,
    ):
        self._validate_angles(angolo_chiuso, angolo_aperto)
        confirm_timeout = int(confirm_ms)
        if confirm_timeout < 0:
            raise ValueError("confirm_ms must be non-negative.")

        self._angolo_chiuso = angolo_chiuso
        self._angolo_aperto = angolo_aperto
        self._aperto = bool(inizia_aperto)
        self._hall_sensor = hall_sensor
        self._auto_reopen_on_fault = bool(auto_reopen_on_fault)
        self._confirm_timer = NonBlockingTimer(confirm_timeout, periodic=False)
        self._fault_detected = False
        self._fault_reason = None

        angolo_iniziale = self._angolo_aperto if self._aperto else self._angolo_chiuso
        if isinstance(pin, Servo):
            self._servo = pin
            self._servo.set_angle(angolo_iniziale)
        else:
            self._servo = Servo(
                pin,
                initial_degree=angolo_iniziale,
                auto_release_ms=auto_release_ms,
            )

        if self._aperto:
            self._state = self.STATE_OPEN
        elif self._hall_sensor is not None:
            # Al boot il timer di conferma parte al primo update() per evitare falsi timeout di avvio
            self._state = self.STATE_CLOSING
        else:
            self._state = self.STATE_CLOSED

    # Verifica che gli angoli di taratura rientrino nei limiti meccanici del servo
    def _validate_angles(self, angolo_chiuso, angolo_aperto):
        if not (Servo.MIN_DEGREE <= angolo_chiuso <= Servo.MAX_DEGREE):
            raise ValueError("angolo_chiuso deve essere tra 0 e 180.")
        if not (Servo.MIN_DEGREE <= angolo_aperto <= Servo.MAX_DEGREE):
            raise ValueError("angolo_aperto deve essere tra 0 e 180.")

    # Registra un'anomalia fisica dello sportello e forza la riapertura di sicurezza se abilitata
    def _trigger_fault(self, reason):
        self._confirm_timer.stop()
        self._fault_detected = True
        self._fault_reason = reason
        if self._auto_reopen_on_fault:
            self._servo.set_angle(self._angolo_aperto)
            self._aperto = True
        self._state = self.STATE_FAULT

    # Porta lo sportello nella posizione aperta (10 gradi di default)
    def apri(self):
        self._confirm_timer.stop()
        self._fault_detected = False
        self._fault_reason = None
        self._servo.set_angle(self._angolo_aperto)
        self._aperto = True
        self._state = self.STATE_OPEN

    # Porta lo sportello nella posizione chiusa (180 gradi) e avvia la verifica fisica Hall se presente
    def chiudi(self):
        self._fault_detected = False
        self._fault_reason = None
        self._servo.set_angle(self._angolo_chiuso)
        self._aperto = False

        if self._hall_sensor is not None:
            self._state = self.STATE_CLOSING
            self._confirm_timer.start()
        else:
            self._confirm_timer.stop()
            self._state = self.STATE_CLOSED

    # Alterna lo stato dello sportello tra aperto e chiuso
    def toggle(self):
        if self._aperto:
            self.chiudi()
        else:
            self.apri()

    # Aggiorna auto-release PWM del servo e verifica fisica HallSensor nel loop principale
    def update(self, update_hall=True):
        self._servo.update()

        if self._hall_sensor is not None:
            if update_hall:
                self._hall_sensor.update()

            if self._state == self.STATE_CLOSING:
                if not self._confirm_timer.is_running():
                    self._confirm_timer.start()

                if self._hall_sensor.is_closed():
                    self._confirm_timer.stop()
                    self._state = self.STATE_CLOSED
                elif self._confirm_timer.is_expired():
                    self._trigger_fault(self.FAULT_CLOSE_TIMEOUT)

            elif self._state == self.STATE_CLOSED:
                if self._hall_sensor.is_open():
                    self._trigger_fault(self.FAULT_UNEXPECTED_OPEN)

        return self._state

    # Restituisce True se lo stato logico comandato dello sportello e aperto
    def is_aperto(self):
        return self._aperto

    # Restituisce True se lo sportello risulta fisicamente chiuso dal sensore Hall (o dallo stato logico)
    def is_physically_closed(self):
        if self._hall_sensor is not None:
            return self._hall_sensor.is_closed()
        return not self._aperto

    # Restituisce True se lo sportello risulta fisicamente aperto
    def is_physically_open(self):
        return not self.is_physically_closed()

    # Restituisce True mentre e in corso l'attesa della conferma fisica di chiusura
    def is_closing(self):
        return self._state == self.STATE_CLOSING

    # Restituisce True se lo sportello e chiuso e fisicamente confermato
    def is_closed_confirmed(self):
        return self._state == self.STATE_CLOSED

    # Restituisce True se e stata rilevata un'anomalia fisica (blocco o apertura imprevista)
    def has_fault(self):
        return self._fault_detected

    # Restituisce la causa dell'ultima anomalia ('close_timeout', 'unexpected_open' o None)
    def get_fault_reason(self):
        return self._fault_reason

    # Azzera il flag di anomalia dopo che l'avviso e stato gestito dal controller
    def clear_fault(self):
        self._fault_detected = False
        self._fault_reason = None
        if self._state == self.STATE_FAULT:
            self._state = self.STATE_OPEN if self._aperto else self.STATE_CLOSED

    # Restituisce lo stato corrente della macchina a stati dello sportello
    def get_state(self):
        return self._state

    # Restituisce l'angolo corrente del servomotore
    def get_angolo(self):
        return self._servo.get_degree()

    # Aggiorna il timeout di conferma fisica della chiusura (in millisecondi)
    def set_confirm_timeout(self, confirm_ms):
        timeout = int(confirm_ms)
        if timeout < 0:
            raise ValueError("confirm_ms must be non-negative.")
        self._confirm_timer.set_interval(timeout)

    # Aggiorna gli angoli di taratura e riallinea subito lo sportello
    def set_angoli(self, angolo_chiuso, angolo_aperto):
        self._validate_angles(angolo_chiuso, angolo_aperto)
        self._angolo_chiuso = angolo_chiuso
        self._angolo_aperto = angolo_aperto

        if self._aperto:
            self.apri()
        else:
            self.chiudi()

    # Rilascia la risorsa PWM del servomotore
    def deinit(self):
        self._confirm_timer.stop()
        self._servo.deinit()
