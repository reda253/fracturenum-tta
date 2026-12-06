"""Opening cost of a digital proximity centre, from real Moroccan projects.

Two scenarios, each a low-high range over its source projects:
- ``new``: a new building (construction and equipment),
- ``existing``: an existing building (youth house, commune office) that is only equipped.

Only the opening cost: staff, connection and upkeep each year are not included.
``python -m src.costs`` writes ``web/public/data/costs.json`` and nothing else.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src import config

SCENARIOS = ("new", "existing")


def costs_payload(path: Path = config.CENTRE_COSTS) -> dict:
    frame = pd.read_csv(path)
    unknown = set(frame["scenario"]) - set(SCENARIOS)
    if unknown:
        raise ValueError(f"unknown cost scenario(s): {sorted(unknown)}")
    scenarios = {}
    for name in SCENARIOS:
        rows = frame.loc[frame["scenario"] == name, "cost_mad"]
        if rows.empty:
            raise ValueError(f"no source project for scenario {name!r}")
        scenarios[name] = {"low": int(rows.min()), "high": int(rows.max()), "n_sources": int(len(rows))}
    sources = [
        {k: (int(v) if k in ("year", "cost_mad") else str(v)) for k, v in row.items()}
        for row in frame.to_dict("records")
    ]
    return {"currency": "MAD", "scenarios": scenarios, "sources": sources}


def main(out: Path = config.WEB_DATA) -> Path:
    """Write costs.json only (export_web needs geopandas; this does not)."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / "costs.json"
    stamp = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    path.write_text(
        json.dumps(costs_payload() | stamp, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"wrote {path}")
    return path


if __name__ == "__main__":
    main()
