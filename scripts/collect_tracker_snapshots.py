#!/usr/bin/env python3
"""Capture public tracker snapshots with provenance metadata.

The course project must compare its own event counts with public trackers
(TronScan, usdt.lawyer, BlockSec freeze trackers, ...). Public pages change
continuously, so every comparison needs a pinned snapshot: raw payload,
retrieval time, URL and SHA-256. This script currently supports BlockSec's
USDT/USDC freeze API; more sources can be added to ``SOURCES`` without touching
the analysis layer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from recon.observation import ROOT, utc_now, write_json

SOURCES = {
    "blocksec_usdt": {
        "name": "BlockSec USDT Freeze Tracker",
        "url": "https://blocksec.ai/usdt-freeze/api/v1/events?limit={limit}&stablecoin=usdt",
        "expected_stablecoin_id": 1,
    },
    "blocksec_usdc": {
        "name": "BlockSec USDC Freeze Tracker",
        "url": "https://blocksec.ai/usdc-freeze/api/v1/events?limit={limit}&stablecoin=usdc",
        "expected_stablecoin_id": 3,
    },
}


def fetch(url: str, timeout: int = 30) -> dict:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def summarise(source: str, body: dict) -> dict:
    rows = body.get("data")
    if not isinstance(rows, list):
        raise ValueError(f"{source}: response has no data list")
    chains: dict[str, int] = {}
    events: dict[str, int] = {}
    for row in rows:
        chains[str(row.get("chain_id"))] = chains.get(str(row.get("chain_id")), 0) + 1
        events[str(row.get("event_type"))] = events.get(str(row.get("event_type")), 0) + 1
    return {"rows": len(rows), "by_chain_id": chains, "by_event_type": events}


def save_snapshot(source: str, body: dict, output: Path, url: str) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_path = output / f"{source}_{stamp}.json"
    output.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
    entry = {
        "source": source,
        "source_name": SOURCES[source]["name"],
        "url": url,
        "retrieved_at_utc": utc_now(),
        "raw_file": raw_path.name,
        "raw_sha256": digest,
        "summary": summarise(source, body),
    }
    manifest_path = output / "manifest.json"
    manifest = {"schema_version": "tracker_snapshots.v1", "snapshots": []}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.setdefault("snapshots", []).append(entry)
    write_json(manifest_path, manifest)
    return entry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=sorted(SOURCES), required=True)
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 101))
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/trackers")
    args = parser.parse_args()
    url = SOURCES[args.source]["url"].format(limit=args.limit)
    body = fetch(url)
    entry = save_snapshot(args.source, body, args.output, url)
    print(json.dumps(entry, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
