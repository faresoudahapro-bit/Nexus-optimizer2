import tempfile
import unittest
from pathlib import Path

from nexus.core import power
from nexus.core.backup import BackupManager
from nexus.core.config import Config
from nexus.tweaks import engine
from nexus.tweaks.catalog import BY_ID, TWEAKS
from nexus.tweaks.registry import RegistryError


class FakeRegistry:
    """Faux registre en mémoire."""

    def __init__(self, initial=None, refuse_write=False, ignore_write=False):
        self.data = dict(initial or {})
        self.refuse_write, self.ignore_write = refuse_write, ignore_write
        self.notified = []

    def read(self, hive, path, name):
        return self.data.get((hive, path, name))

    def write(self, hive, path, name, value):
        if self.refuse_write:
            raise RegistryError("accès refusé")
        if not self.ignore_write:
            self.data[(hive, path, name)] = value

    def delete(self, hive, path, name):
        self.data.pop((hive, path, name), None)

    def notify_change(self, topic):
        self.notified.append(topic)


def key(tweak, i=0):
    v = tweak.values[i]
    return (v.hive, v.path, v.name)


class TweakTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.backup = BackupManager(Path(self._tmp.name) / "b.json")

    def test_catalog_is_consistent(self):
        ids = [t.id for t in TWEAKS]
        self.assertEqual(len(ids), len(set(ids)))
        for t in TWEAKS:
            self.assertTrue(t.values, t.id)
            for v in t.values:
                self.assertEqual(v.hive, "HKCU")  # aucun droit administrateur requis
                self.assertNotEqual(v.on, v.off)
                self.assertIn(v.default, (v.on, v.off))

    def test_absent_values_use_windows_defaults(self):
        reg = FakeRegistry()
        self.assertEqual(engine.read_state(BY_ID["dark_mode"], reg).state, "off")      # clair par défaut
        self.assertEqual(engine.read_state(BY_ID["transparency"], reg).state, "on")    # transparence par défaut
        self.assertEqual(engine.read_state(BY_ID["hidden_files"], reg).state, "off")

    def test_dark_mode_enable_disable(self):
        t, reg = BY_ID["dark_mode"], FakeRegistry()
        res = engine.apply(t, True, reg, self.backup)
        self.assertTrue(res["success"])
        self.assertEqual(res["state"], "on")
        self.assertEqual(reg.data[key(t, 0)], 0)
        self.assertEqual(reg.data[key(t, 1)], 0)
        self.assertEqual(reg.notified, ["ImmersiveColorSet"])
        engine.apply(t, False, reg, self.backup)
        self.assertEqual(engine.read_state(t, reg).state, "off")
        self.assertEqual(reg.data[key(t, 0)], 1)

    def test_mixed_state_is_reported(self):
        t = BY_ID["dark_mode"]
        reg = FakeRegistry({key(t, 0): 0, key(t, 1): 1})
        self.assertEqual(engine.read_state(t, reg).state, "mixed")

    def test_backup_records_before_and_restore_is_exact(self):
        t, reg = BY_ID["dark_mode"], FakeRegistry({key(BY_ID["dark_mode"], 0): 1})  # 2e valeur absente
        engine.apply(t, True, reg, self.backup)
        entry = self.backup.last_restorable(engine.CATEGORY, t.id)
        self.assertEqual([v["value"] for v in entry["before"]["values"]], [1, None])
        engine.restore(entry["before"], reg, self.backup, entry["id"])
        self.assertEqual(reg.data[key(t, 0)], 1)
        self.assertNotIn(key(t, 1), reg.data)  # la valeur qui n'existait pas est supprimée
        self.assertEqual(self.backup.get(entry["id"])["status"], "restored")
        self.assertIsNone(self.backup.last_restorable(engine.CATEGORY, t.id))

    def test_refused_write_rolls_back_and_is_logged(self):
        t = BY_ID["file_extensions"]
        reg = FakeRegistry({key(t): 1}, refuse_write=True)
        with self.assertRaises(engine.TweakError):
            engine.apply(t, True, reg, self.backup)
        self.assertEqual(reg.data[key(t)], 1)
        self.assertEqual(self.backup.entries()[0]["status"], "failed")

    def test_silent_failure_is_detected_by_readback(self):
        t, reg = BY_ID["transparency"], FakeRegistry(ignore_write=True)
        with self.assertRaises(engine.TweakError):
            engine.apply(t, False, reg, self.backup)
        self.assertEqual(self.backup.entries()[0]["status"], "failed")

    def test_empty_snapshot_refused(self):
        with self.assertRaises(engine.TweakError):
            engine.restore({"tweak": "dark_mode", "values": []}, FakeRegistry(), self.backup)


class PowerAndConfigTests(unittest.TestCase):
        def test_low_footprint_never_raises(self):
        import sys
        result = power.set_low_footprint(True)
        self.assertIsInstance(result, bool)
        if sys.platform != "win32":
            self.assertFalse(result)  # sans effet hors Windows
        power.set_low_footprint(False)  # remet la priorité normale pour la suite des tests

    def test_eco_mode_disables_animations_and_slows_refresh(self):
        with tempfile.TemporaryDirectory() as d:
            c = Config(Path(d) / "c.json")
            self.assertTrue(c.get("eco_mode"))
            self.assertFalse(c.animations_on())
            c.set("refresh_interval_ms", 500)
            self.assertEqual(c.refresh_ms(), 2000)
            c.set("eco_mode", False)
            self.assertTrue(c.animations_on())
            self.assertEqual(c.refresh_ms(), 500)


if __name__ == "__main__":
    unittest.main()
