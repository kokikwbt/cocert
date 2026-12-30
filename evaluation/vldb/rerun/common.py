"""Shared file formats. The fresh run has no dependency on published results."""

import hashlib
import json
import sqlite3
import zlib
from pathlib import Path

EPS = "1/10"
SOURCES = ("calendar", "hydsys", "oyicd", "metropt2", "scania_x")
SCENARIOS = (
    "Chicago Crimes",
    "Eurostat",
    "HydSys-PS6",
    "MetroPT2",
    "OYICD-FS",
    "OYICD-LE",
    "Scania",
)
SEED = 20261222


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def unpack(blob):
    return json.loads(zlib.decompress(blob))


def write(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text())


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def query(db, idx):
    (blob,) = db.execute("SELECT q FROM inputs WHERE id=?", (idx,)).fetchone()
    return dict(unpack(blob), query_id=idx)


def fingerprint(db):
    """Include request order, histograms, pair masks, known totals and fine references."""
    hashes = {}
    sql = """SELECT r.scenario,r.unit,r.feature,r.cut,r.total,r.fine,r.reference,g.mask,hex(i.sig)
           FROM requests r JOIN inputs i ON i.id=r.input_id JOIN geometry g ON g.id=r.id
           ORDER BY r.id"""
    for record in db.execute(sql):
        name = record[0]
        if name not in hashes:
            hashes[name] = hashlib.sha256()
        hashes[name].update(encode(record) + b"\n")
    return {k: v.hexdigest() for k, v in hashes.items()}


def plan(db, limit=None):
    import random

    sampled = []
    remainder = []
    groups = {}
    for sc in SCENARIOS:
        ids = [
            v for (v,) in db.execute("SELECT id FROM inputs WHERE scenario=? ORDER BY id", (sc,))
        ]
        if not ids:
            continue
        # Preserve the seed label used for the published stratified sample.
        selected = random.Random(f"e112:{SEED}:{sc}").sample(ids, min(len(ids), 128))
        groups[sc] = selected[:limit]
        sampled.extend(groups[sc])
        if limit is None:
            chosen = set(selected)
            remainder.extend(i for i in ids if i not in chosen)
    random.Random(SEED).shuffle(sampled)
    random.Random(SEED + 1).shuffle(remainder)
    return groups, sampled, remainder
