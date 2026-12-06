"""Historique des benchmarks DNS (JSON, 50 derniers)."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

from ..core.paths import app_data_dir

MAX_RUNS = 50


class BenchmarkHistory:
    def __init__(self, path: Path | None = None):
        self.path = path or (app_data_dir() / "dns_benchmarks.json")

    def runs(self) -> list[dict]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def add(self, record: dict) -> None:
        runs = (self.runs() + [record])[-MAX_RUNS:]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(runs, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)


CSV_FIELDS = ["provider", "variant", "filtering", "address", "cold_median_ms", "warm_mean_ms",
              "warm_median_ms", "warm_min_ms", "warm_max_ms", "success_rate", "icmp_ms", "status"]


def results_to_csv(results: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(CSV_FIELDS)

    def f(x):
        return "" if x is None else round(x, 2)

    for r in results:
        w.writerow([r["provider"], r["variant"], r["filtering"], r["address"],
                    f(r["cold"]["median"]), f(r["warm"]["mean"]), f(r["warm"]["median"]),
                    f(r["warm"]["minimum"]), f(r["warm"]["maximum"]),
                    round(r["success_rate"] * 100, 1), f(r["icmp_ms"]), r["status"]])
    return buf.getvalue()
