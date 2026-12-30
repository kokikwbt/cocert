"""Bind each portable, in-memory certificate to the exact query before storage."""

import json
from hashlib import sha256

from cocert.io import key
from cocert.verification import verify

from .common import EPS


def bind(q, epsilon=EPS):
    data = json.dumps([q, None, epsilon], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def portable(q, answer):
    val = answer["proof"]
    payload = None if val is None else {k: v for k, v in val.items() if k not in q}
    return dict(
        dataset=q["dataset"],
        query_id=str(q["query_id"]),
        status=answer["status"],
        input_sha256=bind(q),
        proof=payload,
    )


def check(q, item, epsilon=EPS):
    if item["status"] not in ("positive", "negative", "undecided"):
        raise ValueError("Invalid status")
    assert item["input_sha256"] == bind(q, epsilon), "Wrong input digest"
    assert key(item) == key(q)
    if item["status"] == "undecided":
        assert item["proof"] is None
        return
    assert not set(q).intersection(item["proof"])
    if verify(dict(q, **item["proof"]), q, epsilon=epsilon) != (item["status"] == "positive"):
        raise ValueError("Status/proof mismatch")
