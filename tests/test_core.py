import tempfile
import unittest
from pathlib import Path

from nexus.core.backup import BackupManager
from nexus.core.config import Config
from nexus.dns.stats import summarize


class CoreTests(unittest.TestCase):
    def test_config_defaults_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            c = Config(p)
            self.assertEqual(c.get("language"), "fr")
            c.set("dns.timeout_s", 3.5)
            c2 = Config(p)
            self.assertEqual(c2.get("dns.timeout_s"), 3.5)
            self.assertEqual(c2.get("dns.warm_repetitions"), 3)  # défaut conservé

    def test_backup_record_and_restore_flow(self):
        with tempfile.TemporaryDirectory() as d:
            b = BackupManager(Path(d) / "b.json")
            eid = b.record("dns", "Wi-Fi", "test", before={"dhcp": True}, after={"v4": ["1.1.1.1"]})
            last = b.last_restorable("dns", "Wi-Fi")
            self.assertEqual(last["id"], eid)
            self.assertEqual(last["before"], {"dhcp": True})
            b.update(eid, status="restored")
            self.assertIsNone(b.last_restorable("dns", "Wi-Fi"))
            self.assertEqual(len(b.entries()), 1)

    def test_backup_ignores_corrupted_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.json"
            p.write_text("{pas du json", encoding="utf-8")
            self.assertEqual(BackupManager(p).entries(), [])

    def test_stats(self):
        s = summarize([10, 20, 30, None])
        self.assertEqual((s.count, s.mean, s.median, s.minimum, s.maximum), (3, 20, 20, 10, 30))
        self.assertEqual(summarize([]).median, None)
        self.assertEqual(summarize([5]).stdev, 0.0)


if __name__ == "__main__":
    unittest.main()
