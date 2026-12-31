"""Errors the engine can raise. Each carries a short machine code for the protocol."""

from __future__ import annotations

import errno
import os


class MuninnError(Exception):
    code = "error"

    def __init__(self, message: str = "", **details):
        super().__init__(message)
        self.details = details


class ConfigError(MuninnError):
    code = "config"


class VolumeNotFound(MuninnError):
    code = "volume_not_found"


class VolumeMismatch(MuninnError):
    """A drive with the right name but the wrong disk ID is connected."""

    code = "volume_mismatch"


class SourceGone(MuninnError):
    """The card (or source folder) disappeared, for example it was unplugged."""

    code = "source_gone"


class DestinationGone(MuninnError):
    """The destination drive disappeared or stopped accepting writes."""

    code = "destination_gone"


class DestinationFull(MuninnError):
    code = "destination_full"


class DestinationExists(MuninnError):
    """A file already sits under the final name. Nothing is ever overwritten."""

    code = "destination_exists"


class SourceChanged(MuninnError):
    """The source file changed while it was being copied."""

    code = "source_changed"


class VerifyError(MuninnError):
    """The copy read back from the destination does not match the source."""

    code = "verify_failed"


class UploadError(MuninnError):
    """A cloud API upload request failed."""

    code = "upload_failed"


class UploadAuthError(UploadError):
    """The cloud API rejected authentication (HTTP 401/403)."""

    code = "upload_auth"


class Cancelled(MuninnError):
    code = "cancelled"


class Busy(MuninnError):
    """Another import is running on this data folder."""

    code = "busy"


class NeedsAnswer(MuninnError):
    """The plan cannot run until a question is answered (place name, culled or not)."""

    code = "needs_answer"


class NotPermitted(MuninnError):
    """macOS refused to open a folder or a file: "Operation not permitted" (EPERM).

    A privacy setting of the Mac (Files & Folders, Full Disk Access), not a drive that
    went away and not a broken file (decision 59). ``path`` is what was refused, or ""
    when Python did not say; ``step`` is what Muninn was doing, and ``where`` the line of
    the engine that was refused, so that "Technical details" always say which step failed.
    """

    code = "not_permitted"


class HistoryUnavailable(MuninnError):
    """Muninn's own data folder, or the ledger in it, cannot be opened (decision 60).

    ``path`` is the folder, ``reason`` what Python or SQLite said. ``can_start_new`` is true
    when "Start with a new history" is an answer: set by ``DataFolder``. ``passing`` is for
    what goes away by itself (another Muninn holds the ledger, the disk is full): a new
    history would not help there.
    """

    code = "history"

    def __init__(self, message: str = "", passing: bool = False, **details):
        super().__init__(message, **{"can_start_new": False, **details})
        self.passing = passing


def refused(exc: BaseException | None) -> bool:
    """macOS said no (EPERM), as opposed to a drive or a file going wrong. EACCES ("Permission
    denied") is the folder's own permissions, which the person changes elsewhere: not this."""
    return isinstance(exc, OSError) and exc.errno == errno.EPERM


def not_permitted(exc: OSError, path: str | os.PathLike = "", step: str = "",
                  where: str = "", **details) -> NotPermitted:
    """The named error for a refusal: the path Python gave, else the one Muninn was opening."""
    what = os.fspath(exc.filename) if exc.filename else os.fspath(path) if path else ""
    reason = exc.strerror or os.strerror(errno.EPERM)
    message = (f"macOS did not let Muninn open {what} ({reason})" if what
               else f"macOS did not let Muninn do it ({reason})")
    said = [f"step: {step}" if step else "", f"at {where}" if where else ""]
    if any(said):
        message += "; " + ", ".join(x for x in said if x)
    return NotPermitted(message, path=what, step=step, where=where, **details)
