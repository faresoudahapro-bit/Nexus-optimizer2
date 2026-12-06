from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass


@dataclass
class Stats:
    count: int = 0
    mean: float | None = None
    median: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    stdev: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def summarize(values: list[float | None]) -> Stats:
    vals = [v for v in values if v is not None]
    if not vals:
        return Stats()
    return Stats(
        count=len(vals),
        mean=statistics.fmean(vals),
        median=statistics.median(vals),
        minimum=min(vals),
        maximum=max(vals),
        stdev=statistics.stdev(vals) if len(vals) > 1 else 0.0,
    )
