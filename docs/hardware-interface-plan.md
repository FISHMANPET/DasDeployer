# Refactor: hardware interface base class with Pi and tkinter implementations

> **Status:** implemented. This is the design plan, kept for reference. Where the code and this document disagree, the code is right.

## Context
The first simulator swapped Pi libraries out from underneath an unmodified `dasdeployer.py`. It did this by injecting `sys.modules` fakes for smbus2, neopixel, board and serial, using gpiozero MockFactory, and patching `check_call`. That worked, but it was implicit. The goal of this refactor is an explicit hardware abstraction instead:
- An abstract **base interface** that exposes everything the real hardware interfaces expose, used or not.
- A **Pi implementation** that wraps the real devices.
- A **tkinter mock implementation** that only has to implement what Das Deployer uses today.
- `dasdeployer.py` talks only to the base interface and picks the implementation from **command-line arguments**.

## Package layout
```
dasdeployer/hardware/
  __init__.py      create_hardware(kind, mock_pipelines) -> DasHardware   (lazy-imports pi / tk)
  base.py          ABCs: Led, LedBoard, Button, ButtonBoard, Lcd, RgbMatrix, Keypad, System, DasHardware
  pi.py            PiHardware + PiLed / PiLedBoard / PiButton / PiButtonBoard / SerialKeypad / PiSystem
  tk_hardware.py   TkHardware + TkLed / TkLedBoard / TkButton / TkButtonBoard / TkLcd / MemoryPixelStrip / TkKeypad / TkSystem
  tk_gui.py        tkinter panel (moved from simulator/gui.py, now reading Tk* components)
dasdeployer/simulator/   keeps only the fake CI backend: backend.py, mock_pipelines.py, sim_settings.py
```
**Removed:** `simulate.py`, `simulator/fake_smbus2.py`, `fake_neopixel.py`, `fake_board.py`, `fake_serial.py`, `stubs.py` and `gui.py`. `simulator/events.py` (LogTee and queues) moved into `hardware/tk_gui.py`.

## `hardware/base.py`: the interface (fully typed, `abc.ABC`)
`Callback = Optional[Callable[[], None]]`. Every method on these classes is an `@abstractmethod` or abstract property.

- **Led** (mirrors the gpiozero LED/PWMLED surface):
  - `value` (get/set, 0..1 float or bool) and `is_lit`.
  - `on()`, `off()`, `toggle()`.
  - `blink(on_time=1, off_time=1, fade_in_time=0, fade_out_time=0, n=None, background=True)`.
  - `pulse(fade_in_time=1, fade_out_time=1, n=None, background=True)`.
  - `close()`.
- **LedBoard**:
  - Member access by name through `__getattr__(name) -> Led` (keeps `hw.switch_lights.red` typed for mypy) and `__getitem__`.
  - `__iter__`, `__len__`, `value` (tuple).
  - `on(*names)`, `off(*names)`, `toggle(*names)`, `blink(...)`, `pulse(...)`, `close()`.
- **Button** (mirrors gpiozero Button):
  - State: `is_pressed`, `value`, `pull_up`, `is_held`, `held_time`, `pressed_time`.
  - Settings: `hold_time` and `hold_repeat` (get/set).
  - Callbacks: `when_pressed`, `when_released` and `when_held` (get/set Callback).
  - Waiting: `wait_for_press(timeout=None)` and `wait_for_release(timeout=None)`.
  - `close()`.
- **ButtonBoard**:
  - Member access by name through `__getattr__(name) -> Button`, plus `__getitem__`, `__iter__ -> Iterator[Button]` and `__len__`.
  - `value`, `is_pressed`.
  - Group-level `when_pressed` / `when_released`.
  - `wait_for_press` / `wait_for_release`, `close()`.
- **Lcd** (mirrors `LCD_HD44780_I2C`): `cols`, `rows`, `message` (get/set), `clear(backlight=True)`, `printLine(message, row)`, `resetMessage()`.
- **RgbMatrix** (mirrors `RGBButton`; method names kept as-is):
  - Whole matrix: `off`, `fill`.
  - Button: `fillButton`, `pulseButton`, `flashButton`, `stopButton`.
  - Ring: `fillRing`, `pulseRing`, `chaseRing`, `flashRing`, `unicornRing`, `stopRing`.
  - Keys: `fillKey1/2`, `chaseKey1/2`, `flashKey1/2`, `pulseKey1/2`, `stopKey1/2`.
