"""
`dasdeployer.hardware.base`
====================================================

Abstract interface to the Das Deployer front panel. dasdeployer.py talks only
to these classes; ``hardware.pi`` implements them on the Raspberry Pi and
``hardware.tk_hardware`` implements them as a tkinter desktop simulator.

The interface mirrors everything the real devices expose (gpiozero LEDs and
buttons, the HD44780 LCD, the NeoPixel matrix, the Arduino keypad), whether or
not Das Deployer currently uses it.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Iterator, Optional, Tuple, Union, Generic, TypeVar

Callback = Optional[Callable[[], None]]
RGB = Tuple[int, int, int]
M = TypeVar("M", bound="Led | LedBoard")

class Led(ABC):
    """A single (optionally PWM-dimmable) LED. Mirrors gpiozero LED / PWMLED."""

    @property
    @abstractmethod
    def value(self) -> float:
        """Brightness: 0 (off) to 1 (fully on). Non-PWM LEDs are only 0 or 1."""

    @value.setter
    @abstractmethod
    def value(self, value: float) -> None: ...

    @property
    @abstractmethod
    def is_lit(self) -> bool: ...

    @abstractmethod
    def on(self) -> None: ...

    @abstractmethod
    def off(self) -> None: ...

    @abstractmethod
    def toggle(self) -> None: ...

    @abstractmethod
    def blink(
        self,
        on_time: float = 1,
        off_time: float = 1,
        fade_in_time: float = 0,
        fade_out_time: float = 0,
        n: Optional[int] = None,
        background: bool = True,
    ) -> None:
        """Blink n times (forever if None). Fades are only valid on PWM LEDs."""

    @abstractmethod
    def pulse(
        self,
        fade_in_time: float = 1,
        fade_out_time: float = 1,
        n: Optional[int] = None,
        background: bool = True,
    ) -> None:
        """Fade in and out repeatedly. Only valid on PWM LEDs."""

    @abstractmethod
    def close(self) -> None: ...


class LedBoard(ABC, Generic[M]):
    """A named collection of LEDs (or nested boards). Mirrors gpiozero LEDBoard."""

    @abstractmethod
    def __getattr__(self, name: str) -> M:
        """Member LED by name, e.g. ``board.red``."""

    @abstractmethod
    def __getitem__(self, key: Union[int, str]) -> M: ...

    @abstractmethod
    def __iter__(self) -> Iterator[M]: ...

    @abstractmethod
    def __len__(self) -> int: ...

    @property
    @abstractmethod
    def value(self) -> Tuple: ...

    @value.setter
    @abstractmethod
    def value(self, value: Tuple) -> None: ...

    @abstractmethod
    def on(self, *names: Union[int, str]) -> None:
        """Turn on all members, or only the named / indexed ones."""

    @abstractmethod
    def off(self, *names: Union[int, str]) -> None: ...

    @abstractmethod
    def toggle(self, *names: Union[int, str]) -> None: ...

    @abstractmethod
    def blink(
        self,
        on_time: float = 1,
        off_time: float = 1,
        fade_in_time: float = 0,
        fade_out_time: float = 0,
        n: Optional[int] = None,
        background: bool = True,
    ) -> None: ...

    @abstractmethod
    def pulse(
        self,
        fade_in_time: float = 1,
        fade_out_time: float = 1,
        n: Optional[int] = None,
        background: bool = True,
    ) -> None: ...

    @abstractmethod
    def close(self) -> None: ...


class Button(ABC):
    """A momentary or latching input. Mirrors gpiozero Button."""

    @property
    @abstractmethod
    def is_pressed(self) -> bool: ...

    @property
    @abstractmethod
    def value(self) -> int:
        """1 when pressed, 0 when not."""

    @property
    @abstractmethod
    def pull_up(self) -> Optional[bool]: ...

    @property
    @abstractmethod
    def is_held(self) -> bool: ...

    @property
    @abstractmethod
    def held_time(self) -> Optional[float]:
        """Seconds the button has been held (past hold_time), or None."""

    @property
    @abstractmethod
    def pressed_time(self) -> Optional[float]:
        """Seconds the button has been pressed, or None."""

    @property
    @abstractmethod
    def hold_time(self) -> float: ...

    @hold_time.setter
    @abstractmethod
    def hold_time(self, value: float) -> None: ...

    @property
    @abstractmethod
    def hold_repeat(self) -> bool: ...

    @hold_repeat.setter
    @abstractmethod
    def hold_repeat(self, value: bool) -> None: ...

    @property
    @abstractmethod
    def when_pressed(self) -> Callback: ...

    @when_pressed.setter
    @abstractmethod
    def when_pressed(self, callback: Callback) -> None: ...

    @property
    @abstractmethod
    def when_released(self) -> Callback: ...

    @when_released.setter
    @abstractmethod
    def when_released(self, callback: Callback) -> None: ...

    @property
    @abstractmethod
    def when_held(self) -> Callback: ...

    @when_held.setter
    @abstractmethod
    def when_held(self, callback: Callback) -> None: ...

    @abstractmethod
    def wait_for_press(self, timeout: Optional[float] = None) -> bool: ...

    @abstractmethod
    def wait_for_release(self, timeout: Optional[float] = None) -> bool: ...

    @abstractmethod
    def close(self) -> None: ...


class ButtonBoard(ABC):
    """A named collection of buttons. Mirrors gpiozero ButtonBoard."""

    @abstractmethod
    def __getattr__(self, name: str) -> Button:
        """Member button by name, e.g. ``board.red``."""

    @abstractmethod
    def __getitem__(self, key: Union[int, str]) -> Button: ...

    @abstractmethod
    def __iter__(self) -> Iterator[Button]: ...

    @abstractmethod
    def __len__(self) -> int: ...

    @property
    @abstractmethod
    def value(self) -> Tuple: ...

    @property
    @abstractmethod
    def is_pressed(self) -> bool:
        """True if any member is pressed."""

    @property
    @abstractmethod
    def when_pressed(self) -> Callback:
        """Called when any member is pressed."""

    @when_pressed.setter
    @abstractmethod
    def when_pressed(self, callback: Callback) -> None: ...

    @property
    @abstractmethod
    def when_released(self) -> Callback: ...

    @when_released.setter
    @abstractmethod
    def when_released(self, callback: Callback) -> None: ...

    @abstractmethod
    def wait_for_press(self, timeout: Optional[float] = None) -> bool: ...

    @abstractmethod
    def wait_for_release(self, timeout: Optional[float] = None) -> bool: ...

    @abstractmethod
    def close(self) -> None: ...


class Lcd(ABC):
    """Character LCD. Mirrors lcd.LCD_HD44780_I2C."""

    cols: int
    rows: int

    @property
    @abstractmethod
    def message(self) -> str: ...

    @message.setter
    @abstractmethod
    def message(self, message: str) -> None:
        """Display text; ``\\n`` starts a new row, long rows wrap."""

    @abstractmethod
    def clear(self, backlight: bool = True) -> None: ...

    @abstractmethod
    def printLine(self, message: str, row: int) -> None: ...

    @abstractmethod
    def resetMessage(self) -> None: ...


class RgbMatrix(ABC):
    """
    The NeoPixel matrix: 32-pixel ring around the big button, 8 pixels inside
    it, and a 16-pixel ring around each key. Mirrors rgb.RGBButton.
    """

    @abstractmethod
    def off(self) -> None: ...

    @abstractmethod
    def fill(self, color: RGB) -> None: ...

    # Big button
    @abstractmethod
    def fillButton(self, color: RGB) -> None: ...

    @abstractmethod
    def pulseButton(self, color: RGB = (255, 255, 255), duration: float = 1) -> None: ...

    @abstractmethod
    def flashButton(self, color: RGB = (255, 255, 255), duration: float = 1) -> None: ...

    @abstractmethod
    def stopButton(self) -> None: ...

    # Ring around the big button
    @abstractmethod
    def fillRing(self, color: RGB) -> None: ...

    @abstractmethod
    def pulseRing(self, color: RGB = (0, 0, 100), duration: float = 2.5) -> None: ...

    @abstractmethod
    def chaseRing(self, color: RGB = (0, 0, 255), duration: float = 5) -> None: ...

    @abstractmethod
    def flashRing(self, color: RGB = (0, 0, 100), duration: float = 2.5) -> None: ...

    @abstractmethod
    def unicornRing(self, duration: float = 25) -> None: ...

    @abstractmethod
    def stopRing(self) -> None: ...

    # Key rings
    @abstractmethod
    def fillKey1(self, color: RGB) -> None: ...

    @abstractmethod
    def fillKey2(self, color: RGB) -> None: ...

    @abstractmethod
    def chaseKey1(self, color: RGB = (0, 0, 255), duration: float = 5) -> None: ...

    @abstractmethod
    def chaseKey2(self, color: RGB = (0, 0, 255), duration: float = 5) -> None: ...

    @abstractmethod
    def flashKey1(self, color: RGB = (0, 0, 100), duration: float = 2.5) -> None: ...

    @abstractmethod
    def flashKey2(self, color: RGB = (0, 0, 100), duration: float = 2.5) -> None: ...

    @abstractmethod
    def pulseKey1(self, color: RGB = (255, 255, 255), duration: float = 1) -> None: ...

    @abstractmethod
    def pulseKey2(self, color: RGB = (255, 255, 255), duration: float = 1) -> None: ...

    @abstractmethod
    def stopKey1(self) -> None: ...

    @abstractmethod
    def stopKey2(self) -> None: ...


class Keypad(ABC):
    """The Arduino keypad used to enter prompted parameters."""

    @abstractmethod
    def prompt(self, allowed_chars: str) -> str:
        """Ask the user for a value made of allowed_chars; blocks until entered."""


class System(ABC):
    """Host-level functions."""

    @property
    @abstractmethod
    def cpu_temperature(self) -> float:
        """Degrees Celsius."""

    @abstractmethod
    def poweroff(self) -> None: ...

    @abstractmethod
    def reboot(self) -> None: ...


class DasHardware(ABC):
    """Everything on the Das Deployer panel."""

    switch_lights: LedBoard[Led]   # red, yellow, green, blue (PWM)
    switches: ButtonBoard     # red, yellow, green, blue
    toggle_lights: LedBoard[Led]   # dev, test, stage, prod
    toggles: ButtonBoard      # dev, test, stage, prod (latching)
    keys: ButtonBoard         # one, two
    leds: LedBoard[LedBoard[Led]]            # switch_lights + toggle_lights
    big_button: Button
    lcd: Lcd
    rgb: RgbMatrix
    keypad: Keypad
    system: System

    def run(self, main: Callable[[], None]) -> None:
        """Run the application's main loop. Implementations may wrap it (e.g. a GUI)."""
        main()

    @abstractmethod
    def close(self) -> None: ...
