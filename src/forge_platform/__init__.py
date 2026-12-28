"""! @brief Shared runtime platform services."""

from .environment import plan_environment
from .graphics import detect_graphics
from .probes import verify_graphics
from .profiles import select_profile
from .qualification import qualify
from .snapshot import capture, load
from .system import detect_system

__all__ = [
    "capture",
    "detect_graphics",
    "detect_system",
    "load",
    "plan_environment",
    "qualify",
    "select_profile",
    "verify_graphics",
]