- **Keypad** (the Arduino serial protocol): `prompt(allowed_chars: str) -> str`.
- **System**: `cpu_temperature` (property), `poweroff()`, `reboot()`.
- **DasHardware**:
  - Component attributes: `switch_lights: LedBoard` (red/yellow/green/blue) and `switches: ButtonBoard`.
  - Toggles and keys: `toggle_lights: LedBoard` (dev/test/stage/prod), `toggles: ButtonBoard` and `keys: ButtonBoard` (one/two).
  - Everything else: `leds: LedBoard` (switch_lights + toggle_lights), `big_button: Button`, `lcd: Lcd`, `rgb: RgbMatrix`, `keypad: Keypad`, `system: System`.
  - `run(main: Callable[[], None])`. The default calls `main()`, and Tk overrides it.
  - `close()`.

## `hardware/pi.py`: real implementation
- `PiHardware.__init__` holds the pin map moved unchanged out of `dasdeployer.py`: `LEDBoard(red=17, …, pwm=True)`, `ButtonBoard(..., hold_time=5)`, toggles `pull_up=False`, keys, `Button(7)`.
- **Thin delegating wrappers:**
  - `PiLed(gz_led)` and `PiButton(gz_button)` forward every property and method to the gpiozero device. Callback getters return the callable the app set. Fades and `pulse` are only passed through for PWM LEDs.
  - `PiLedBoard(gz_board, members)` and `PiButtonBoard(gz_board, names)` build their name→wrapper maps and forward group operations to the gpiozero board, so group blinking stays synchronised.
  - `leds` = `PiLedBoard(LEDBoard(sl, tl), ...)`.
- `lcd = LCD_HD44780_I2C()`. `lcd.py` changes `class LCD_HD44780_I2C(Lcd)` and nothing else.
- `rgb = RGBButton()` (see the rgb.py change below).
- `SerialKeypad`: the body of the old `dasdeployer.get_prompt_value` moved here (`Serial(baudrate=9600, timeout=0)`, port `/dev/ttyACM1`, start → chars → readline → end).
- `PiSystem`: `gpiozero.CPUTemperature().temperature` and `check_call(['sudo', 'poweroff'|'reboot'])`.
- Every Pi-only import (gpiozero, smbus2 via lcd, neopixel, serial) happens inside `pi.py`, which is only imported when `--interface pi` is chosen.

## `rgb.py` change (small, keeps one copy of the animation code)
- `class RGBButton(RgbMatrix)` with a new optional `pixels=None` constructor argument.
- When `pixels` is None, it lazily does `import neopixel, board` and builds the NeoPixel as before. The pin and pixel order moved inside that branch.
- This makes `rgb.py` importable off the Pi (`dasdeployer.py` still does `from rgb import Color`). The mock reuses the real animations through `RGBButton(pixels=MemoryPixelStrip(72))`.
- `demo.py` and `key.py` keep working unchanged on the Pi.

## `hardware/tk_hardware.py`: mock implementation (pure Python, no gpiozero)
The mock implements only the behaviour Das Deployer uses. Anything unused raises `NotImplementedError`.

- **TkLed:**
  - Implements `value` get/set, `is_lit`, `on`, `off` and `blink(...)` with fades, `n` and `background` (a stepping thread at about 30 fps, cancelled by on/off/value).
  - `toggle`, `pulse` and `close` raise NotImplementedError.
- **TkLedBoard(members):**
  - Implements member access, `__iter__`, `value` (read), `on()`, `off()` and `blink(...)`. For `background=False`, blink runs each child's blink in a thread and joins them.
  - Everything else raises NotImplementedError.
- **TkButton:**
  - Implements the state properties, `hold_time`, `when_pressed`, `when_released`, `when_held`, `wait_for_press` and `wait_for_release` (using threading.Event).
  - Internal `_press()` / `_release()` are called by the GUI's input worker thread. Callbacks run synchronously in that thread, as gpiozero does. `when_held` fires from a `threading.Timer(hold_time)` thread if the button is still pressed, once, without repeat. Callback exceptions are caught and printed.
