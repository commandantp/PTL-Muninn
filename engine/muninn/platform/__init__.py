"""Operating-system adapters. The core imports from here and nowhere else."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterable

from .base import PlatformAdapter, Volume

__all__ = ["PlatformAdapter", "Volume", "get_adapter"]


def get_adapter(extra_roots: Iterable[Path] = ()) -> PlatformAdapter:
    """The adapter for the system the engine is running on."""
    if sys.platform == "darwin":
        from .macos import MacOSAdapter
        return MacOSAdapter(extra_roots)
    if sys.platform == "win32":
        from .windows import WindowsAdapter
        return WindowsAdapter(extra_roots)
    if sys.platform == "linux":
        from .linux import LinuxAdapter
        return LinuxAdapter(extra_roots)
    return PlatformAdapter(extra_roots)
