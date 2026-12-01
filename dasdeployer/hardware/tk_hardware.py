# mypy: ignore-errors
"""
`dasdeployer.hardware.tk_hardware`
====================================================

Desktop simulator implementation of the hardware interface, rendered by
``hardware.tk_gui``. Pure Python: no gpiozero or Pi libraries needed.

Only the behaviour Das Deployer currently uses is implemented; everything else
raises NotImplementedError. The NeoPixel animations are the real rgb.RGBButton
code driving an in-memory pixel buffer.
"""
import os
import queue
import subprocess
import sys
import threading
import time
import traceback

from envs import ENV_ATTRS
from rgb import RGBButton

from hardware.base import (
    Button,
    ButtonBoard,
    DasHardware,
    Keypad,
    Lcd,
    Led,
    LedBoard,
    System,
)

COLORS = ("red", "yellow", "green", "blue")
NUM_PIXELS = 72

# Exit code a simulator child process uses to ask the supervisor for a restart
REBOOT_EXIT_CODE = 75
_CHILD_ENV = "DASDEPLOYER_SIM_CHILD"

_NOT_NEEDED = "not needed by the tk mock; implement it in hardware/tk_hardware.py if you start using it"


def _not_needed(*args, **kwargs):
    raise NotImplementedError(_NOT_NEEDED)


def _run_callback(callback):
    if callback is None:
        return
    try:
        callback()
    except Exception:
        traceback.print_exc()


# ---------------------------------------------------------------- LEDs

class TkLed(Led):
    _FRAME = 1 / 30

    def __init__(self, pwm=False):
        self._pwm = pwm
        self._value = 0.0
        self._blink_thread = None
        self._blink_stop = threading.Event()

    def _set(self, value):
        value = float(value)
        if not self._pwm:
            value = 1.0 if value else 0.0
        self._value = max(0.0, min(1.0, value))

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        self._stop_blink()
        self._set(value)

    @property
    def is_lit(self):
        return self._value > 0

    def on(self):
        self.value = 1

    def off(self):
        self.value = 0

    def blink(self, on_time=1, off_time=1, fade_in_time=0, fade_out_time=0, n=None, background=True):
        self._stop_blink()
        stop = threading.Event()
        self._blink_stop = stop
        thread = threading.Thread(
            target=self._blink_loop,
            args=(stop, on_time, off_time, fade_in_time, fade_out_time, n),
            daemon=True, name="tk-led-blink")
        self._blink_thread = thread
        thread.start()
        if not background:
            thread.join()

    def _stop_blink(self):
        self._blink_stop.set()
        thread = self._blink_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()
        self._blink_thread = None

    def _blink_loop(self, stop, on_time, off_time, fade_in, fade_out, n):
        if not self._pwm:
            fade_in = fade_out = 0
        count = 0
        while n is None or count < n:
            # Same sequence as gpiozero: fade in, on, fade out, off
            for duration, start, end in ((fade_in, 0, 1), (on_time, 1, 1),
                                         (fade_out, 1, 0), (off_time, 0, 0)):
                if duration <= 0:
                    continue
                if start == end:
                    self._set(start)
                    if stop.wait(duration):
                        return
                else:
                    steps = max(1, int(duration / self._FRAME))
                    for i in range(1, steps + 1):
                        self._set(start + (end - start) * i / steps)
                        if stop.wait(duration / steps):
                            return
            count += 1
        self._set(0)

    toggle = _not_needed
    pulse = _not_needed
    close = _not_needed


class TkLedBoard(LedBoard):
    def __init__(self, members):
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

    def _select(self, names):
        return [self[name] for name in names] if names else list(self._members.values())

    @property
    def value(self):
        return tuple(member.value for member in self._members.values())

    @value.setter
    def value(self, value):
        _not_needed()

    def on(self, *names):
        for member in self._select(names):
            member.on()

    def off(self, *names):
        for member in self._select(names):
            member.off()

    def blink(self, on_time=1, off_time=1, fade_in_time=0, fade_out_time=0, n=None, background=True):
        kwargs = dict(on_time=on_time, off_time=off_time, fade_in_time=fade_in_time,
                      fade_out_time=fade_out_time, n=n, background=False)
        threads = [threading.Thread(target=member.blink, kwargs=kwargs, daemon=True)
                   for member in self._members.values()]
        for thread in threads:
            thread.start()
        if not background:
            for thread in threads:
                thread.join()

    toggle = _not_needed
    pulse = _not_needed
    close = _not_needed


# ---------------------------------------------------------------- Buttons

