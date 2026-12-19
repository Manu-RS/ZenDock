import sys
import time
import types


class VirtualClock:

    def __init__(self):
        self.now_ms = 0

    def reset(self, start_ms=0):
        self.now_ms = int(start_ms)

    def advance(self, delta_ms):
        self.now_ms += int(delta_ms)

    def ticks_ms(self):
        return self.now_ms

    def ticks_diff(self, a, b):
        return a - b


class FakePin:

    IN = 0
    OUT = 1
    PULL_UP = 2
    IRQ_RISING = 1
    IRQ_FALLING = 2

    def __init__(self, pin_id, mode=None, pull=None):
        self.pin_id = pin_id
        self.mode = mode
        self.pull = pull
        self._value = 0

    def value(self, val=None):
        if val is None:
            return self._value
        self._value = 1 if val else 0
        return self._value

    def irq(self, trigger=None, handler=None):
        return None


class FakePWM:

    def __init__(self, pin, freq=None, duty=None):
        self.pin = pin
        self._freq = 0
        self._duty = 0
        self.deinited = False
        self.freq_history = []
        self.duty_history = []
        if freq is not None:
            self.freq(freq)
        if duty is not None:
            self.duty(duty)

    def freq(self, value=None):
        if value is None:
            return self._freq
        if value <= 0:
            raise ValueError("PWM frequency must be strictly positive on ESP32.")
        self._freq = int(value)
        self.freq_history.append(self._freq)
        return self._freq

    def duty(self, value=None):
        if value is None:
            return self._duty
        self._duty = int(value)
        self.duty_history.append(self._duty)
        return self._duty

    def deinit(self):
        self.deinited = True


class FakeI2C:

    def __init__(self, bus_id=0, scl=None, sda=None, freq=400000):
        self.bus_id = bus_id
        self.scl = scl
        self.sda = sda
        self.freq = freq
        self.memory = {}

    def writeto(self, addr, buf):
        pass

    def writevto(self, addr, bufs):
        pass

    def writeto_mem(self, addr, reg, data):
        self.memory[(addr, reg)] = bytes(data)

    def readfrom_mem(self, addr, reg, nbytes):
        data = self.memory.get((addr, reg))
        if data is not None and len(data) >= nbytes:
            return data[:nbytes]
        return bytes(nbytes)


class FakeDHT22:

    def __init__(self, pin):
        self.pin = pin
        self._temp = 21.5
        self._hum = 48.0

    def measure(self):
        pass

    def temperature(self):
        return self._temp

    def humidity(self):
        return self._hum


class FakeOLED:

    def __init__(self, width=128, height=64):
        self.width = width
        self.height = height
        self.powered = True
        self.inverted = False
        self.show_count = 0
        self.texts = []
        self.last_frame_texts = []

    def fill(self, color):
        self.texts = []

    def text(self, string, x, y, color=1):
        self.texts.append((string, x, y, color))

    def hline(self, x, y, w, color=1):
        pass

    def rect(self, x, y, w, h, color=1):
        pass

    def fill_rect(self, x, y, w, h, color=1):
        pass

    def show(self):
        self.show_count += 1
        self.last_frame_texts = list(self.texts)

    def poweroff(self):
        self.powered = False

    def poweron(self):
        self.powered = True

    def invert(self, inv):
        self.inverted = bool(inv)


class FakeFrameBuffer:

    def __init__(self, buf, width, height, fmt):
        self._buf = buf
        self._width = width
        self._height = height

    def fill(self, color):
        pass

    def text(self, s, x, y, c=1):
        pass

    def hline(self, x, y, w, c=1):
        pass

    def rect(self, x, y, w, h, c=1):
        pass

    def fill_rect(self, x, y, w, h, c=1):
        pass


CLOCK = VirtualClock()


def install_micropython_shims():
    time.ticks_ms = CLOCK.ticks_ms
    time.ticks_diff = CLOCK.ticks_diff
    time.sleep_us = lambda us: None

    if "machine" not in sys.modules:
        machine_mod = types.ModuleType("machine")
        machine_mod.Pin = FakePin
        machine_mod.PWM = FakePWM
        machine_mod.I2C = FakeI2C
        machine_mod.SoftI2C = FakeI2C
        machine_mod.time_pulse_us = lambda pin, level, timeout: -1
        machine_mod.reset = lambda: None
        sys.modules["machine"] = machine_mod
    else:
        machine_mod = sys.modules["machine"]
        if not hasattr(machine_mod, "I2C"):
            machine_mod.I2C = FakeI2C
        if not hasattr(machine_mod, "SoftI2C"):
            machine_mod.SoftI2C = FakeI2C
        if not hasattr(machine_mod, "reset"):
            machine_mod.reset = lambda: None

    if "dht" not in sys.modules:
        dht_mod = types.ModuleType("dht")
        dht_mod.DHT22 = FakeDHT22
        sys.modules["dht"] = dht_mod
    else:
        sys.modules["dht"].DHT22 = FakeDHT22

    if "micropython" not in sys.modules:
        mp_mod = types.ModuleType("micropython")
        mp_mod.const = lambda x: x
        sys.modules["micropython"] = mp_mod

    if "framebuf" not in sys.modules:
        fb_mod = types.ModuleType("framebuf")
        fb_mod.FrameBuffer = FakeFrameBuffer
        fb_mod.MONO_VLSB = 0
        sys.modules["framebuf"] = fb_mod
