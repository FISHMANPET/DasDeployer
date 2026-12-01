"""
Stand-in for local_settings.py when running the simulator without
--real-settings. Provides the same names dasdeployer.py imports, built from
the real config classes in config.py.
"""
from string import ascii_lowercase  # noqa: F401  (used by the commented example)

from config import (
    DasDeployerConfig,
    Environment,
    Paramater,
    PromptedParameter,  # noqa: F401  (used by the commented example)
)
from envs import EnvKey

from simulator.mock_pipelines import MockPipelines


def sim_env(name: str, branch: str, **kwargs) -> Environment:
    """Environment with empty parameter lists unless given."""
    return Environment(
        name=name,
        branch=branch,
        prompted_parms=kwargs.get("prompted_parms", []),
        fixed_parms=kwargs.get("fixed_parms", []),
    )


def sim_config(name: str, environments: dict[EnvKey, Environment | None]) -> DasDeployerConfig:
    """Config wired to MockPipelines; the GitHub fields are never used."""
    return DasDeployerConfig(
        name=name,
        github_repo="sim/sim",
        github_pat="sim",
        github_url=None,
        pipeline_class=MockPipelines,
        environments=environments,
    )


ALPHA = sim_config(
    "Sim Project Alpha",
    {
        "Dev": sim_env(
            "dev",
            "dev/feature-x",
            # prompted_parms=[PromptedParameter(
            #     allowed_chars=ascii_lowercase,
            #     display_name="Built For",
            #     paramater_name="built_for",
            # )],
            fixed_parms=[Paramater(name="source", value="dasdeployer-sim")],
        ),
        "Test": sim_env("test", "tst/release-1"),
        "Stage": sim_env("stage", "main"),
        "Prod": sim_env("prod", "main"),
    },
)

BETA = sim_config(
    "Sim Project Beta",
    {
        "Dev": sim_env("dev", "dev/beta"),
        "Test": None,  # no Test environment for this project
        "Stage": sim_env("stage", "main"),
        "Prod": sim_env("prod", "main"),
    },
)

DAS_CONFIGS = [ALPHA, BETA]
