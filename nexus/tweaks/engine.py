"""Lecture / application / restauration des réglages, avec sauvegarde AVANT chaque modification.

Même philosophie que le DNS : instantané avant, vérification par relecture après, restauration exacte
(y compris « valeur absente » → la valeur est supprimée, pas remplacée par une valeur arbitraire).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from ..core.backup import BackupManager
from .catalog import BY_ID, Tweak
from .registry import RegistryBackend, RegistryError

log = logging.getLogger("nexus.tweaks")
CATEGORY = "personnalisation"


class TweakError(RuntimeError):
    pass


@dataclass
class TweakState:
    state: str  # "on" | "off" | "mixed"
    values: list[dict]


def _snapshot(tweak: Tweak, reg: RegistryBackend) -> dict:
    """Valeurs brutes (None = absente) : c'est ce qui permet une restauration exacte."""
    return {"tweak": tweak.id,
            "values": [{"hive": v.hive, "path": v.path, "name": v.name, "value": reg.read(v.hive, v.path, v.name)}
                       for v in tweak.values]}


def read_state(tweak: Tweak, reg: RegistryBackend) -> TweakState:
    snap = _snapshot(tweak, reg)
    effective = [(v.default if item["value"] is None else item["value"]) for v, item in zip(tweak.values, snap["values"])]
    if all(e == v.on for e, v in zip(effective, tweak.values)):
        state = "on"
    elif all(e == v.off for e, v in zip(effective, tweak.values)):
        state = "off"
    else:
        state = "mixed"
    return TweakState(state, snap["values"])


def _write_values(items: list[dict], reg: RegistryBackend) -> None:
    for it in items:
        if it["value"] is None:
            reg.delete(it["hive"], it["path"], it["name"])
        else:
            reg.write(it["hive"], it["path"], it["name"], int(it["value"]))


def _notify(tweak: Tweak | None, reg: RegistryBackend) -> None:
    if tweak and tweak.notify:
        try:
            reg.notify_change(tweak.notify)
        except Exception:  # noqa: BLE001 - la diffusion est un confort, pas une condition de réussite
            log.warning("Diffusion WM_SETTINGCHANGE impossible", exc_info=True)


def apply(tweak: Tweak, enable: bool, reg: RegistryBackend, backup: BackupManager) -> dict:
    before = _snapshot(tweak, reg)
    target = {"tweak": tweak.id,
              "values": [{"hive": v.hive, "path": v.path, "name": v.name, "value": v.on if enable else v.off}
                         for v in tweak.values]}
    label = f"{tweak.title} : {'activé' if enable else 'désactivé'}"
    entry = backup.record(CATEGORY, tweak.id, label, before=before, after=target)
    log.info("Application du réglage %s (%s)", tweak.id, "on" if enable else "off")
    try:
        _write_values(target["values"], reg)
    except RegistryError as exc:
        try:
            _write_values(before["values"], reg)  # retour arrière : on ne laisse pas un état à moitié appliqué
        except RegistryError:
            log.exception("Retour arrière incomplet pour %s", tweak.id)
        backup.update(entry, status="failed", error=str(exc))
        raise TweakError(f"Windows a refusé la modification : {exc}") from exc
    after = _snapshot(tweak, reg)
    mismatches = [a["name"] for a, t in zip(after["values"], target["values"]) if a["value"] != t["value"]]
    success = not mismatches
    backup.update(entry, verification={"success": success, "mismatches": mismatches})
    if not success:
        backup.update(entry, status="failed", error="Valeurs relues différentes de celles écrites")
        raise TweakError("Les valeurs relues ne correspondent pas : " + ", ".join(mismatches))
    _notify(tweak, reg)
    return {"success": True, "state": read_state(tweak, reg).state}


def restore(snapshot: dict, reg: RegistryBackend, backup: BackupManager, source_entry: str | None = None) -> dict:
    """Remet exactement les valeurs d'avant (une valeur qui n'existait pas est supprimée)."""
    tweak = BY_ID.get(snapshot.get("tweak", ""))
    items = snapshot.get("values", [])
    if not items:
        raise TweakError("Sauvegarde vide : rien à restaurer.")
    current = {"tweak": snapshot.get("tweak"),
               "values": [{**it, "value": reg.read(it["hive"], it["path"], it["name"])} for it in items]}
    rec = backup.record(CATEGORY, snapshot.get("tweak", "?"), "Restauration d'un réglage de personnalisation",
                        before=current, after=snapshot, status="restoration")
    try:
        _write_values(items, reg)
    except RegistryError as exc:
        backup.update(rec, status="failed", error=str(exc))
        raise TweakError(f"Échec de la restauration : {exc}") from exc
    if source_entry:
        backup.update(source_entry, status="restored")
    _notify(tweak, reg)
    return {"success": True}