- **TkButtonBoard:** implements member access, `__iter__`, `value` and `is_pressed`. Group callbacks and waits raise NotImplementedError.
- **TkLcd:** implements `message` get/set with the same wrapping as `lcd.py` (split on `\n`, wrap at 20 columns, 4 rows), plus `printLine` and `clear`. It keeps the rows under a lock for the GUI (`get_rows()`) and renders `chr(0xDF)` as `°`. `resetMessage` raises NotImplementedError.
- **MemoryPixelStrip:** a list-backed pixel buffer (slice get/set, `fill`, `show` → snapshot). `rgb = RGBButton(pixels=MemoryPixelStrip(72))`.
- **TkKeypad:** `prompt(chars)` queues a request for the GUI dialog and blocks on an Event until the value arrives.
- **TkSystem:** `cpu_temperature` returns 45.0. `poweroff` and `reboot` end the simulator (see below).
- **TkHardware(mock_pipelines: bool)** builds the components. `hold_time=5` is set on the switches to match the Pi.
  - `run(main)` installs the LogTee on stdout/stderr and starts `main` in a daemon thread.
  - It then builds the `SimulatorGUI(self, show_backend_controls=mock_pipelines)` from `tk_gui.py` and runs the mainloop.
  - When the window closes it flushes stdout/stderr and calls `os._exit(exit_code)`, using the code the GUI returns.

### Poweroff and reboot in the simulator
Off and Reset in the diagnostics menu should behave like their Pi equivalents, not be skipped.

- **Poweroff:** `TkSystem.poweroff()` puts exit code `0` on `TkSystem.exit_requests`, then blocks forever. Like `sudo poweroff`, it never returns to the app.
  - The GUI's `_tick` reads `exit_requests`, destroys the window, and `SimulatorGUI.run()` returns that code.
  - The app's own shutdown sequence still runs first: "Switching off...", a 3-second pause, LEDs off.
- **Reboot:** `TkSystem.reboot()` does the same with `REBOOT_EXIT_CODE` (75), and the parent process starts a fresh simulator.
  - With `--interface tk`, the first process doesn't run the simulator itself. `TkHardware.run` sees that `DASDEPLOYER_SIM_CHILD` is unset and calls `_supervise()`.
  - `_supervise()` loops: it runs `[sys.executable] + sys.argv` with `DASDEPLOYER_SIM_CHILD=1` and waits for it. Exit code 75 starts it again; any other code ends the loop and becomes the parent's exit code. Ctrl+C gives 130.
  - The child process is the actual simulator (GUI plus app).
- **Why a new process:** the app keeps its state in module globals and background threads (the main loop, the pipeline poller, the LED animations). Those can't be cleanly reset in place, so a fresh process is the only faithful equivalent of a reboot.
- The same terminal stays attached across restarts, so log output carries on in one console.
- Closing the window by hand exits with code 0, the same as poweroff.

## `hardware/tk_gui.py`
This is the earlier `simulator/gui.py`, re-pointed at the hardware object:
- Devices are `hw.switches.red`, `hw.toggles.dev`, `hw.keys.one`, `hw.big_button`.
- LED values come from `hw.switch_lights.<c>.value` and `hw.toggle_lights.<env>.value`.
- LCD rows come from `hw.lcd.get_rows()`, and pixels from `hw.pixels.snapshot()`.
- Prompts come from the TkKeypad queue.

- Poweroff and reboot requests come from `hw.system.exit_requests`. `run()` returns the requested exit code, or 0 when the user closes the window.

Threading rules: Tk is only touched on the main thread, which polls with `after(33)`, and the single InputWorker thread calls `TkButton._press/_release`. The backend controls import `simulator.backend` only when they are shown.

## `dasdeployer.py` changes
- **Imports:** removed the gpiozero, `check_call`, `LCD_HD44780_I2C`, `RGBButton` and `Serial` imports, the module-level device construction, and `get_prompt_value`.
- **Global:** `hw: DasHardware`, assigned in `main()`.
- **Settings:** loaded by module name. `DAS_CONFIGS = importlib.import_module(settings).DAS_CONFIGS` is stored in a module global.
- **Mechanical renames** throughout:
  - `lcd.` → `hw.lcd.`, `rgbmatrix.` → `hw.rgb.`, `switchLight.` → `hw.switch_lights.`, `switch.` → `hw.switches.`.
  - `toggleLight.` → `hw.toggle_lights.`, `toggle.` → `hw.toggles.`, `keys.` → `hw.keys.`, `leds.` → `hw.leds.`, `big_button` → `hw.big_button`.
  - `CPUTemperature().temperature` → `hw.system.cpu_temperature`, `check_call([...poweroff])` → `hw.system.poweroff()` (and `reboot()`), `get_prompt_value(prompt)` → `hw.keypad.prompt(prompt.allowed_chars)`.
- **Command line** (argparse):
  - `--interface {pi,tk}` (default `pi`).
  - `--mock-pipelines`, which uses `simulator.sim_settings` as the settings module.
  - `--settings MODULE` (default `local_settings`; mutually exclusive with `--mock-pipelines`).
  - `--keys-disabled`.
