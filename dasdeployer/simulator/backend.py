# mypy: ignore-errors
"""
Mutable state for the simulated CI backend. Set from command-line flags at
startup, then changed at runtime from the tk GUI or the terminal console.
"""
import threading

from pipelines import QueryResultStatus

# Display label -> value stored in BuildState.result
OUTCOMES = {
    "Succeeded": QueryResultStatus.SUCCEEDED.value,
    "Failed": QueryResultStatus.FAILED.value,
    "Canceled": QueryResultStatus.CANCELED.value,
    "Partially succeeded": QueryResultStatus.PARTIAL.value,
}

# Short names for the command line and console -> display label
OUTCOME_NAMES = {
    "succeeded": "Succeeded",
    "failed": "Failed",
    "canceled": "Canceled",
    "partial": "Partially succeeded",
}

# Short names for the command line and console -> environment name
ENV_NAMES = {"dev": "Dev", "test": "Test", "stage": "Stage", "prod": "Prod"}


class BackendState:
    def __init__(self):
        self.lock = threading.Lock()
        self.enabled = {"Dev": True, "Test": True, "Stage": True, "Prod": True}
        self.next_outcome = "Succeeded"
        self.build_seconds = 8

    def set_enabled(self, env, value):
        with self.lock:
            self.enabled[env] = bool(value)

    def set_outcome(self, label):
        with self.lock:
            if label in OUTCOMES:
                self.next_outcome = label

    def set_build_seconds(self, seconds):
        with self.lock:
            self.build_seconds = max(1, int(seconds))

    def configure(self, outcome=None, build_seconds=None, disabled=()):
        """Apply startup flags. outcome and disabled use the short names."""
        if outcome is not None:
            self.set_outcome(OUTCOME_NAMES[outcome])
        if build_seconds is not None:
            self.set_build_seconds(build_seconds)
        for env in disabled:
            self.set_enabled(ENV_NAMES[env], False)

    def describe(self):
        with self.lock:
            enabled = ", ".join(env for env, on in self.enabled.items() if on) or "none"
            return (f"enabled: {enabled} | next result: {self.next_outcome} | "
                    f"build duration: {self.build_seconds}s")


BACKEND = BackendState()
