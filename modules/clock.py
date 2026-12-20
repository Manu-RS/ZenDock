from sensors.step_motor import StepMotor
from tools.non_blocking_timer import NonBlockingTimer


class Clock:

    GEAR_RATIO = 3.75
    MINUTES_PER_CYCLE = 720
    MIN_TEST_DELAY = 0.002
    TEST_BATCH_STEPS = 64

    # Inizializza l'orologio analogico motorizzato non bloccante con rapporto di riduzione meccanico
    def __init__(self, pins, delay=0.05, half_step=False, invert_direction=True):
        if isinstance(pins, StepMotor):
            self._motor = pins
            self._delay = self._motor.get_speed()
            self._half_step = self._motor.get_steps_per_rev() == StepMotor.HALF_STEPS_PER_REV
        else:
            self._delay = float(delay)
            self._half_step = bool(half_step)
            self._motor = StepMotor(pins, delay=self._delay, half_step=self._half_step)

        self._dir_sign = -1 if invert_direction else 1
        self._steps_per_minute = (self._motor.get_steps_per_rev() * self.GEAR_RATIO) / 60.0

        # Stato interno: posizione fisica reale e target in minuti (0 - 719, formato 12 ore)
        self._current_minutes = 0.0
        self._target_minutes = 0.0
        # Accumulatore per non perdere frazioni di passo nei piccoli avanzamenti
        self._step_remainder = 0.0
        self._last_motor_pos = self._motor.get_position_steps()

        # Stato della modalita test non bloccante
        self._test_phase = None
        self._test_timer = NonBlockingTimer(0, periodic=False)
        self._test_original_delay = self._delay
        self._test_start_pos = 0

    # Sincronizza la posizione meccanica stimata con i passi fisicamente eseguiti dallo stepper
    def _sync_position_from_motor(self):
        now_pos = self._motor.get_position_steps()
        delta_steps = (now_pos - self._last_motor_pos) * self._dir_sign
        if delta_steps != 0:
            self._last_motor_pos = now_pos
            if self._test_phase is None:
                self._current_minutes = (
                    self._current_minutes + (delta_steps / self._steps_per_minute)
                ) % self.MINUTES_PER_CYCLE

    # Interrompe la modalita test se attiva ripristinando la velocita originale
    def _cancel_test_mode(self):
        if self._test_phase is not None:
            self._test_phase = None
            self._test_timer.stop()
            self._motor.stop(turn_off=True)
            self._motor.set_speed(self._test_original_delay)
            self._delay = self._test_original_delay
            self._last_motor_pos = self._motor.get_position_steps()

    # Imposta l'orario attuale senza muovere le lancette (calibrazione punto zero / recovery)
    def set_time(self, hours, minutes, step_remainder=0.0):
        if not (0 <= minutes < 60):
            raise ValueError("Minutes must be in range [0; 59].")

        self._cancel_test_mode()
        self._motor.stop(turn_off=True)
        self._last_motor_pos = self._motor.get_position_steps()
        self._current_minutes = float((hours % 12) * 60 + minutes)
        self._target_minutes = self._current_minutes
        self._step_remainder = float(step_remainder)

    # Ripristina lo stato meccanico salvato in flash (minuti 0..719 e resto passi)
    def set_mechanical_state(self, total_minutes, step_remainder=0.0):
        self._cancel_test_mode()
        self._motor.stop(turn_off=True)
        self._last_motor_pos = self._motor.get_position_steps()
        self._current_minutes = float(total_minutes) % self.MINUTES_PER_CYCLE
        self._target_minutes = self._current_minutes
        self._step_remainder = float(step_remainder)

    # Restituisce lo stato meccanico corrente (minuti_12h, step_remainder) per persistenza flash
    def get_mechanical_state(self):
        self._sync_position_from_motor()
        total_min = int(round(self._current_minutes)) % self.MINUTES_PER_CYCLE
        return (total_min, self._step_remainder)

    # Restituisce l'orario corrente delle lancette come tupla (ore_12h, minuti)
    def get_time(self):
        self._sync_position_from_motor()
        total_min = int(round(self._current_minutes)) % self.MINUTES_PER_CYCLE
        hours = total_min // 60
        minutes = total_min % 60
        return (12 if hours == 0 else hours, minutes)

    # Restituisce la posizione meccanica attuale in minuti (0.0 .. <720.0)
    def get_total_minutes(self):
        self._sync_position_from_motor()
        return self._current_minutes

    # Restituisce il resto frazionario accumulato dei passi
    def get_step_remainder(self):
        return self._step_remainder

    # Restituisce l'orario corrente formattato come stringa 'HH:MM'
    def get_formatted_time(self):
        hours, minutes = self.get_time()
        return f"{hours:02d}:{minutes:02d}"

    # Schedula lo spostamento non bloccante delle lancette di una quantita relativa
    def move_by(self, hours=0, minutes=0, seconds=0):
        self._cancel_test_mode()
        self._sync_position_from_motor()

        total_minutes = (hours * 60) + minutes + (seconds / 60.0)
        exact_steps = (total_minutes * self._steps_per_minute) + self._step_remainder

        steps_to_move = int(exact_steps)
        self._step_remainder = exact_steps - steps_to_move
        self._target_minutes = (self._target_minutes + total_minutes) % self.MINUTES_PER_CYCLE

        if steps_to_move != 0:
            direction = StepMotor.CW if (steps_to_move * self._dir_sign) > 0 else StepMotor.CCW
            self._motor.step(abs(steps_to_move), direction=direction, auto_off=True)

    # Fa avanzare l'orologio di un singolo minuto (non bloccante)
    def tick_minute(self):
        self.move_by(minutes=1)

    # Sposta l'orologio all'orario indicato scegliendo il percorso piu breve su 12 ore (non bloccante)
    def smart_move_to(self, target_hours, target_minutes):
        if not (0 <= target_minutes < 60):
            raise ValueError("Target minutes must be in range [0; 59].")

        self._cancel_test_mode()
        self._sync_position_from_motor()
        self._motor.stop(turn_off=False)
        self._target_minutes = self._current_minutes

        target_total_minutes = float((target_hours % 12) * 60 + target_minutes)
        diff = target_total_minutes - self._current_minutes

        # Normalizza la differenza tra -360 e +360 minuti per il percorso piu breve
        if diff > 360.0:
            diff -= self.MINUTES_PER_CYCLE
        elif diff < -360.0:
            diff += self.MINUTES_PER_CYCLE

        self.move_by(minutes=diff)

    # Imposta la velocita di movimento delle lancette (ritardo tra passi in secondi)
    def set_speed(self, delay):
        self._motor.set_speed(delay)
        self._delay = self._motor.get_speed()

    # Avvia il test non bloccante a massima velocita per X secondi con ritorno alla posizione iniziale
    def test_mode(self, duration_sec):
        duration_ms = int(round(float(duration_sec) * 1000.0))
        if duration_ms <= 0:
            raise ValueError("duration_sec must be strictly positive.")

        self._cancel_test_mode()
        self._sync_position_from_motor()
        self._motor.stop(turn_off=False)

        self._test_original_delay = self._delay
        self._test_start_pos = self._motor.get_position_steps()
        self._motor.set_speed(self.MIN_TEST_DELAY)
        self._delay = self._motor.get_speed()

        self._test_timer.set_interval(duration_ms)
        self._test_timer.start()
        self._test_phase = "forward"
        fwd_dir = StepMotor.CW if self._dir_sign > 0 else StepMotor.CCW
        self._motor.step(self.TEST_BATCH_STEPS, direction=fwd_dir, auto_off=False, replace=True)

    # Restituisce True se le lancette o la modalita test sono attualmente in movimento
    def is_moving(self):
        return self._motor.is_moving() or (self._test_phase is not None)

    # Arresta immediatamente il movimento preservando la posizione meccanica realmente raggiunta
    def stop(self):
        self._cancel_test_mode()
        self._sync_position_from_motor()
        self._motor.stop(turn_off=True)
        self._target_minutes = self._current_minutes

    # Aggiorna il motore passo-passo e la posizione meccanica nel loop principale (100% non bloccante)
    def update(self):
        if self._test_phase == "forward":
            fwd_dir = StepMotor.CW if self._dir_sign > 0 else StepMotor.CCW
            rev_dir = StepMotor.CCW if self._dir_sign > 0 else StepMotor.CW
            if self._test_timer.is_expired():
                self._motor.stop(turn_off=False)
                steps_taken = (self._motor.get_position_steps() - self._test_start_pos) * self._dir_sign
                if steps_taken > 0:
                    self._test_phase = "rewind"
                    self._motor.step(steps_taken, direction=rev_dir, auto_off=True, replace=True)
                else:
                    self._cancel_test_mode()
                return self.is_moving()

            self._motor.update()
            if self._motor.remaining_steps() < (self.TEST_BATCH_STEPS // 2):
                self._motor.step(self.TEST_BATCH_STEPS, direction=fwd_dir, auto_off=False)
            return True

        if self._test_phase == "rewind":
            self._motor.update()
            if not self._motor.is_moving():
                self._test_phase = None
                self._motor.set_speed(self._test_original_delay)
                self._delay = self._test_original_delay
                self._last_motor_pos = self._motor.get_position_steps()
                return False
            return True

        self._motor.update()
        self._sync_position_from_motor()
        return self._motor.is_moving()

    # Arresta il motore e disalimenta le bobine
    def deinit(self):
        self.stop()
        self._motor.deinit()
