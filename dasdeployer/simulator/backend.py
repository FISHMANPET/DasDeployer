"""
Mutable state for the simulated CI backend. Set from command-line flags at
startup, then changed at runtime from the tk GUI or the terminal console.
"""
import threading
from collections.abc import Iterable

from envs import ENVS, EnvKey, to_env_key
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


class BackendState:
    def __init__(self):
        self.lock = threading.Lock()
        self.enabled: dict[EnvKey, bool] = {k: True for k in ENVS}
        self.next_outcome = "Succeeded"
        self.build_seconds = 8

    def set_enabled(self, env: EnvKey, value):
        with self.lock:
            self.enabled[env] = bool(value)

    def set_outcome(self, label):
        with self.lock:
            if label in OUTCOMES:
                self.next_outcome = label

    def set_build_seconds(self, seconds):
        with self.lock:
            self.build_seconds = max(1, int(seconds))

    def configure(self, outcome=None, build_seconds: int | None=None, disabled: Iterable[str]=()):
        """Apply startup flags. outcome and disabled use the short names."""
        if outcome is not None:
            self.set_outcome(OUTCOME_NAMES[outcome])
        if build_seconds is not None:
            self.set_build_seconds(build_seconds)
        for env in disabled:
            self.set_enabled(to_env_key(env), False)

    def describe(self):
        with self.lock:
            enabled = ", ".join(env for env, on in self.enabled.items() if on) or "none"
            return (f"enabled: {enabled} | next result: {self.next_outcome} | "
                    f"build duration: {self.build_seconds}s")


BACKEND = BackendState()
