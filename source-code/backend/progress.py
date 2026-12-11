from __future__ import annotations

from dataclasses import asdict, dataclass
from threading import Lock
from time import monotonic


@dataclass
class TransferState:
    transfer_id: str
    phase: str
    owner: str = "admin"
    transferred: int = 0
    total: int = 0
    bytes_per_second: float = 0.0
    error: str = ""
    started_at: float = 0.0
    updated_at: float = 0.0

    def public(self) -> dict[str, object]:
        value = asdict(self)
        value["percent"] = (
            round(self.transferred * 100 / self.total, 1)
            if self.total > 0 else None
        )
        value.pop("started_at")
        value.pop("updated_at")
        value.pop("owner")
        return value


class TransferProgress:
    retention_seconds = 1800
    max_entries = 2000

    def __init__(self) -> None:
        self._states: dict[str, TransferState] = {}
        self._lock = Lock()

    def _prune(self, now: float) -> None:
        expired = [
            transfer_id for transfer_id, state in self._states.items()
            if now - state.updated_at > self.retention_seconds
        ]
        for transfer_id in expired:
            self._states.pop(transfer_id, None)
        if len(self._states) >= self.max_entries:
            finished = sorted(
                (state for state in self._states.values() if state.phase in {"complete", "failed"}),
                key=lambda state: state.updated_at,
            )
            for state in finished[:len(self._states) - self.max_entries + 1]:
                self._states.pop(state.transfer_id, None)

    def start(self, transfer_id: str, phase: str, total: int = 0, owner: str = "admin") -> bool:
        now = monotonic()
        with self._lock:
            self._prune(now)
            if transfer_id in self._states:
                return False
            self._states[transfer_id] = TransferState(
                transfer_id=transfer_id,
                phase=phase,
                owner=owner,
                total=max(0, total),
                started_at=now,
                updated_at=now,
            )
            return True

    def update(
        self,
        transfer_id: str,
        transferred: int,
        total: int,
        bytes_per_second: float,
    ) -> None:
        now = monotonic()
        with self._lock:
            state = self._states.get(transfer_id)
            if state is None or state.phase in {"complete", "failed"}:
                return
            state.phase = "transferring"
            state.transferred = max(0, transferred)
            state.total = max(0, total)
            state.bytes_per_second = max(0.0, bytes_per_second)
            state.updated_at = now

    def finish(self, transfer_id: str) -> None:
        with self._lock:
            state = self._states.get(transfer_id)
            if state is None:
                return
            state.phase = "complete"
            state.transferred = state.total
            state.updated_at = monotonic()

    def fail(self, transfer_id: str, error: str) -> None:
        with self._lock:
            state = self._states.get(transfer_id)
            if state is None:
                return
            state.phase = "failed"
            state.error = error[:240]
            state.updated_at = monotonic()

    def get(self, transfer_id: str, owner: str | None = None) -> dict[str, object] | None:
        with self._lock:
            self._prune(monotonic())
            state = self._states.get(transfer_id)
            if state is not None and owner is not None and state.owner != owner:
                return None
            return state.public() if state else None


transfer_progress = TransferProgress()
