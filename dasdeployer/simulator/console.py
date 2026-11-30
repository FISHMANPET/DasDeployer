# mypy: ignore-errors
"""
Terminal console for controlling the simulated CI backend when there's no tk
window, e.g. running --interface pi --mock-pipelines over SSH. Only starts
when stdin is an interactive terminal, so it stays out of the way under systemd.
"""
import sys
import threading

from simulator.backend import BACKEND, ENV_NAMES, OUTCOME_NAMES

HELP = f"""[mock console] commands:
  status                       show the mock backend state
  enable  <env>|all            make an environment deployable ({', '.join(ENV_NAMES)})
  disable <env>|all            make an environment unavailable
  outcome <result>             result of the next build to finish ({', '.join(OUTCOME_NAMES)})
  duration <seconds>           how long new builds take
  help                         show this help"""


def handle_command(line):
    """Run one console command and return the text to print."""
    words = line.strip().lower().split()
    if not words:
        return ""
    command, args = words[0], words[1:]

    if command in ("help", "?"):
        return HELP
    if command == "status":
        return f"[mock console] {BACKEND.describe()}"
    if command in ("enable", "disable") and len(args) == 1:
        names = list(ENV_NAMES) if args[0] == "all" else args
        if not all(name in ENV_NAMES for name in names):
            return f"[mock console] unknown environment {args[0]!r}; use {', '.join(ENV_NAMES)} or all"
        for name in names:
            BACKEND.set_enabled(ENV_NAMES[name], command == "enable")
        return f"[mock console] {BACKEND.describe()}"
    if command == "outcome" and len(args) == 1:
        if args[0] not in OUTCOME_NAMES:
            return f"[mock console] unknown result {args[0]!r}; use {', '.join(OUTCOME_NAMES)}"
        BACKEND.set_outcome(OUTCOME_NAMES[args[0]])
        return f"[mock console] {BACKEND.describe()}"
    if command == "duration" and len(args) == 1:
        try:
            BACKEND.set_build_seconds(int(args[0]))
        except ValueError:
            return "[mock console] duration must be a whole number of seconds"
        return f"[mock console] {BACKEND.describe()}"
    return f"[mock console] unrecognised command {line.strip()!r}; type 'help'"


def _console_loop(stream):
    print(f"[mock console] mock pipelines active. {BACKEND.describe()}")
    print("[mock console] type 'help' for commands")
    for line in stream:
        output = handle_command(line)
        if output:
            print(output)


def start_console(stream=None):
    """Start the console in a background thread if stdin is a terminal. Returns True if started."""
    stream = sys.stdin if stream is None else stream
    if stream is None or not stream.isatty():
        return False
    threading.Thread(target=_console_loop, args=(stream,), daemon=True,
                     name="mock-console").start()
    return True
