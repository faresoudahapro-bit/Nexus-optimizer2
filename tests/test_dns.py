import json
import socket
import struct
import threading
import unittest

from nexus.dns import benchmark, icmp, resolver
from nexus.dns.history import results_to_csv
from nexus.dns.providers import BUILTIN_PROVIDERS, ProviderCatalog, validate_ip
from nexus.dns.windows_dns import DnsError, parse_adapters, validate_servers


class FakeDnsServer:
    """Petit serveur DNS UDP local pour tester le client sans réseau."""

    def __init__(self, mode="ok"):
        self.mode = mode
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.2)
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                return
            if self.mode == "silent":
                continue
            qid = data[:2]
            if self.mode == "nxdomain":
                flags, an = 0x8183, 0
            elif self.mode == "servfail":
                flags, an = 0x8182, 0
            else:
                flags, an = 0x8180, 1
            resp = qid + struct.pack("!HHHHH", flags, 1, an, 0, 0) + data[12:]
            if an:
                resp += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([1, 2, 3, 4])
            self.sock.sendto(resp, addr)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self.thread.join(1)
        self.sock.close()


class ResolverTests(unittest.TestCase):
    def test_build_and_parse(self):
        qid, pkt = resolver.build_query("google.com", qid=0x1234)
        self.assertEqual(qid, 0x1234)
        self.assertEqual(pkt[:2], b"\x12\x34")
        self.assertIn(b"\x06google\x03com\x00", pkt)
        resp = pkt[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)
        self.assertEqual(resolver.parse_response(resp, 0x1234), (0, 1, False))
        with self.assertRaises(ValueError):
            resolver.parse_response(resp, 0x9999)

    def test_invalid_domain(self):
        with self.assertRaises(ValueError):
            resolver.build_query("a" * 70 + ".com")

    def test_query_ok(self):
        with FakeDnsServer("ok") as s:
            r = resolver.query("127.0.0.1", "google.com", 1.0, port=s.port)
            self.assertTrue(r.ok)
            self.assertGreater(r.rtt_ms, 0)

    def test_query_timeout(self):
        with FakeDnsServer("silent") as s:
            r = resolver.query("127.0.0.1", "google.com", 0.3, port=s.port)
            self.assertFalse(r.ok)
            self.assertIsNone(r.rtt_ms)

    def test_nxdomain_handling(self):
        with FakeDnsServer("nxdomain") as s:
            self.assertFalse(resolver.query("127.0.0.1", "a.com", 1, port=s.port).ok)
            self.assertTrue(resolver.query("127.0.0.1", "a.com", 1, port=s.port, expect_answer=False).ok)

    def test_servfail_is_failure(self):
        with FakeDnsServer("servfail") as s:
            self.assertFalse(resolver.query("127.0.0.1", "a.com", 1, port=s.port, expect_answer=False).ok)


class BenchmarkTests(unittest.TestCase):
    prov = BUILTIN_PROVIDERS[0]

    def cfg(self, port, **kw):
        return benchmark.BenchmarkConfig(domains=["google.com", "github.com"], warm_repetitions=2,
                                         timeout=0.3, port=port, **kw)

    def test_measure_ok_server(self):
        with FakeDnsServer("ok") as s:
            # sonde froide : réponse positive acceptée aussi (rcode 0)
            r = benchmark.measure_server(self.prov, "127.0.0.1", self.cfg(s.port))
        self.assertEqual(r.status, "OK")
        self.assertEqual(r.failed, 0)
        self.assertEqual(r.warm.count, 4)       # 2 domaines x 2 répétitions
        self.assertEqual(r.cold.count, 2)
        self.assertEqual(r.total, 2 * (1 + 1 + 2))  # froid + amorçage + chaud
        self.assertEqual(r.success_rate, 1.0)

    def test_dead_server_aborts_early_and_reports_unavailable(self):
        with FakeDnsServer("silent") as s:
            r = benchmark.measure_server(self.prov, "127.0.0.1", self.cfg(s.port))
        self.assertEqual(r.status, "Indisponible")
        self.assertEqual(r.total, 3)  # arrêt anticipé après 3 échecs
        self.assertEqual(r.success_rate, 0.0)
        self.assertIsNone(r.warm.median)

    def test_run_sequential_and_parallel_and_rank(self):
        with FakeDnsServer("ok") as good, FakeDnsServer("silent") as bad:
            for par in (1, 3):
                cfg = self.cfg(good.port, parallel=par)
                got = []
                res = benchmark.run_benchmark(
                    [(self.prov, "127.0.0.1")], cfg, on_result=lambda r, i, t: got.append((i, t)))
                self.assertEqual(got, [(1, 1)])
                best = benchmark.rank(res)
                self.assertIs(best["fastest"], res[0])
            dead = benchmark.measure_server(self.prov, "127.0.0.1", self.cfg(bad.port))
        best = benchmark.rank([dead])
        self.assertIsNone(best["fastest"])  # pas de résultat inventé

    def test_cancel(self):
        ev = threading.Event()
        ev.set()
        res = benchmark.run_benchmark([(self.prov, "127.0.0.1")], self.cfg(1), cancel=ev)
        self.assertEqual(res, [])

    def test_csv_export(self):
        with FakeDnsServer("ok") as s:
            r = benchmark.measure_server(self.prov, "127.0.0.1", self.cfg(s.port))
        csv_text = results_to_csv([r.to_dict()])
        self.assertIn("provider;variant", csv_text)
        self.assertIn("Cloudflare", csv_text)
        json.dumps(benchmark.new_run_record([r]))  # sérialisable