class TkButton(Button):
    """
    The GUI's input worker calls _press() / _release(). Callbacks run in that
    thread, as gpiozero runs them in the pin's thread; when_held runs in a timer
    thread, like gpiozero's HoldThread.
    """

    def __init__(self, hold_time=1.0, pull_up=True):
        self._lock = threading.Lock()
        self._pressed = False
        self._pressed_event = threading.Event()
        self._released_event = threading.Event()
        self._released_event.set()
        self._press_started = None
        self._hold_started = None
        self._hold_timer = None
        self._generation = 0
        self._hold_time = hold_time
        self._pull_up = pull_up
        self._when_pressed = None
        self._when_released = None
        self._when_held = None

    # Driven by the GUI
    def _press(self):
        with self._lock:
            if self._pressed:
                return
            self._pressed = True
            self._press_started = time.time()
            self._released_event.clear()
            self._pressed_event.set()
            self._generation += 1
            timer = threading.Timer(self._hold_time, self._fire_held, args=(self._generation,))
            timer.daemon = True
            self._hold_timer = timer
        timer.start()
        _run_callback(self._when_pressed)

    def _release(self):
        with self._lock:
            if not self._pressed:
                return
            self._pressed = False
            self._press_started = None
            self._hold_started = None
            self._pressed_event.clear()
            self._released_event.set()
            timer, self._hold_timer = self._hold_timer, None
        if timer is not None:
            timer.cancel()
        _run_callback(self._when_released)

    def _fire_held(self, generation):
        with self._lock:
            if not self._pressed or generation != self._generation:
                return
            self._hold_started = time.time()
        _run_callback(self._when_held)

    @property
    def is_pressed(self):
        return self._pressed

    @property
    def value(self):
        return 1 if self._pressed else 0

    @property
    def pull_up(self):
        return self._pull_up

    @property
    def is_held(self):
        return self._hold_started is not None

    @property
    def held_time(self):
        started = self._hold_started
        return None if started is None else time.time() - started

    @property
    def pressed_time(self):
        started = self._press_started
        return None if started is None else time.time() - started

    @property
    def hold_time(self):
        return self._hold_time

    @hold_time.setter
    def hold_time(self, value):
        self._hold_time = value

    @property
    def hold_repeat(self):
        return False

    @hold_repeat.setter
    def hold_repeat(self, value):
        _not_needed()

    @property
    def when_pressed(self):
        return self._when_pressed

    @when_pressed.setter
    def when_pressed(self, callback):
        self._when_pressed = callback

    @property
    def when_released(self):
        return self._when_released

    @when_released.setter
    def when_released(self, callback):
        self._when_released = callback

    @property
    def when_held(self):
        return self._when_held

    @when_held.setter
    def when_held(self, callback):
        self._when_held = callback

    def wait_for_press(self, timeout=None):
        return self._pressed_event.wait(timeout)

    def wait_for_release(self, timeout=None):
        return self._released_event.wait(timeout)

    close = _not_needed


class TkButtonBoard(ButtonBoard):
    def __init__(self, members):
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
        return tuple(member.value for member in self._members.values())

    @property
    def is_pressed(self):
        return any(member.is_pressed for member in self._members.values())

    @property
    def when_pressed(self):
        _not_needed()

    @when_pressed.setter
    def when_pressed(self, callback):
        _not_needed()

    @property
    def when_released(self):
        _not_needed()

    @when_released.setter
    def when_released(self, callback):
        _not_needed()

    wait_for_press = _not_needed
    wait_for_release = _not_needed
    close = _not_needed


# ---------------------------------------------------------------- LCD

_LCD_CHARS = {chr(0xDF): "°"}


class TkLcd(Lcd):
    def __init__(self, cols=20, rows=4):
        self.cols = cols
        self.rows = rows
        self.backlight = True
        self._lock = threading.RLock()
        self._rows = [" " * cols] * rows
        self._message = ""

    @property
    def message(self):
        return self._message

    @message.setter
    def message(self, message):
        # Same wrapping as lcd.LCD_HD44780_I2C, so the screen matches the Pi
        with self._lock:
            self._message = message
            row = 0
            col = 0
            line = ""
            for character in message:
                if (character == '\n') or (col >= self.cols):
                    self.printLine(line, row)
                    row += 1
                    col = 0
                    if character == '\n':
                        character = ''
                    line = character
                else:
                    line += character
                    col += 1
            self.printLine(line, row)
            for i in range(row + 1, self.rows + 1):
                self.printLine("", i)

    def printLine(self, message, row):
        if 0 <= row < self.rows:
            with self._lock:
                self._rows[row] = message.ljust(self.cols, " ")[:self.cols]

    def clear(self, backlight=True):
        with self._lock:
            self._rows = [" " * self.cols] * self.rows
            self.backlight = backlight

    def get_rows(self):
        """For the GUI: the display contents as rows of printable text."""
        with self._lock:
            rows = list(self._rows)
        return ["".join(_LCD_CHARS.get(c, c) for c in row) for row in rows]

    resetMessage = _not_needed


# ---------------------------------------------------------------- NeoPixels

