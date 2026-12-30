"""Build fixed retrospective queries and withheld daily references."""

import json
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256

import numpy as np
from download_calendar import DISTRICTS, jobs

CHICAGO_ORIGIN = date(2015, 1, 5)


def cuts(years, days):
    return [date(y, m, d) for y in years for m in range(1, 13) for d in days]


def read_sources(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    expected = {name for name, _, _ in jobs()}
    assert len(manifest["sources"]) == len(expected)
    files = {}
    for entry in manifest["sources"]:
        name = entry["file"]
        raw = (folder / name).read_bytes()
        assert sha256(raw).hexdigest() == entry["sha256"], name
        files[name] = json.loads(raw)
    assert set(files) == expected
    return files, manifest


def chicago_counts(files):
    counts = Counter()
    for name, records in files.items():
        if not name.startswith("chicago-"):
            continue
        for row in records:
            when = date.fromisoformat(row["date_trunc_ymd_date"][:10])
            category = row.get("primary_type") or "UNSPECIFIED"
            district = row["district"]
            n = int(row["n"])
            key = district, when, category
            assert district in DISTRICTS and when.strftime("%Y-%m") == name[8:15]
            assert n > 0 and key not in counts, key
            counts[key] = n
    bins = sorted({category for _, _, category in counts})
    start, stop = date(2015, 1, 1), date(2018, 1, 1)
    unit_index = {district: j for j, district in enumerate(DISTRICTS)}
    bin_index = {name: j for j, name in enumerate(bins)}
    values = np.zeros((len(DISTRICTS), (stop - start).days, len(bins)), dtype=np.int64)
    for (district, when, kind), n in counts.items():
        values[unit_index[district], (when - start).days, bin_index[kind]] = n
    assert int(values.sum()) == sum(counts.values())
    return start, bins, values, len(counts)


def eurostat_counts(data, country):
    axes = ["freq", "age", "sex", "unit", "geo", "time"]
    dimensions = data["dimension"]
    assert data["id"] == axes
    for axis, value in [("freq", "W"), ("sex", "T"), ("unit", "NR"), ("geo", country)]:
        assert dimensions[axis]["category"]["index"] == {value: 0}
    weeks = dimensions["time"]["category"]["index"]
    ages = dimensions["age"]["category"]["index"]
    bins = sorted(set(ages) - {"TOTAL"}, key=ages.__getitem__)
    assert {"Y_LT5", "Y_GE90", "UNK"} <= set(bins) and len(bins) == 20
    values = data["value"]
    flags = data.get("status", {})
    start, stop = date.fromisocalendar(2019, 1, 1), date.fromisocalendar(2026, 1, 1)
    hist = np.zeros(((stop - start).days // 7, len(bins)), dtype=np.int64)
    invalid = set()
    flag_types = Counter()
    for t in range(len(hist)):
        iso = (start + timedelta(weeks=t)).isocalendar()
        week = f"{iso.year}-W{iso.week:02d}"
        if week not in weeks:
            invalid.add(t)
            continue
        keys = {age: str(ages[age] * len(weeks) + weeks[week]) for age in ages}
        flag_types.update(flags[key] for key in keys.values() if key in flags)
        row = {age: values.get(key) for age, key in keys.items()}
        if any(type(n) is not int or n < 0 for n in row.values()):
            invalid.add(t)
        elif sum(row[key] for key in bins) != row["TOTAL"]:
            invalid.add(t)
        else:
            hist[t] = [row[key] for key in bins]
    audit = dict(
        weeks=len(hist),
        invalid_weeks=len(invalid),
        flags=dict(flag_types),
        supplied_cells=len(values),
        verified_week_totals=len(hist) - len(invalid),
    )
    return start, bins, hist, invalid, audit


def bracket(index, spacing):
    left = index // spacing * spacing
    return left, left + spacing if left < index else left


def prefix(counts):
    return np.concatenate([np.zeros((1, counts.shape[1]), dtype=np.int64), counts.cumsum(axis=0)])
