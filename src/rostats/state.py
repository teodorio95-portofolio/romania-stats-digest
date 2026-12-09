"""state/series.json on the data branch: what was already reported and which sources keep failing.

{"reported": {"<series id>": ["2026-10", ...]},
 "failures": {"<series id>": 2},
 "latest":   {"<series id>": {"period": "2026-10", "value": 7.0, "seen": "2026-12-11"}}}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ALERT_STREAK = 3  # consecutive failed runs before the email shows "surse degradate"
KEEP_REPORTED = 24  # periods remembered per series


@dataclass
class State:
    path: Path
    reported: dict[str, list[str]] = field(default_factory=dict)
    failures: dict[str, int] = field(default_factory=dict)
    latest: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, state_dir: str | Path) -> State:
        path = Path(state_dir) / "series.json"
        if not path.exists():
            return cls(path)
        data = json.loads(path.read_text())
        return cls(path, data.get("reported", {}), data.get("failures", {}), data.get("latest", {}))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"reported": self.reported, "failures": self.failures, "latest": self.latest}
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")

    def was_reported(self, series_id: str) -> set[str]:
        return set(self.reported.get(series_id, []))

    def mark_reported(self, series_id: str, period: str) -> None:
        periods = sorted({*self.reported.get(series_id, []), period})
        self.reported[series_id] = periods[-KEEP_REPORTED:]

    def failed(self, series_id: str) -> int:
        self.failures[series_id] = self.failures.get(series_id, 0) + 1
        return self.failures[series_id]

    def ok(self, series_id: str) -> None:
        self.failures.pop(series_id, None)