def _to_tuple(value):
    if isinstance(value, int):
        return ((value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF)
    return tuple(int(c) for c in value[:3])


class MemoryPixelStrip:
    """In-memory stand-in for neopixel.NeoPixel; show() publishes a snapshot for the GUI."""

    def __init__(self, n, brightness=1.0):
        self.n = n
        self.brightness = brightness
        self._lock = threading.Lock()
        self._buf = [(0, 0, 0)] * n
        self._shown = [(0, 0, 0)] * n

    def __len__(self):
        return self.n

    def __getitem__(self, index):
        with self._lock:
            if isinstance(index, slice):
                return list(self._buf[index])
            return self._buf[index]

    def __setitem__(self, index, value):
        with self._lock:
            if isinstance(index, slice):
                positions = range(*index.indices(self.n))
                values = [_to_tuple(v) for v in value]
                if len(values) != len(positions):
                    raise ValueError("Slice and input sequence size do not match.")
                for pos, v in zip(positions, values):
                    self._buf[pos] = v
            else:
                self._buf[index] = _to_tuple(value)

    def fill(self, color):
        with self._lock:
            self._buf = [_to_tuple(color)] * self.n

    def show(self):
        with self._lock:
            b = self.brightness
            self._shown = [tuple(int(c * b) for c in p) for p in self._buf]

    def snapshot(self):
        with self._lock:
            return list(self._shown)


# ---------------------------------------------------------------- Keypad / system

class PromptRequest:
    def __init__(self, allowed_chars):
        self.allowed_chars = allowed_chars
        self.value = None
        self._done = threading.Event()

    def submit(self, value):
        self.value = value
        self._done.set()

    def wait(self):
        self._done.wait()
        return self.value


class TkKeypad(Keypad):
    def __init__(self):
        self.requests = queue.Queue()  # read by the GUI

    def prompt(self, allowed_chars):
        print(f"[sim keypad] waiting for a value (allowed: {allowed_chars})")
        request = PromptRequest(allowed_chars)
        self.requests.put(request)
        value = request.wait()
        print(f"[sim keypad] entered {value!r}")
        return value


class TkSystem(System):
    """
    poweroff() closes the simulator. reboot() closes it and starts a fresh one
    with the same arguments (see TkHardware.run). Like the real commands,
    neither returns: the calling thread waits until the process ends.
    """

    def __init__(self):
        self.notices = queue.Queue()        # read by the GUI: banner messages
        self.exit_requests = queue.Queue()  # read by the GUI: process exit code

    @property
    def cpu_temperature(self):
        return 45.0

    def _halt(self, command, exit_code):
        print(f"[sim] {command}: closing the simulator")
        self.notices.put(f"{command}...")
        self.exit_requests.put(exit_code)
        threading.Event().wait()

    def poweroff(self):
        self._halt("poweroff", 0)

    def reboot(self):
        self._halt("reboot", REBOOT_EXIT_CODE)


# ---------------------------------------------------------------- Hardware

class TkHardware(DasHardware):
    def __init__(self, mock_pipelines=False):
        self.mock_pipelines = mock_pipelines
        self.switch_lights = TkLedBoard({name: TkLed(pwm=True) for name in COLORS})
        self.switches = TkButtonBoard({name: TkButton(hold_time=5) for name in COLORS})
        self.toggle_lights = TkLedBoard({name: TkLed() for name in ENV_ATTRS})
        self.toggles = TkButtonBoard({name: TkButton(pull_up=False) for name in ENV_ATTRS})
        self.keys = TkButtonBoard({"one": TkButton(), "two": TkButton()})
        self.leds = TkLedBoard({"switch_lights": self.switch_lights,
                                "toggle_lights": self.toggle_lights})
        self.big_button = TkButton()
        self.lcd = TkLcd()
        self.pixels = MemoryPixelStrip(NUM_PIXELS)
        self.rgb = RGBButton(pixels=self.pixels)
        self.keypad = TkKeypad()
        self.system = TkSystem()

    def run(self, main):
        # The first process only supervises: it runs the simulator in a child
        # process and starts a new child whenever one exits via reboot().
        if os.environ.get(_CHILD_ENV) != "1":
            sys.exit(self._supervise())

        from hardware.tk_gui import LogTee, SimulatorGUI

        sys.stdout = LogTee(sys.stdout)
        sys.stderr = LogTee(sys.stderr)
        gui = SimulatorGUI(self, show_backend_controls=self.mock_pipelines)

        def run_app():
            try:
                main()
            except Exception:
                traceback.print_exc()
                print("[sim] Das Deployer main loop exited with an error")

        threading.Thread(target=run_app, daemon=True, name="dasdeployer-main").start()
        exit_code = gui.run()
        # Window closed (by the user, poweroff or reboot): don't wait on the
        # app's background threads
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(exit_code)

    @staticmethod
    def _supervise():
        env = dict(os.environ, **{_CHILD_ENV: "1"})
        command = [sys.executable] + sys.argv
        while True:
            try:
                result = subprocess.run(command, env=env)
            except KeyboardInterrupt:
                return 130
            if result.returncode != REBOOT_EXIT_CODE:
                return result.returncode
            print("[sim] rebooting: starting a fresh simulator")

    def close(self):
        pass