class ProviderTests(unittest.TestCase):
    def test_catalog_integrity(self):
        ids = [p.id for p in BUILTIN_PROVIDERS]
        self.assertEqual(len(ids), len(set(ids)))
        addrs = [a for p in BUILTIN_PROVIDERS for a in p.addresses(True)]
        self.assertEqual(len(addrs), len(set(addrs)), "adresse en double dans le catalogue")
        for a in addrs:
            validate_ip(a)

    def test_all_requested_addresses_present(self):
        wanted = """1.1.1.1 1.0.0.1 8.8.8.8 8.8.4.4 9.9.9.9 149.112.112.112 9.9.9.10 149.112.112.10
        208.67.222.222 208.67.220.220 94.140.14.14 94.140.15.15 185.228.168.9 185.228.169.9
        185.228.168.10 185.228.169.10 8.26.56.26 8.20.247.20 185.222.222.222 45.11.45.11
        194.242.2.2 194.242.2.3 76.76.2.0 76.76.10.0 76.76.19.19 76.223.122.150 64.6.64.6
        64.6.65.6 86.54.11.1 86.54.11.201""".split()
        have = {a for p in BUILTIN_PROVIDERS for a in p.ipv4}
        self.assertEqual(set(wanted) - have, set())

    def test_no_mixed_filtering_inside_a_provider_entry(self):
        for p in BUILTIN_PROVIDERS:
            self.assertIn(p.filtering, ("none", "malware", "ads", "adult", "family", "variable"))

    def test_disable_provider(self):
        cat = ProviderCatalog(disabled=["google"])
        self.assertNotIn("google", [p.id for p in cat.enabled()])
        self.assertIn("google", [p.id for p in cat.all()])

    def test_validate_ip_rejects_garbage(self):
        for bad in ("0.0.0.0", "127.0.0.1", "224.0.0.1", "8.8.8.8; calc", "abc", ""):
            with self.assertRaises(ValueError):
                validate_ip(bad)


class WindowsDnsParsingTests(unittest.TestCase):
    def test_parse_dhcp_and_static(self):
        js = json.dumps([
            {"Name": "Wi-Fi", "Index": 12, "Guid": "{A}", "Description": "Intel", "Media": "Native 802.11",
             "D4": ["192.168.1.1"], "D6": [], "S4": "", "S6": ""},
            {"Name": "Ethernet", "Index": 5, "Guid": "{B}", "Description": "Realtek", "Media": "802.3",
             "D4": "1.1.1.1", "D6": ["2606:4700:4700::1111"], "S4": "1.1.1.1,1.0.0.1", "S6": "2606:4700:4700::1111"},
        ])
        wifi, eth = parse_adapters(js)
        self.assertTrue(wifi.v4_dhcp)
        self.assertEqual(wifi.kind, "Wi-Fi")
        self.assertFalse(eth.v4_dhcp)
        self.assertEqual(eth.v4, ["1.1.1.1"])
        self.assertEqual(eth.kind, "Ethernet")
        self.assertEqual(type(wifi).from_dict(wifi.to_dict()), wifi)

    def test_parse_single_object_and_empty(self):
        one = json.dumps({"Name": "X", "Index": 1, "Media": "", "D4": [], "D6": [], "S4": "", "S6": ""})
        self.assertEqual(len(parse_adapters(one)), 1)
        self.assertEqual(parse_adapters(""), [])

    def test_validate_servers(self):
        self.assertEqual(validate_servers(["1.1.1.1"]), ["1.1.1.1"])
        with self.assertRaises(DnsError):
            validate_servers(["1.1.1.1 & calc.exe"])


class IcmpParsingTests(unittest.TestCase):
    def test_windows_fr_and_en(self):
        self.assertEqual(icmp.parse_ping_output("Minimum = 10ms, Maximum = 14ms, Moyenne = 12ms"), 12.0)
        self.assertEqual(icmp.parse_ping_output("Minimum = 10ms, Maximum = 14ms, Average = 13ms"), 13.0)

    def test_linux_and_none(self):
        self.assertEqual(icmp.parse_ping_output("rtt min/avg/max/mdev = 9.1/11.5/14.0/1.2 ms"), 11.5)
        self.assertIsNone(icmp.parse_ping_output("Délai d'attente de la demande dépassé."))


if __name__ == "__main__":
    unittest.main()
