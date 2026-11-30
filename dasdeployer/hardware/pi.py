# mypy: ignore-errors
"""
`dasdeployer.hardware.pi`
====================================================

Raspberry Pi implementation of the hardware interface: thin wrappers over
gpiozero devices, the HD44780 LCD, the NeoPixel matrix and the Arduino keypad.
"""
from subprocess import check_call
from time import sleep

from gpiozero import PWMLED, ButtonBoard, CPUTemperature, LEDBoard
from gpiozero import Button as GzButton
from serial import Serial

from hardware.base import Button, DasHardware, Keypad, Led
from hardware.base import ButtonBoard as BaseButtonBoard
from hardware.base import LedBoard as BaseLedBoard
from hardware.base import System
from lcd import LCD_HD44780_I2C
from rgb import RGBButton

COLORS = ("red", "yellow", "green", "blue")
ENVS = ("dev", "test", "stage", "prod")
KEYS = ("one", "two")


class PiLed(Led):
    def __init__(self, device):
        self._dev = device

    @property
    def value(self):
        return self._dev.value

    @value.setter
    def value(self, value):
        self._dev.value = value

    @property
    def is_lit(self):
        return self._dev.is_lit

    def on(self):
        self._dev.on()

    def off(self):
        self._dev.off()

    def toggle(self):
        self._dev.toggle()

    def blink(self, on_time=1, off_time=1, fade_in_time=0, fade_out_time=0, n=None, background=True):
        if isinstance(self._dev, PWMLED):
            self._dev.blink(on_time=on_time, off_time=off_time, fade_in_time=fade_in_time,
                            fade_out_time=fade_out_time, n=n, background=background)
        else:
            if fade_in_time or fade_out_time:
                raise ValueError("fades are only supported on PWM LEDs")
            self._dev.blink(on_time=on_time, off_time=off_time, n=n, background=background)

    def pulse(self, fade_in_time=1, fade_out_time=1, n=None, background=True):
        if not isinstance(self._dev, PWMLED):
            raise ValueError("pulse is only supported on PWM LEDs")
        self._dev.pulse(fade_in_time=fade_in_time, fade_out_time=fade_out_time,
                        n=n, background=background)

    def close(self):
        self._dev.close()


class PiLedBoard(BaseLedBoard):
    """Wraps a gpiozero LEDBoard; members are PiLeds or nested PiLedBoards."""

    def __init__(self, board, members):
        self._board = board
        self._members = dict(members)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._members[name]
        except KeyError:
            raise AttributeError(name) from None

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self._members.values())[key]
        return self._members[key]

    def __iter__(self):
        return iter(self._members.values())

    def __len__(self):
        return len(self._members)

    @property
    def value(self):
        return self._board.value

    @value.setter
    def value(self, value):
        self._board.value = value

    def on(self, *names):
        if names:
            for name in names:
                self[name].on()
        else:
            self._board.on()

    def off(self, *names):
        if names:
            for name in names:
                self[name].off()
        else:
            self._board.off()

    def toggle(self, *names):
        if names:
            for name in names:
                self[name].toggle()
        else:
            self._board.toggle()

    def blink(self, on_time=1, off_time=1, fade_in_time=0, fade_out_time=0, n=None, background=True):
        self._board.blink(on_time=on_time, off_time=off_time, fade_in_time=fade_in_time,
                          fade_out_time=fade_out_time, n=n, background=background)

    def pulse(self, fade_in_time=1, fade_out_time=1, n=None, background=True):
        self._board.pulse(fade_in_time=fade_in_time, fade_out_time=fade_out_time,
                          n=n, background=background)

    def close(self):
        self._board.close()


