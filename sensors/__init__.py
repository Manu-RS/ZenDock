_EXPORTS = {
    "Buzzer": "sensors.buzzer",
    "Dht22Sensor": "sensors.dht22",
    "Gy2561": "sensors.gy2561",
    "HallSensor": "sensors.hall_sensor",
    "IrDock": "sensors.ir_dock",
    "Led": "sensors.led",
    "Mpu6050": "sensors.mpu6050",
    "PirSensor": "sensors.pir_sensor",
    "RotaryEncoder": "sensors.rotary_encoder",
    "Servo": "sensors.servo",
    "StepMotor": "sensors.step_motor",
    "Ultrasonic": "sensors.ultrasonic",
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name):
    mod_path = _EXPORTS.get(name)
    if mod_path is None:
        raise AttributeError(name)
    mod = __import__(mod_path, None, None, (name,))
    val = getattr(mod, name)
    globals()[name] = val
    return val