- **Startup:** `hw = create_hardware(args.interface, mock_pipelines=...)` followed by `hw.run(app_main)`. The old `main()` body became `app_main()`.
- **No-argument behaviour is unchanged:** `run.sh` and `scripts/dasdeployer.sh` still work, because Pi with real settings is the default.

## Mock pipelines on either interface
The hardware interface and the pipeline backend are independent choices, so `--mock-pipelines` works with `--interface pi` as well as `tk`. That lets you try out the real panel on the Pi without touching real pipelines. The settings module already didn't depend on the interface. What was missing was a way to control the mock backend with no tk window.

- **Startup flags** (argparse group "mock pipeline options"; `parse_args` rejects them without `--mock-pipelines`):
  - `--mock-outcome {succeeded,failed,canceled,partial}`: the result of builds when they finish (default succeeded).
  - `--mock-build-seconds N`: how long builds take (default 8).
  - `--mock-disable ENV`: start with `dev`, `test`, `stage` or `prod` unavailable. Repeatable.
  - They work with both interfaces. In tk they seed the window's controls, and the reboot supervisor passes them on to each new child because it reuses `sys.argv`.
- **`simulator/backend.py`:**
  - `OUTCOME_NAMES` and `ENV_NAMES` map the short command-line names to the display labels and environment names.
  - `BackendState.configure(outcome, build_seconds, disabled)` applies the flags.
  - `describe()` gives a one-line summary of the state.
- **`simulator/console.py`:**
  - `start_console()` starts a daemon thread that reads commands from stdin, but only if stdin is a TTY. It returns whether it started.
  - Over SSH (e.g. `run.sh --mock-pipelines`) you get live control. Under the systemd service stdin isn't a terminal, so no console starts and only the flags apply.
  - Commands: `status`, `enable <env>|all`, `disable <env>|all`, `outcome <result>`, `duration <seconds>`, `help`.
  - `handle_command(line)` is a separate pure function, so the commands can be tested without a terminal.
- **`dasdeployer.setup_mock_pipelines(args)`** runs in `main()` before the hardware is created when `--mock-pipelines` is given.
  - It applies the flags to `BACKEND`.
  - Unless the interface is tk (which has its own controls), it starts the console. If stdin isn't a terminal, it prints the fixed backend state instead.
- `create_hardware`'s `mock_pipelines` argument still only matters for tk, where it shows the backend controls in the window. `PiHardware` doesn't need it.

## Docs / deps
- `requirements-sim.txt` is just `PyGithub==2.3.0`, since the mock doesn't need gpiozero.
- The README simulator section uses `uv run --with-requirements requirements-sim.txt dasdeployer\dasdeployer.py --interface tk --mock-pipelines`, with a short note about the interface layer and the uv setup.
- A README subsection, "Mock pipelines on the real panel", covers the Pi command, the `--mock-*` flags and the console commands.

## Verification
1. Pi-only modules are never imported in Tk mode: creating `create_hardware('tk', mock_pipelines=True)` must succeed with no gpiozero, smbus2, neopixel or serial imported.
2. In `--interface tk --mock-pipelines`:
   - Startup shows the blink and unicorn animation, followed by the project-select menu (red/yellow/green).
   - Dev toggle → keypad dialog → "Turn Keys" → `1`+`2` → big button → "Build N triggered" → ~8 s later "Status: Build Complete" with a green pulse.
   - Holding red for 5 s opens diagnostics; blue exits it. Holding green for 5 s opens the key-toggle menu.
   - In diagnostics, red (Off) closes the window and the command exits with code 0. Yellow (Reset) closes the window and a fresh one opens with the same arguments.
3. `--interface tk` with real settings polls GitHub.
4. `--interface pi --mock-pipelines --mock-outcome failed --mock-build-seconds 2 --mock-disable test`:
   - The backend starts with Test disabled, so Test's toggle light stays off.
   - A Dev deploy ends with "Status: Build failed" about 2 s after it starts.
   - Over SSH, the console accepts `status`, `enable test` and `outcome succeeded`, and they change the next build.
   - Under the service, no console starts.
   - Off the Pi this was checked with `PiHardware` on gpiozero mock pins, with smbus2, serial and neopixel stubbed.
5. `--mock-outcome` without `--mock-pipelines` is rejected with a usage error.
6. `mypy` is clean for `base.py` and `dasdeployer.py`; `pi.py` and the tk modules use `# mypy: ignore-errors`, as lcd.py and rgb.py do.
7. On the Pi, `run.sh` with no arguments behaves the same as before.
