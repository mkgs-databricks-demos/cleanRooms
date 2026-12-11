"""Exit codes and typed errors (L200 index: shared conventions)."""
from __future__ import annotations
from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    VALIDATION = 10
    FIXED_DRIFT = 20
    APPROVAL = 30
    REMOTE = 40
    PARTIAL_APPLY = 50


class CleanRoomSdkError(Exception):
    exit_code: ExitCode = ExitCode.VALIDATION


class ManifestError(CleanRoomSdkError):
    """Manifest could not be loaded, resolved or validated."""
    exit_code = ExitCode.VALIDATION

    def __init__(self, message: str, findings: list | None = None):
        super().__init__(message)
        self.findings = findings or []


class FixedDriftError(CleanRoomSdkError):
    exit_code = ExitCode.FIXED_DRIFT


class ApprovalError(CleanRoomSdkError):
    exit_code = ExitCode.APPROVAL


class RemoteError(CleanRoomSdkError):
    exit_code = ExitCode.REMOTE


class PartialApplyError(CleanRoomSdkError):
    exit_code = ExitCode.PARTIAL_APPLY
