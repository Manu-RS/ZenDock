from machine import Pin
from tools.non_blocking_timer import NonBlockingTimer


class StepMotor:

    CW = 1
    CCW = -1

    FULL_STEPS_PER_REV = 2048
    HALF_STEPS_PER_REV = 4096

    FULL_STEP_SEQUENCE = (
        (1, 0, 0, 1),
        (1, 1, 0, 0),
        (0, 1, 1, 0),
        (0, 0, 1, 1),
    )

    HALF_STEP_SEQUENCE = (
        (1, 0, 0, 0),
        (1, 0, 0, 1),
        (0, 0, 0, 1),
        (0, 0, 1, 1),
        (0, 0, 1, 0),
        (0, 1, 1, 0),
        (0, 1, 0, 0),
        (1, 1, 0, 0),
    )

    # Inizializza il motore passo-passo (es. 28BYJ-48) in modalita 100% non bloccante
    def __init__(self, pins, delay=0.005, half_step=False):
        if len(pins) != 4:
            raise ValueError("StepMotor requires exactly 4 control pins.")

        self._pins = [
            p if isinstance(p, Pin) else Pin(p, Pin.OUT) for p in pins
        ]
        self._step_index = 0
        self._remaining_steps = 0
        self._position_steps = 0
        self._auto_off = True
        self._holding_last_step = False

        if half_step:
            self._sequence = self.HALF_STEP_SEQUENCE
            self._steps_per_rev = self.HALF_STEPS_PER_REV
        else:
            self._sequence = self.FULL_STEP_SEQUENCE
            self._steps_per_rev = self.FULL_STEPS_PER_REV

        self._seq_len = len(self._sequence)
        self._delay = 0.005
        self._delay_ms = 5
        self._step_timer = NonBlockingTimer(self._delay_ms, periodic=False)
        self.set_speed(delay)
        self.turn_off()

    # Esegue fisicamente un singolo passo nella direzione indicata aggiornando la posizione
    def _execute_single_step(self, direction):
        self._step_index = (self._step_index + direction) % self._seq_len
        pattern = self._sequence[self._step_index]
        for pin_idx in range(4):
            self._pins[pin_idx].value(pattern[pin_idx])
        self._position_steps += direction
        self._remaining_steps -= direction

    # Accoda un numero di passi non bloccanti nella direzione indicata (CW=1, CCW=-1)
    def step(self, steps, direction=CW, auto_off=True, replace=False):
        if direction not in (self.CW, self.CCW):
            raise ValueError("Direction must be StepMotor.CW (1) or StepMotor.CCW (-1).")

        count = abs(int(steps))
        self._auto_off = bool(auto_off)

        if replace:
            self._remaining_steps = 0
            self._holding_last_step = False
            self._step_timer.stop()

        if count == 0:
            if self._remaining_steps == 0 and not self._holding_last_step and self._auto_off:
                self.turn_off()
            return

        self._remaining_steps += count * direction
        if self._remaining_steps == 0:
            if not self._holding_last_step and self._auto_off:
                self.turn_off()
        else:
            self._holding_last_step = False

    # Accoda la rotazione del motore di un angolo specifico in gradi (non bloccante)
    def rotate_degrees(self, degrees, direction=CW, auto_off=True, replace=False):
        steps = int((abs(degrees) / 360.0) * self._steps_per_rev)
        self.step(steps, direction=direction, auto_off=auto_off, replace=replace)

    # Accoda la rotazione del motore di un numero specificato di giri completi (non bloccante)
    def rotate_revolutions(self, revolutions, direction=CW, auto_off=True, replace=False):
        steps = int(abs(revolutions) * self._steps_per_rev)
        self.step(steps, direction=direction, auto_off=auto_off, replace=replace)

    # Avanza al massimo di un passo per intervallo nel loop principale senza bloccare
    def update(self):
        if self._remaining_steps != 0:
            if not self._step_timer.is_running() or self._step_timer.is_expired():
                direction = self.CW if self._remaining_steps > 0 else self.CCW
                self._execute_single_step(direction)
                self._step_timer.set_interval(self._delay_ms)
                self._step_timer.start()
                if self._remaining_steps == 0:
                    self._holding_last_step = True
                return True
            return False

        if self._holding_last_step:
            if self._step_timer.is_expired():
                self._holding_last_step = False
                if self._auto_off:
                    self.turn_off()
                return True
            return False

        return False

    # Restituisce True se ci sono passi residui o l'ultimo passo e in fase di assestamento
    def is_moving(self):
        return (self._remaining_steps != 0) or self._holding_last_step

    # Restituisce il numero assoluto di passi ancora da eseguire
    def remaining_steps(self):
        return abs(self._remaining_steps)

    # Restituisce il numero firmato di passi residui (>0 CW, <0 CCW)
    def get_signed_remaining_steps(self):
        return self._remaining_steps

    # Restituisce il contatore cumulativo firmato dei passi fisicamente eseguiti
    def get_position_steps(self):
        return self._position_steps

    # Interrompe immediatamente qualsiasi movimento accodato
    def stop(self, turn_off=True):
        self._remaining_steps = 0
        self._holding_last_step = False
        self._step_timer.stop()
        if turn_off:
            self.turn_off()

    # Imposta il ritardo tra un passo e il successivo in secondi
    def set_speed(self, delay):
        val = float(delay)
        if val <= 0:
            raise ValueError("Delay must be strictly positive.")
        self._delay = val
        self._delay_ms = max(1, int(round(val * 1000.0)))
        self._step_timer.set_interval(self._delay_ms)

    # Restituisce il ritardo configurato tra un passo e il successivo in secondi
    def get_speed(self):
        return self._delay

    # Restituisce il numero di passi per giro completo nella modalita corrente
    def get_steps_per_rev(self):
        return self._steps_per_rev

    # Toglie alimentazione a tutte le bobine per evitare surriscaldamento
    def turn_off(self):
        for pin in self._pins:
            pin.value(0)

    # Arresta il motore e disalimenta le bobine
    def deinit(self):
        self.stop(turn_off=True)
