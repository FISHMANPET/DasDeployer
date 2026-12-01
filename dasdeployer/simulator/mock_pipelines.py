# mypy: ignore-errors
"""
Offline pipeline backend. Behaves like gha.GhaWorkflows from the app's point of
view: approve() starts a build, and a poll thread updates the shared QueryResult.
Environment availability and build outcomes are controlled from the GUI.
"""
import time
from dataclasses import dataclass

from config import DasDeployerConfig
from envs import ENVS, EnvKey
from pipelines import (
    BuildState,
    Pipelines,
    PollStatusThread,
    # QueryResult,
    QueryResultStatus,
)

from simulator.backend import BACKEND, OUTCOMES

# Environment name -> suffix used on QueryResult attributes
# ENV_ATTRS = {"Dev": "dev", "Test": "tst", "Stage": "stage", "Prod": "prod"}


@dataclass
class SimBuildState(BuildState):
    finish_at: float = 0.0


class MockPipelines(Pipelines[DasDeployerConfig, None]):
    def __init__(self, config):
        super().__init__(config)
        self._next_build_number = 100
        print(f"[sim] MockPipelines loaded for '{config.name}'")

    def _create_connection(self) -> None:
        return None

    def _create_poll_thread(self) -> "MockPollThread":
        return MockPollThread(
            self.config,
            self.github_conn,
            self.connection,
            self.last_result,
            interval=1
        )

    def approve(self, approve_env: EnvKey, params):
        env = self.last_result.get_env(approve_env)
        # if env is None:
        #     return None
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
        env.build = state
        env.deploying = True
        return state


class MockPollThread(PollStatusThread[DasDeployerConfig, None]):

    def run(self):
        while True:
            self.poll_once()
            if self.stoprequest.wait(self.delay):
                break

    def poll_once(self):
        result = self.last_result
        now = time.time()
        with BACKEND.lock:
            enabled = dict(BACKEND.enabled)
            outcome = OUTCOMES[BACKEND.next_outcome]

        for key in ENVS:
            env = result.get_env(key)
            env_cfg = self.config.environments.get(key)
            env.enabled = bool(env_cfg) and enabled.get(key, False)
            env.branch = getattr(env_cfg, "branch", None)

            build = env.build
            deploying = False
            if build is not None and build.result == QueryResultStatus.RUNNING.value:
                if now >= getattr(build, "finish_at", 0):
                    build.result = outcome
                    print(f"[sim] build {build.number} to {key} finished: {outcome}")
                else:
                    deploying = True
            # Setting this is what flags QueryResult.changed, as in gha.py
            env.deploying = deploying
