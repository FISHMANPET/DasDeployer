"""
Configuration classes used by local_settings.py (and simulator/sim_settings.py).

local_settings.py is gitignored because it holds credentials; the class
definitions live here so they can be committed and shared. Settings modules
should import from this module rather than defining their own copies.
"""
from dataclasses import dataclass

# from typing import Optional, Dict, List


@dataclass
class Paramater:
    name: str
    value: str


@dataclass
class PromptedParameter:
    allowed_chars: str
    display_name: str
    paramater_name: str

# @dataclass(kw_only=True)
# class FixedParameter:
#     allowed_chars: str


@dataclass
class Environment:
    name: str
    prompted_parms: list[PromptedParameter]
    fixed_parms: list[Paramater]
    branch: str | None


@dataclass
class DasDeployerConfig:
    name: str
    github_repo: str
    github_pat: str
    github_url: str | None
    pipeline_class: type
    environments: dict[str, Environment | None]


@dataclass
class ADOConfig(DasDeployerConfig):
    ado_org_url: str
    ado_pat: str
    ado_project: str
    # ado_pipeline_ids: Dict[str, int]


@dataclass
class CircleCIConfig(DasDeployerConfig):
    circle_org: str
    circle_pat: str
    circle_project: str
    # circle_workflows: Dict[str, Optional[str]]
    circle_url: str | None


@dataclass(kw_only=True)
class GHAConfig(DasDeployerConfig):
    gha_workflows: dict[str, int | str | None]
    # environments: dict[str, int | str | None]
