"""Moteur de benchmark DNS.

Méthode (identique pour tous les serveurs) :
  * Sonde « froide » : nom aléatoire inexistant sous le domaine de référence
    (ex. nx3fa9c1.google.com). Impossible d'être en cache : mesure la résolution récursive.
    NXDOMAIN est une réponse valide. (Un FAI/serveur qui détourne NXDOMAIN fausserait ce test.)
  * Sonde « chaude » : 1 requête d'amorçage (latence ignorée) puis N répétitions du vrai
    domaine : mesure la réponse depuis le cache du résolveur.
Les deux séries sont présentées SÉPARÉMENT. Exécution séquentielle par défaut ; mode parallèle
limité à 4 serveurs simultanés. Aucune valeur n'est inventée : un serveur muet = « Indisponible ».
"""
from __future__ import annotations

import secrets
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from . import icmp, resolver
from .providers import DnsProvider
from .stats import Stats, summarize

MAX_PARALLEL = 4
DEFAULT_DOMAINS = ["google.com", "cloudflare.com", "microsoft.com", "github.com", "wikipedia.org"]


@dataclass
class BenchmarkConfig:
    domains: list[str] = field(default_factory=lambda: list(DEFAULT_DOMAINS))
    warm_repetitions: int = 3
    cold_per_domain: int = 1
    timeout: float = 2.0
    protocol: str = "udp"
    parallel: int = 1
    icmp: bool = False
    port: int = 53
    abort_after_failures: int = 3  # serveur muet : on arrête après N échecs sans aucun succès


@dataclass
class ServerResult:
    provider_id: str
    provider: str
    variant: str
    filtering: str
    address: str
    cold: Stats
    warm: Stats
    total: int
    failed: int
    icmp_ms: float | None
    status: str
    last_error: str | None = None

    @property
    def success_rate(self) -> float:
        return 0.0 if self.total == 0 else (self.total - self.failed) / self.total

    def to_dict(self) -> dict:
        return {
            "provider_id": self.provider_id, "provider": self.provider, "variant": self.variant,
            "filtering": self.filtering, "address": self.address,
            "cold": self.cold.to_dict(), "warm": self.warm.to_dict(),
            "total": self.total, "failed": self.failed,
            "success_rate": round(self.success_rate, 4), "icmp_ms": self.icmp_ms,
            "status": self.status, "last_error": self.last_error,
        }


def _cold_name(domain: str) -> str:
    return f"nx{secrets.token_hex(5)}.{domain}"


def measure_server(provider: DnsProvider, address: str, cfg: BenchmarkConfig,
                   cancel: threading.Event | None = None) -> ServerResult:
    cold: list[float] = []
    warm: list[float] = []
    counters = {"total": 0, "failed": 0, "streak": 0, "ok": 0}
    last_error: str | None = None

    def run(domain: str, expect_answer: bool):
        nonlocal last_error
        r = resolver.query(address, domain, cfg.timeout, cfg.protocol, cfg.port,
                           expect_answer=expect_answer)
        counters["total"] += 1
        if r.ok:
            counters["ok"] += 1
            counters["streak"] = 0
        else:
            counters["failed"] += 1
            counters["streak"] += 1
            last_error = r.error
        return r

    def dead() -> bool:
        return counters["ok"] == 0 and counters["streak"] >= cfg.abort_after_failures

    done = False
    for domain in cfg.domains:
        if done or (cancel and cancel.is_set()):
            break
        for _ in range(cfg.cold_per_domain):
            r = run(_cold_name(domain), False)
            if r.ok:
                cold.append(r.rtt_ms)
            if dead():
                done = True
                break
        if done:
            break
        run(domain, True)  # amorçage du cache : latence ignorée
        for _ in range(cfg.warm_repetitions):
            r = run(domain, True)
            if r.ok:
                warm.append(r.rtt_ms)
            if dead():
                done = True
                break

    icmp_ms = icmp.ping_avg_ms(address) if cfg.icmp and counters["ok"] else None
    rate = 0.0 if counters["total"] == 0 else counters["ok"] / counters["total"]
    status = "Indisponible" if counters["ok"] == 0 else ("OK" if rate >= 0.95 else "Instable")
    return ServerResult(provider.id, provider.name, provider.variant, provider.filtering, address,
                        summarize(cold), summarize(warm), counters["total"], counters["failed"],
                        icmp_ms, status, last_error if counters["failed"] else None)


def run_benchmark(servers: list[tuple[DnsProvider, str]], cfg: BenchmarkConfig,
                  on_result: Callable[[ServerResult, int, int], None] | None = None,
                  cancel: threading.Event | None = None) -> list[ServerResult]:
    results: list[ServerResult] = []
    total = len(servers)
    workers = max(1, min(cfg.parallel, MAX_PARALLEL))
    if workers == 1:
        for i, (prov, addr) in enumerate(servers, 1):
            if cancel and cancel.is_set():
                break
            res = measure_server(prov, addr, cfg, cancel)
            results.append(res)
            if on_result:
                on_result(res, i, total)
        return results
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(measure_server, p, a, cfg, cancel) for p, a in servers]
        for i, fut in enumerate(as_completed(futures), 1):
            res = fut.result()
            results.append(res)
            if on_result:
                on_result(res, i, total)
    return results


def rank(results: list[ServerResult]) -> dict[str, ServerResult | None]:
    """Le plus rapide (médiane chaude), le plus stable (écart-type chaud), le plus fiable (réussite)."""
    ok = [r for r in results if r.status == "OK" and r.warm.median is not None]
    stable_pool = [r for r in ok if r.warm.count >= 3]
    with_data = [r for r in results if r.total > 0]
    return {
        "fastest": min(ok, key=lambda r: r.warm.median, default=None),
        "stable": min(stable_pool, key=lambda r: (r.warm.stdev, r.warm.median), default=None),
        "reliable": max(with_data, key=lambda r: (r.success_rate, -(r.warm.median or 1e9)), default=None),
    }


def new_run_record(results: list[ServerResult], interface: str = "") -> dict:
    best = rank(results)
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "interface": interface,
        "best": {k: (f"{v.provider} {v.variant} ({v.address})" if v else None) for k, v in best.items()},
        "results": [r.to_dict() for r in results],
    }