class PiButton(Button):
    def __init__(self, device):
        self._dev = device
        self._when_pressed = None
        self._when_released = None
        self._when_held = None

    @property
    def is_pressed(self):
        return self._dev.is_pressed

    @property
    def value(self):
        return self._dev.value

    @property
    def pull_up(self):
        return self._dev.pull_up

    @property
    def is_held(self):
        return self._dev.is_held

    @property
    def held_time(self):
        return self._dev.held_time

    @property
    def pressed_time(self):
        return self._dev.active_time

    @property
    def hold_time(self):
        return self._dev.hold_time

    @hold_time.setter
    def hold_time(self, value):
        self._dev.hold_time = value

    @property
    def hold_repeat(self):
        return self._dev.hold_repeat

    @hold_repeat.setter
    def hold_repeat(self, value):
        self._dev.hold_repeat = value

    @property
    def when_pressed(self):
        return self._when_pressed

    @when_pressed.setter
    def when_pressed(self, callback):
        self._when_pressed = callback
        self._dev.when_pressed = callback

    @property
    def when_released(self):
        return self._when_released

    @when_released.setter
    def when_released(self, callback):
        self._when_released = callback
        self._dev.when_released = callback

    @property
    def when_held(self):
        return self._when_held

    @when_held.setter
    def when_held(self, callback):
        self._when_held = callback
        self._dev.when_held = callback

    def wait_for_press(self, timeout=None):
        return bool(self._dev.wait_for_press(timeout))

    def wait_for_release(self, timeout=None):
        return bool(self._dev.wait_for_release(timeout))

    def close(self):
        self._dev.close()


class PiButtonBoard(BaseButtonBoard):
    def __init__(self, board, names):
        self._board = board
        self._members = {name: PiButton(getattr(board, name)) for name in names}
        self._when_pressed = None
        self._when_released = None

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._members[name]
        except KeyError:
            raise AttributeError(name) from None

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self._members.values())[key]
        return self._members[key]

    def __iter__(self):
        return iter(self._members.values())

    def __len__(self):
        return len(self._members)

    @property
    def value(self):
        return self._board.value

    @property
    def is_pressed(self):
        return self._board.is_pressed

    @property
    def when_pressed(self):
        return self._when_pressed

    @when_pressed.setter
    def when_pressed(self, callback):
        self._when_pressed = callback
        self._board.when_pressed = callback

    @property
    def when_released(self):
        return self._when_released

    @when_released.setter
    def when_released(self, callback):
        self._when_released = callback
        self._board.when_released = callback

    def wait_for_press(self, timeout=None):
        return bool(self._board.wait_for_press(timeout))

    def wait_for_release(self, timeout=None):
        return bool(self._board.wait_for_release(timeout))

    def close(self):
        self._board.close()


class SerialKeypad(Keypad):
    """Arduino keypad on a serial port: start -> allowed chars -> value line -> end."""

    def __init__(self, port="/dev/ttyACM1", baudrate=9600):
        self._serial = Serial(baudrate=baudrate, timeout=0)
        self._serial.port = port

    def prompt(self, allowed_chars):
        with self._serial as s:
            s.write(b"start")
            print("sent start")
            sleep(1)
            s.write(allowed_chars.encode())
            print("sent alllowed chars")
            response = ""
            while not response:
                result = s.readline()
                if result:
                    response = result.decode().strip()
                    print(response)

            sleep(1)
            s.write(b"end")

        return response


class PiSystem(System):
    @property
    def cpu_temperature(self):
        return CPUTemperature().temperature

    def poweroff(self):
        check_call(['sudo', 'poweroff'])

    def reboot(self):
        check_call(['sudo', 'reboot'])


class PiHardware(DasHardware):
    def __init__(self):
        switch_light = LEDBoard(red=17, yellow=22, green=9, blue=11, pwm=True)
        switch = ButtonBoard(red=18, yellow=23, green=25, blue=8, hold_time=5)
        toggle_light = LEDBoard(dev=0, test=26, stage=6, prod=19)
        toggle = ButtonBoard(dev=1, test=20, stage=12, prod=16, pull_up=False)
        keys = ButtonBoard(one=14, two=15)

        self.switch_lights = PiLedBoard(
            switch_light, {name: PiLed(getattr(switch_light, name)) for name in COLORS})
        self.switches = PiButtonBoard(switch, COLORS)
        self.toggle_lights = PiLedBoard(
            toggle_light, {name: PiLed(getattr(toggle_light, name)) for name in ENVS})
        self.toggles = PiButtonBoard(toggle, ENVS)
        self.keys = PiButtonBoard(keys, KEYS)
        self.leds = PiLedBoard(
            LEDBoard(switch_light, toggle_light),
            {"switch_lights": self.switch_lights, "toggle_lights": self.toggle_lights})
        self.lcd = LCD_HD44780_I2C()
        self.rgb = RGBButton()
        self.big_button = PiButton(GzButton(7))
        self.keypad = SerialKeypad()
        self.system = PiSystem()

    def close(self):
        self.rgb.off()
        for device in (self.leds, self.switches, self.toggles, self.keys, self.big_button):
            device.close()
