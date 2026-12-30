"""Run under PdMData in its own environment. Export only observations, never labels."""

import argparse
import hashlib
import json
import os
import platform
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pdmdata
from pdmdata.datasets.oyicd import inventory
from pdmdata.datasets.scania_x import load
from pdmdata.io import find_raw_file


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def hydsys(dest, raw):
    raw["PS6.txt"] = digest(find_raw_file("hydsys", "PS6.txt"))
    a = pdmdata.load("hydsys", sensor="PS6").to_numpy()
    if a.shape != (2205, 6000) or not np.isfinite(a).all():
        raise ValueError("Expected 2205 complete PS6 cycles")
    np.save(dest / "hydsys.npy", a, allow_pickle=False)


def metropt2(dest, raw):
    cols = ["TP3", "Motor_current", "Oil_temperature"]
    raw["MetroPT2.csv"] = digest(find_raw_file("metropt2", "MetroPT2.csv"))
    frame = pdmdata.load("metropt2").select("timestamp", *cols).collect()
    t = frame["timestamp"].to_numpy().astype("datetime64[us]").astype("int64")
    x = frame.select(cols).to_numpy()
    if not (np.diff(t) > 0).all() or not np.isfinite(x).all():
        raise ValueError("Expected increasing timestamps and finite readings")
    np.savez(dest / "metro.npz", t=t, x=x, columns=np.array(cols))


def oyicd(dest, raw):
    cols = [
        "pSvolFilm::CTRL_Position_controller::Actual_speed",
        "pCut::CTRL_Position_controller::Lag_error",
    ]
    inv = inventory().sort("filename")
    ids = inv["filename"].to_list()
    if len(set(ids)) != 519 or len(ids) != 519:
        raise ValueError("Expected 519 unique recordings")
    values = []
    for unit, path in zip(ids, inv["path"], strict=True):
        raw[unit] = digest(path)
        a = pdmdata.load("oyicd", recording=unit).select(cols).to_numpy()
        if a.shape != (2048, 2) or not np.isfinite(a).all():
            raise ValueError(f"Incomplete recording: {unit}")
        values.append(a)
    np.savez(dest / "oyicd.npz", x=np.stack(values), ids=np.array(ids), columns=np.array(cols))


def scania_x(dest, raw):
    bins = {"167": 10, "272": 10, "291": 11, "158": 10, "459": 20, "397": 36}
    cols = ["vehicle_id", "time_step"] + [
        f"{feature}_{j}" for feature, n in bins.items() for j in range(n)
    ]
    expected = {
        p["filename"]: p["checksum"].split(":")[-1]
        for p in pdmdata.load_metadata("scania_x")["download"]["files"]
    }
    for split in ("train", "validation", "test"):
        for suffix in ("operational_readouts", "specifications"):
            name = f"{split}_{suffix}.csv"
            raw[name] = digest(find_raw_file("scania_x", name))
            if raw[name] != expected[name]:
                raise ValueError(f"Scania provider checksum mismatch: {name}")
        ids = load(split, table="specifications")["vehicle_id"].to_numpy()
        table = load(split, columns=cols).collect().sort("vehicle_id", "time_step")
        if len(set(ids)) != len(ids) or set(table["vehicle_id"].unique()) != set(ids):
            raise ValueError(f"Unexpected vehicle IDs: {split}")
        table.write_parquet(dest / f"{split}.parquet", compression="zstd")
        del table


EXPORTERS = {"hydsys": hydsys, "oyicd": oyicd, "metropt2": metropt2, "scania_x": scania_x}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--sources", nargs="+", choices=EXPORTERS, default=list(EXPORTERS))
    args = parser.parse_args()
    args.data.mkdir(exist_ok=True, parents=True)
    for name in args.sources:
        out = args.data / name
        if out.exists():
            raise FileExistsError(
                f"{out} exists. Choose an empty location or specify missing --sources."
            )
        print("Exporting", name, flush=True)
        with tempfile.TemporaryDirectory(dir=args.data) as temp:
            folder = Path(temp) / name
            folder.mkdir()
            raw = {}
            EXPORTERS[name](folder, raw)
            manifest = dict(
                source=name,
                raw=raw,
                utc=datetime.now(timezone.utc).isoformat(),
                python=platform.python_version(),
                packages={n: version(n) for n in ("pdmdata", "numpy", "polars")},
                exporter=digest(__file__),
                files={p.name: digest(p) for p in folder.iterdir()},
            )
            (folder / "manifest.json").write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n"
            )
            os.rename(folder, out)


if __name__ == "__main__":
    main()
