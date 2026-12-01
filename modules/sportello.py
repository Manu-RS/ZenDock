from sensors import Servo


class Sportello:

    DEFAULT_ANGOLO_CHIUSO = 150
    DEFAULT_ANGOLO_APERTO = 10

    # Inizializza lo sportello sul pin del servo e lo posiziona chiuso (o aperto)
    def __init__(
        self,
        pin,
        angolo_chiuso=DEFAULT_ANGOLO_CHIUSO,
        angolo_aperto=DEFAULT_ANGOLO_APERTO,
        inizia_aperto=False,
    ):
        self._angolo_chiuso = angolo_chiuso
        self._angolo_aperto = angolo_aperto
        self._aperto = bool(inizia_aperto)

        angolo_iniziale = self._angolo_aperto if self._aperto else self._angolo_chiuso
        self._servo = Servo(pin, initial_degree=angolo_iniziale)

    # Porta lo sportello nella posizione aperta
    def apri(self):
        self._servo.set_angle(self._angolo_aperto)
        self._aperto = True

    # Porta lo sportello nella posizione chiusa (blocco smartphone)
    def chiudi(self):
        self._servo.set_angle(self._angolo_chiuso)
        self._aperto = False

    # Alterna lo stato dello sportello tra aperto e chiuso
    def toggle(self):
        if self._aperto:
            self.chiudi()
        else:
            self.apri()

    # Restituisce True se lo sportello è attualmente aperto
    def is_aperto(self):
        return self._aperto

    # Restituisce l'angolo corrente del servomotore
    def get_angolo(self):
        return self._servo.get_degree()

    # Aggiorna gli angoli di taratura e riallinea subito lo sportello
    def set_angoli(self, angolo_chiuso, angolo_aperto):
        if not (Servo.MIN_DEGREE <= angolo_chiuso <= Servo.MAX_DEGREE):
            raise ValueError("angolo_chiuso deve essere tra 0 e 180.")
        if not (Servo.MIN_DEGREE <= angolo_aperto <= Servo.MAX_DEGREE):
            raise ValueError("angolo_aperto deve essere tra 0 e 180.")

        self._angolo_chiuso = angolo_chiuso
        self._angolo_aperto = angolo_aperto

        if self._aperto:
            self.apri()
        else:
            self.chiudi()

    # Rilascia la risorsa PWM del servomotore
    def deinit(self):
        self._servo.deinit()