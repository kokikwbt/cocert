"""Download time-by-category counts from the official public APIs."""

import argparse
import gzip
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CHICAGO = "https://data.cityofchicago.org/resource/ijzp-q8t2.json"
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_r_mwk_05"
COUNTRIES = ("ES", "FR", "DE")
DISTRICTS = tuple(f"{i:03d}" for i in range(1, 26) if i not in {13, 21, 23})
ROW_LIMIT = 50000


def chicago_params(start, end):
    fields = "date_trunc_ymd(date),district,primary_type"
    districts = ",".join(f"'{code}'" for code in DISTRICTS)
    return {
        "$select": f"{fields}, count(*) as n",
        "$where": (
            f"date >= '{start}T00:00:00' AND date < '{end}T00:00:00' AND district in ({districts})"
        ),
        "$group": fields,
        "$order": fields,
        "$limit": ROW_LIMIT,
    }


def jobs():
    for year in range(2015, 2018):
        for month in range(1, 13):
            start = date(year, month, 1)
            end = date(year + (month == 12), month % 12 + 1, 1)
            yield f"chicago-{start:%Y-%m}.json", CHICAGO, chicago_params(start, end)
    for country in COUNTRIES:
        yield (
            f"eurostat-{country}.json",
            EUROSTAT,
            {
                "geo": country,
                "sex": "T",
                "unit": "NR",
                "lang": "en",
                "sinceTimePeriod": "2019-W01",
                "untilTimePeriod": "2025-W52",
            },
        )


def download(output, job, use_curl=False):
    name, endpoint, params = job
    url = endpoint + "?" + urlencode(params)
    path = output / name
    base = {"file": name, "url": url}
    if path.exists():
        return metadata(base, path.read_bytes(), "cached")
    if use_curl:
        raw = subprocess.run(
            [
                "curl",
                "--disable",
                "--fail",
                "--show-error",
                "--silent",
                "--retry",
                "3",
                "--max-time",
                "60",
                "--max-filesize",
                "12000000",
                url,
            ],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
        info = metadata(base, raw, "curl")
        path.with_suffix(".tmp").write_bytes(raw)
        path.with_suffix(".tmp").replace(path)
        return info
    request = Request(url, headers={"User-Agent": "CoCert research reproducibility/1.0"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read(12_000_001)
                if len(raw) > 12_000_000:
                    raise ValueError(f"Unexpected response size: {name}")
                info = metadata(base, raw, response.status)
            path.with_suffix(".tmp").write_bytes(raw)
            path.with_suffix(".tmp").replace(path)
            return info
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise AssertionError("Unreachable download state")


def metadata(base, raw, status):
    parsed = json.loads(raw)
    if base["file"].startswith("chicago"):
        assert isinstance(parsed, list) and 0 < len(parsed) < ROW_LIMIT, base["file"]
        rows = len(parsed)
    else:
        assert parsed["class"] == "dataset" and parsed["value"], base["file"]
        rows = len(parsed["value"])
    return dict(base, status=status, bytes=len(raw), cells=rows, sha256=sha256(raw).hexdigest())


def unpack_snapshot(output):
    """Restore dated provider counts before any window construction or evaluation."""
    bundle = Path(__file__).with_name("calendar-counts.json.gz")
    if any(output.iterdir()):
        raise FileExistsError("Use an empty directory for the paper snapshot")
    with gzip.open(bundle, "rt", encoding="utf-8") as stream:
        archive = json.load(stream)
    records = []
    for name, endpoint, params in jobs():
        obj = archive["counts"][name]
        if name.startswith("chicago"):
            obj = [
                dict(date_trunc_ymd_date=day, district=unit, primary_type=category, n=str(n))
                for day, unit, category, n in obj
            ]
        raw = json.dumps(obj, separators=(",", ":")).encode()
        entry = metadata(
            dict(file=name, url=endpoint + "?" + urlencode(params)), raw, "paper_snapshot"
        )
        entry["provider_sha256"] = archive["sha256"][name]
        (output / name).write_bytes(raw)
        records.append(entry)
    manifest = {
        "utc": archive["retrieved"],
        "sources": records,
        "archive_sha256": sha256(bundle.read_bytes()).hexdigest(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--snapshot",
        action="store_true",
        help="Use the dated daily and weekly counts shipped with the source",
    )
    mode.add_argument(
        "--curl", action="store_true", help="Use the system curl and its TLS trust store"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.snapshot:
        return unpack_snapshot(args.output)
    if (args.output / "manifest.json").exists():
        raise FileExistsError("Snapshot already recorded. Use a fresh directory for new downloads.")
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = []
        for record in pool.map(lambda job: download(args.output, job, args.curl), jobs()):
            records.append(record)
            print(record["file"], record["status"], record["cells"], flush=True)
    manifest = {"utc": datetime.now(timezone.utc).isoformat(), "sources": records}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
