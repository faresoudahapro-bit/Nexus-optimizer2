"""Client DNS minimal (RFC 1035) : vraies requêtes UDP, repli TCP si la réponse est tronquée.

Mesure le temps de résolution réel (ce n'est PAS un ping ICMP).
"""
from __future__ import annotations

import ipaddress
import random
import socket
import struct
import time
from dataclasses import dataclass

QTYPE_A = 1
QTYPE_AAAA = 28


@dataclass
class QueryResult:
    ok: bool
    rtt_ms: float | None = None
    rcode: int | None = None
    answers: int = 0
    protocol: str = "udp"
    error: str | None = None


def build_query(domain: str, qtype: int = QTYPE_A, qid: int | None = None) -> tuple[int, bytes]:
    qid = random.randint(0, 0xFFFF) if qid is None else qid
    labels = domain.rstrip(".").encode("idna").split(b".")
    if any(not l or len(l) > 63 for l in labels):
        raise ValueError(f"Nom de domaine invalide : {domain}")
    qname = b"".join(bytes([len(l)]) + l for l in labels) + b"\x00"
    header = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)  # RD=1
    return qid, header + qname + struct.pack("!HH", qtype, 1)


def parse_response(data: bytes, qid: int) -> tuple[int, int, bool]:
    """Retourne (rcode, nombre de réponses, tronqué)."""
    if len(data) < 12:
        raise ValueError("Réponse DNS trop courte")
    rid, flags, _qd, an, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
    if rid != qid:
        raise ValueError("Identifiant de réponse différent")
    if not flags & 0x8000:
        raise ValueError("Ce n'est pas une réponse DNS")
    return flags & 0x000F, an, bool(flags & 0x0200)


def _family(server: str) -> int:
    return socket.AF_INET6 if ipaddress.ip_address(server).version == 6 else socket.AF_INET


def _udp(server, port, packet, qid, timeout):
    t0 = time.perf_counter()
    with socket.socket(_family(server), socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.connect((server, port))
        s.send(packet)
        deadline = t0 + timeout
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise socket.timeout()
            s.settimeout(remaining)
            data = s.recv(4096)
            try:
                res = parse_response(data, qid)
            except ValueError:
                continue  # paquet parasite : on continue d'attendre
            return (time.perf_counter() - t0) * 1000, res


def _tcp(server, port, packet, qid, timeout):
    t0 = time.perf_counter()
    with socket.socket(_family(server), socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect((server, port))
        s.sendall(struct.pack("!H", len(packet)) + packet)

        def read(n):
            buf = b""
            while len(buf) < n:
                chunk = s.recv(n - len(buf))
                if not chunk:
                    raise ConnectionError("Connexion fermée par le serveur")
                buf += chunk
            return buf

        (length,) = struct.unpack("!H", read(2))
        data = read(length)
        res = parse_response(data, qid)
        return (time.perf_counter() - t0) * 1000, res


def query(server: str, domain: str, timeout: float = 2.0, protocol: str = "udp",
          port: int = 53, qtype: int = QTYPE_A, expect_answer: bool = True) -> QueryResult:
    """expect_answer=True : succès = NOERROR avec au moins une réponse.
    expect_answer=False (sonde « froide » sur nom inexistant) : NOERROR ou NXDOMAIN acceptés."""
    qid, packet = build_query(domain, qtype)
    proto = protocol
    try:
        if protocol == "tcp":
            rtt, (rcode, an, _tc) = _tcp(server, port, packet, qid, timeout)
        else:
            rtt, (rcode, an, tc) = _udp(server, port, packet, qid, timeout)
            if tc:  # réponse tronquée → TCP
                proto = "tcp"
                rtt, (rcode, an, _tc) = _tcp(server, port, packet, qid, timeout)
    except socket.timeout:
        return QueryResult(False, None, None, 0, proto, "Délai dépassé")
    except (OSError, ValueError) as exc:
        return QueryResult(False, None, None, 0, proto, str(exc))
    ok = (rcode == 0 and an > 0) if expect_answer else rcode in (0, 3)
    err = None if ok else f"Code de réponse {rcode}"
    return QueryResult(ok, rtt if ok else None, rcode, an, proto, err)
