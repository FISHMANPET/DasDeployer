# mypy: ignore-errors
"""
Stand-in for local_settings.py when running the simulator without
--real-settings. Provides the same names dasdeployer.py imports.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from simulator.mock_pipelines import MockPipelines


@dataclass
class PromptedParameter:
    paramater_name: str  # (sic) matches the attribute name dasdeployer.py reads
    allowed_chars: str


@dataclass
class FixedParameter:
    name: str
    value: str


@dataclass
class SimEnvironment:
    branch: str
    prompted_parms: List[PromptedParameter] = field(default_factory=list)
    fixed_parms: List[FixedParameter] = field(default_factory=list)


@dataclass
class SimConfig:
    name: str
    environments: Dict[str, Optional[SimEnvironment]]
    pipeline_class: type = MockPipelines


ALPHA = SimConfig(
    name="Sim Project Alpha",
    environments={
        "Dev": SimEnvironment(
            branch="dev/feature-x",
            # prompted_parms=[PromptedParameter("built_for", "abcdefghijklmnopqrstuvwxyz_")],
            prompted_parms=[],
            fixed_parms=[FixedParameter("source", "dasdeployer-sim")],
        ),
        "Test": SimEnvironment(branch="tst/release-1"),
        "Stage": SimEnvironment(branch="main"),
        "Prod": SimEnvironment(branch="main"),
    },
)

BETA = SimConfig(
    name="Sim Project Beta",
    environments={
        "Dev": SimEnvironment(branch="dev/beta"),
        "Test": None,  # no Test environment for this project
        "Stage": SimEnvironment(branch="main"),
        "Prod": SimEnvironment(branch="main"),
    },
)

DAS_CONFIGS = [ALPHA, BETA]
