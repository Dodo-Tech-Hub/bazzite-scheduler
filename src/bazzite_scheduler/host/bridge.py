"""The host bridge: the only module that starts processes (see contracts/host-bridge.md).

ponytail: only the result type exists so far, the bridge itself is built in the host-command phase.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class HostResult:
    exit_status: int
    stdout: str
    stderr: str
