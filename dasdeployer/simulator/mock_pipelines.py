# mypy: ignore-errors
"""
Offline pipeline backend. Behaves like gha.GhaWorkflows from the app's point of
view: approve() starts a build, and a poll thread updates the shared QueryResult.
Environment availability and build outcomes are controlled from the GUI.
"""
import time
from dataclasses import dataclass

from pipelines import BuildState, Pipelines, PollStatusThread, QueryResult, QueryResultStatus
from simulator.backend import BACKEND, OUTCOMES

# Environment name -> suffix used on QueryResult attributes
ENV_ATTRS = {"Dev": "dev", "Test": "tst", "Stage": "stage", "Prod": "prod"}


@dataclass
class SimBuildState(BuildState):
    finish_at: float = 0.0


class MockPipelines(Pipelines):
    def __init__(self, config):
        # Deliberately not calling Pipelines.__init__: it builds a GitHub client.
        self._poll_thread = None
        self._poll_thread_class = MockPollThread
        self.config = config
        self.last_result = QueryResult()
        self.github_conn = None
        self.connection = None
        self._next_build_number = 100
        print(f"[sim] MockPipelines loaded for '{config.name}'")

    def approve(self, approve_env, params):
        attr = ENV_ATTRS.get(approve_env)
        if attr is None:
            return None
        env_cfg = self.config.environments.get(approve_env)
        branch = getattr(env_cfg, "branch", None)
        print(f"[sim] approve {approve_env}: branch={branch} params={params}")
        time.sleep(1)  # pretend to dispatch the workflow

        with BACKEND.lock:
            duration = BACKEND.build_seconds
        self._next_build_number += 1
        state = SimBuildState(
            number=self._next_build_number,
            result=QueryResultStatus.RUNNING.value,
            finish_at=time.time() + duration,
        )
        setattr(self.last_result, f"build_{attr}", state)
        setattr(self.last_result, f"deploying_{attr}", True)
        return state


class MockPollThread(PollStatusThread):
    def __init__(self, config, github_conn, last_result, connection, interval=10):
        super().__init__(config, github_conn, connection, last_result, interval)
        self.delay = 1

    def run(self):
        while True:
            self.poll_once()
            if self.stoprequest.wait(self.delay):
                break

    def poll_once(self):
        result = self._last_result
        now = time.time()
        with BACKEND.lock:
            enabled = dict(BACKEND.enabled)
            outcome = OUTCOMES[BACKEND.next_outcome]

        for env, attr in ENV_ATTRS.items():
            env_cfg = self.config.environments.get(env)
            setattr(result, f"enable_{attr}", bool(env_cfg) and enabled.get(env, False))
            setattr(result, f"branch_{attr}", getattr(env_cfg, "branch", None))

            build = getattr(result, f"build_{attr}")
            deploying = False
            if build is not None and build.result == QueryResultStatus.RUNNING.value:
                if now >= getattr(build, "finish_at", 0):
                    build.result = outcome
                    print(f"[sim] build {build.number} to {env} finished: {outcome}")
                else:
                    deploying = True
            # Setting this is what flags QueryResult.changed, as in gha.py
            setattr(result, f"deploying_{attr}", deploying)
