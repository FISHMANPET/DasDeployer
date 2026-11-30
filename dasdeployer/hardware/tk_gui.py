# mypy: ignore-errors
"""
`dasdeployer.hardware.tk_gui`
====================================================

tkinter front panel for hardware.tk_hardware.TkHardware.

Threading rules:
  * Tk is only touched from the main thread. Hardware state (LCD rows, pixel
    snapshot, LED values, keypad prompts) is polled with root.after().
  * Button presses are never delivered on the Tk thread. Callbacks run
    synchronously in the thread that presses the button, and some block (e.g.
    waiting on a keypad prompt the GUI must answer), so presses are handed to a
    single InputWorker thread.
"""
import math
import queue
import threading
import tkinter as tk
import traceback
from tkinter import ttk

# Pixel ranges, matching rgb.py
RING = range(0, 32)
BUTTON = range(32, 40)
KEY1 = range(40, 56)
KEY2 = range(56, 72)

BG = "#3b3f45"
UNLIT = "#202020"

SWITCHES = [("red", "#ff3030", "R"), ("yellow", "#ffd21f", "Y"),
            ("green", "#2ee05a", "G"), ("blue", "#2f80ff", "B")]
TOGGLES = [("dev", "Dev", "D"), ("test", "Test", "T"), ("stage", "Stage", "S"), ("prod", "Prod", "P")]

KEYMAP_MOMENTARY = {"r": "red", "y": "yellow", "g": "green", "b": "blue",
                    "1": "key1", "2": "key2", "space": "big"}
KEYMAP_TOGGLE = {"d": "dev", "t": "test", "s": "stage", "p": "prod"}

# Lines printed to stdout/stderr, mirrored into the log pane
LOG_LINES: "queue.Queue[str]" = queue.Queue()


class LogTee:
    """Wraps a text stream, passing writes through and queueing complete lines."""

    def __init__(self, stream):
        self._stream = stream
        self._buf = ""
        self._lock = threading.Lock()

    def write(self, s):
        if self._stream is not None:
            try:
                self._stream.write(s)
            except Exception:
                pass
        with self._lock:
            self._buf += s
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                LOG_LINES.put(line)
        return len(s)

    def flush(self):
        if self._stream is not None:
            try:
                self._stream.flush()
            except Exception:
                pass

    def __getattr__(self, name):
        return getattr(self._stream, name)


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def _mix(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _boost(rgb):
    # LEDs at 20% duty still look bright; gamma-boost so dim pixels stay visible.
    return tuple(255 * ((c / 255) ** 0.45) if c > 0 else 0 for c in rgb)


def _pixel_color(rgb):
    if max(rgb) == 0:
        return UNLIT
    return _rgb_to_hex(_boost(rgb))


class InputWorker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="sim-input")
        self._queue = queue.Queue()

    def submit(self, fn):
        self._queue.put(fn)

    def run(self):
        while True:
            fn = self._queue.get()
            try:
                fn()
            except Exception:
                traceback.print_exc()


