"""
`dasdeployer.hardware`
====================================================

Hardware interface for Das Deployer. Use ``create_hardware`` to get an
implementation; implementation modules are imported lazily so the tkinter
simulator never needs the Pi-only libraries.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from hardware.base import DasHardware

INTERFACES = ("pi", "tk")


def create_hardware(kind: str = "pi", mock_pipelines: bool = False) -> DasHardware:
    """
    kind: "pi" for the real Raspberry Pi hardware, "tk" for the desktop simulator.
    mock_pipelines: (tk only) show controls for the simulated CI backend.
    """
    if kind == "pi":
        from hardware.pi import PiHardware
        return PiHardware()
    if kind == "tk":
        from hardware.tk_hardware import TkHardware
        return TkHardware(mock_pipelines=mock_pipelines)
    raise ValueError(f"Unknown hardware interface {kind!r}; expected one of {INTERFACES}")
