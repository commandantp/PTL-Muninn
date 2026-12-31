"""PTL Muninn engine: verified memory card import and backup.

The engine is plain Python with no third-party dependency. Everything that is
specific to one operating system lives in ``muninn.platform``. Everything that
is specific to one person (drives, folder names, name patterns) lives in a
settings profile, never in this code.
"""

__version__ = "1.0.3"

# Version of the JSON Lines protocol spoken by ``muninn serve`` (docs/PROTOCOL.md).
PROTOCOL_VERSION = 3