class SimulatorGUI:
    def __init__(self, hw, show_backend_controls=False):
        self.hw = hw
        self.show_backend_controls = show_backend_controls
        self.worker = InputWorker()
        self.worker.start()

        self.devices = {
            "red": hw.switches.red, "yellow": hw.switches.yellow,
            "green": hw.switches.green, "blue": hw.switches.blue,
            "dev": hw.toggles.dev, "test": hw.toggles.test,
            "stage": hw.toggles.stage, "prod": hw.toggles.prod,
            "key1": hw.keys.one, "key2": hw.keys.two,
            "big": hw.big_button,
        }
        self._held = set()          # momentary inputs currently pressed
        self._keys_down = set()     # keyboard keys down (to ignore auto-repeat)
        self._toggle_on = {name: False for name, _, _ in TOGGLES}
        self._cache = {}
        self._dialog = None

        self.root = tk.Tk()
        self.root.title("Das Deployer Simulator")
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

        self.canvas = tk.Canvas(self.root, width=1000, height=560, bg=BG, highlightthickness=0)
        self.canvas.pack(padx=10, pady=10)
        self.canvas.bind("<Button-1>", lambda e: self.canvas.focus_set(), add="+")

        self._build_panel()
        self._build_controls()

        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)

    # ------------------------------------------------------------------ layout

    def _build_panel(self):
        c = self.canvas
        label_font = ("Segoe UI", 10)

        # LCD
        c.create_rectangle(30, 30, 440, 170, fill="#151515", outline="#000", width=2)
        self.lcd_bg = c.create_rectangle(45, 45, 425, 155, fill="#2443c9", outline="")
        self.lcd_rows = [
            c.create_text(57, 52 + i * 25, anchor="nw", text=" " * 20,
                          font=("Consolas", 18, "bold"), fill="#e6eeff")
            for i in range(4)
        ]

        # Illuminated square buttons
        self.switch_items = {}
        for i, (name, color, key) in enumerate(SWITCHES):
            x0, y0 = 45 + i * 100, 205
            tag = f"sw_{name}"
            item = c.create_rectangle(x0, y0, x0 + 70, y0 + 70, fill=UNLIT,
                                      outline="#444", width=2, tags=(tag,))
            c.create_text(x0 + 35, y0 + 88, text=f"{name.title()} [{key}]",
                          fill="#ddd", font=label_font)
            self._bind_momentary(tag, name)
            on = _hex_to_rgb(color)
            self.switch_items[name] = (item, _mix(on, (0, 0, 0), 0.8), on)
        c.create_text(225, 316, text="hold 5 s: Red = diagnostics, Green = key toggle",
                      fill="#999", font=("Segoe UI", 9))

        # Toggle switches with LEDs
        self.toggle_items = {}
        for i, (name, label, key) in enumerate(TOGGLES):
            cx = 80 + i * 100
            tag = f"tog_{name}"
            led = c.create_oval(cx - 9, 331, cx + 9, 349, fill="#3a2600", outline="#111")
            c.create_rectangle(cx - 24, 362, cx + 24, 450, fill="#1f4fa8",
                               outline="#0c2350", width=2, tags=(tag,))
            lever = c.create_line(cx, 406, cx, 440, width=9, fill="#e0e0e0",
                                  capstyle="round", tags=(tag,))
            c.create_oval(cx - 8, 398, cx + 8, 414, fill="#bbb", outline="#555", tags=(tag,))
            c.create_text(cx, 468, text=f"{label} [{key}]", fill="#ddd", font=label_font)
            c.tag_bind(tag, "<ButtonPress-1>", lambda e, n=name: self._flip_toggle(n))
            self.toggle_items[name] = (led, lever, cx)

        # Big button: 32-pixel outer ring, dome, 8-pixel inner ring
        bx, by = 730, 205
        self.ring_dots = self._ring(bx, by, 150, 7, len(RING))
        self.dome = c.create_oval(bx - 105, by - 105, bx + 105, by + 105, fill="#2b2b2b",
                                  outline="#888", width=3, tags=("big",))
        self.button_dots = self._ring(bx, by, 50, 10, len(BUTTON), tags=("big",))
        c.create_text(bx, by + 175, text="Big button [Space]", fill="#ddd", font=label_font)
        self._bind_momentary("big", "big")

        # Keys, each with a 16-pixel ring
        self.key_items = {}
        for name, kx, ky, label in (("key1", 620, 470, "Key 1 [1]"), ("key2", 840, 470, "Key 2 [2]")):
            tag = f"key_{name}"
            dots = self._ring(kx, ky, 50, 5, len(KEY1))
            c.create_oval(kx - 30, ky - 30, kx + 30, ky + 30, fill="#9a9a9a",
                          outline="#444", width=2, tags=(tag,))
            slot = c.create_line(kx, ky - 18, kx, ky + 18, width=6, fill="#333", tags=(tag,))
            c.create_text(kx, ky + 68, text=label, fill="#ddd", font=label_font)
            self._bind_momentary(tag, name)
            self.key_items[name] = (dots, slot, kx, ky)

    def _ring(self, cx, cy, radius, dot, count, tags=()):
        items = []
        for k in range(count):
            angle = -math.pi / 2 + 2 * math.pi * k / count
            x = cx + radius * math.cos(angle)
            y = cy + radius * math.sin(angle)
            items.append(self.canvas.create_oval(x - dot, y - dot, x + dot, y + dot,
                                                 fill=UNLIT, outline="", tags=tags))
        return items

    def _build_controls(self):
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        if self.show_backend_controls:
            # Imported lazily: only relevant with --mock-pipelines
            from simulator.backend import BACKEND, OUTCOMES

            lf = ttk.LabelFrame(frame, text="Simulated CI backend")
            lf.pack(fill="x")
            ttk.Label(lf, text="Environments enabled:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
            self._env_vars = []
            for i, env in enumerate(("Dev", "Test", "Stage", "Prod")):
                var = tk.BooleanVar(value=BACKEND.enabled[env])
                ttk.Checkbutton(lf, text=env, variable=var,
                                command=lambda e=env, v=var: BACKEND.set_enabled(e, v.get())
                                ).grid(row=0, column=1 + i, sticky="w", padx=4)
                self._env_vars.append(var)

            ttk.Label(lf, text="Next build result:").grid(row=1, column=0, sticky="w", padx=6, pady=4)
            outcome = tk.StringVar(value=BACKEND.next_outcome)
            combo = ttk.Combobox(lf, values=list(OUTCOMES), textvariable=outcome,
                                 state="readonly", width=20)
            combo.grid(row=1, column=1, columnspan=2, sticky="w", padx=4)
            combo.bind("<<ComboboxSelected>>", lambda e: BACKEND.set_outcome(outcome.get()))

            ttk.Label(lf, text="Build duration (s):").grid(row=1, column=3, sticky="e", padx=4)
            duration = tk.IntVar(value=BACKEND.build_seconds)
            ttk.Spinbox(lf, from_=1, to=600, textvariable=duration, width=6
                        ).grid(row=1, column=4, sticky="w", padx=4)

            def set_duration(*_):
                try:
                    BACKEND.set_build_seconds(duration.get())
                except (tk.TclError, ValueError):
                    pass

            duration.trace_add("write", set_duration)
            self._duration = duration
        else:
            tk.Label(frame, text="Pipelines: settings module (real backend)",
                     fg="#ddd", bg=BG, anchor="w").pack(fill="x")

        self.notice = tk.Label(frame, text="", fg="#ffb347", bg=BG, anchor="w",
                               font=("Segoe UI", 10, "bold"))
        self.notice.pack(fill="x", pady=(6, 2))

        log_frame = tk.Frame(frame, bg=BG)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, height=8, bg="#111", fg="#ccc", font=("Consolas", 9),
                           state="disabled", wrap="none")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    # ------------------------------------------------------------------ input

    def _bind_momentary(self, tag, name):
        self.canvas.tag_bind(tag, "<ButtonPress-1>", lambda e: self._momentary_down(name))
        self.canvas.tag_bind(tag, "<ButtonRelease-1>", lambda e: self._momentary_up(name))

    def _momentary_down(self, name):
        if name in self._held:
            return
        self._held.add(name)
        self.worker.submit(self.devices[name]._press)

    def _momentary_up(self, name):
        if name not in self._held:
            return
        self._held.discard(name)
        self.worker.submit(self.devices[name]._release)

    def _flip_toggle(self, name):
        on = not self._toggle_on[name]
        self._toggle_on[name] = on
        device = self.devices[name]
        self.worker.submit(device._press if on else device._release)

    @staticmethod
    def _is_text_widget(widget):
        return isinstance(widget, (tk.Entry, ttk.Entry, tk.Spinbox, tk.Text))

    def _on_key_press(self, event):
        if self._is_text_widget(event.widget):
            return
        key = event.keysym.lower()
        if key in KEYMAP_MOMENTARY:
            self._momentary_down(KEYMAP_MOMENTARY[key])
        elif key in KEYMAP_TOGGLE and key not in self._keys_down:
            self._keys_down.add(key)
            self._flip_toggle(KEYMAP_TOGGLE[key])

    def _on_key_release(self, event):
        key = event.keysym.lower()
        self._keys_down.discard(key)
        if key in KEYMAP_MOMENTARY:
            self._momentary_up(KEYMAP_MOMENTARY[key])

    # ------------------------------------------------------------------ refresh

    def run(self):
        """Run until the window closes; returns the process exit code."""
        self.exit_code = 0
        self._tick()
        self.root.mainloop()
        return self.exit_code

    def _tick(self):
        try:
            self._refresh()
        except Exception:
            traceback.print_exc()
        try:
            # poweroff() / reboot() ask for the window to close
            self.exit_code = self.hw.system.exit_requests.get_nowait()
        except queue.Empty:
            self.root.after(33, self._tick)
        else:
            self.root.destroy()

    def _cfg(self, item, **kw):
        key = tuple(sorted(kw.items()))
        if self._cache.get(item) != key:
            self._cache[item] = key
            self.canvas.itemconfigure(item, **kw)

    def _coords(self, item, *coords):
        if self._cache.get(("c", item)) != coords:
            self._cache[("c", item)] = coords
            self.canvas.coords(item, *coords)

    def _refresh(self):
        hw = self.hw

        # LCD
        for item, line in zip(self.lcd_rows, hw.lcd.get_rows()):
            self._cfg(item, text=line)
        self._cfg(self.lcd_bg, fill="#2443c9" if hw.lcd.backlight else "#0d1a4d")

        # NeoPixels
        pixels = hw.pixels.snapshot()
        for item, idx in zip(self.ring_dots, RING):
            self._cfg(item, fill=_pixel_color(pixels[idx]))
        for item, idx in zip(self.button_dots, BUTTON):
            self._cfg(item, fill=_pixel_color(pixels[idx]))
        button_px = [pixels[i] for i in BUTTON]
        avg = tuple(sum(p[ch] for p in button_px) / len(button_px) for ch in range(3))
        dome = _rgb_to_hex(_mix((43, 43, 43), _boost(avg), 0.85)) if max(avg) > 0 else "#2b2b2b"
        big_pressed = hw.big_button.is_pressed
        self._cfg(self.dome, fill=dome, outline="#ffffff" if big_pressed else "#888",
                  width=5 if big_pressed else 3)

        for name, rng in (("key1", KEY1), ("key2", KEY2)):
            dots, slot, kx, ky = self.key_items[name]
            for item, idx in zip(dots, rng):
                self._cfg(item, fill=_pixel_color(pixels[idx]))
            if self.devices[name].is_pressed:
                self._coords(slot, kx - 18, ky, kx + 18, ky)
            else:
                self._coords(slot, kx, ky - 18, kx, ky + 18)

        # Square button lights (PWM 0..1)
        for name, (item, off, on) in self.switch_items.items():
            value = getattr(hw.switch_lights, name).value
            pressed = self.devices[name].is_pressed
            self._cfg(item, fill=_rgb_to_hex(_mix(off, on, value)),
                      outline="#ffffff" if pressed else "#444", width=4 if pressed else 2)

        # Toggles
        for name, (led, lever, cx) in self.toggle_items.items():
            lit = getattr(hw.toggle_lights, name).value
            self._cfg(led, fill="#ffb000" if lit else "#3a2600")
            if self.devices[name].is_pressed:
                self._coords(lever, cx, 406, cx, 372)
            else:
                self._coords(lever, cx, 406, cx, 440)

        # Keypad prompt
        if self._dialog is None:
            try:
                request = hw.keypad.requests.get_nowait()
            except queue.Empty:
                pass
            else:
                self._open_prompt(request)

        # Notices (e.g. skipped poweroff)
        try:
            while True:
                self.notice.configure(text=hw.system.notices.get_nowait())
        except queue.Empty:
            pass

        # Log
        lines = []
        try:
            while len(lines) < 200:
                lines.append(LOG_LINES.get_nowait())
        except queue.Empty:
            pass
        if lines:
            self.log.configure(state="normal")
            self.log.insert("end", "\n".join(lines) + "\n")
            excess = int(self.log.index("end-1c").split(".")[0]) - 1000
            if excess > 0:
                self.log.delete("1.0", f"{excess}.0")
            self.log.see("end")
            self.log.configure(state="disabled")

    # ------------------------------------------------------------------ prompt

    def _open_prompt(self, request):
        top = tk.Toplevel(self.root)
        top.title("Keypad prompt")
        top.transient(self.root)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", top.bell)  # the app blocks until it gets a value
        self._dialog = top

        allowed = request.allowed_chars
        ttk.Label(top, text="The app is waiting for a value from the keypad.").pack(padx=12, pady=(12, 2), anchor="w")
        ttk.Label(top, text=f"Allowed characters: {allowed or '(any)'}").pack(padx=12, anchor="w")
        value = tk.StringVar()
        entry = ttk.Entry(top, textvariable=value, width=40)
        entry.pack(padx=12, pady=8)
        error = ttk.Label(top, text="", foreground="#c00")
        error.pack(padx=12, anchor="w")

        def submit(*_):
            text = value.get().strip()
            if not text:
                error.configure(text="Enter a value.")
                return
            bad = set(text) - set(allowed) if allowed else set()
            if bad:
                error.configure(text=f"Not allowed: {''.join(sorted(bad))}")
                return
            request.submit(text)
            top.destroy()
            self._dialog = None

        ttk.Button(top, text="Send", command=submit).pack(padx=12, pady=(4, 12), anchor="e")
        entry.bind("<Return>", submit)
        entry.focus_set()
