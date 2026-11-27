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
import os
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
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
    "tronscan_blacklist": {
        "name": "TronScan USDT BlackList (stableCoin/blackList)",
        "url": "https://apilist.tronscanapi.com/api/stableCoin/blackList?direction=1&limit={page_size}&sort=2&start={start}",
        "headers": {"TRON-PRO-API-KEY": "env:TRONSCAN_API_KEY"},
        "paginated": True,
    },
}

PAGE_SIZE = 100
MAX_PAGES = 200


def headers_for(source: str) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"}
    for name, value in (SOURCES[source].get("headers") or {}).items():
        if str(value).startswith("env:"):
            key = os.getenv(str(value)[4:], "")
            if not key:
                raise SystemExit(f"{source}: 需要环境变量 {str(value)[4:]}")
            headers[name] = key
        else:
            headers[name] = str(value)
    return headers


def fetch(url: str, timeout: int = 30, headers: dict | None = None) -> dict:
    request = Request(url, headers=headers or {"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def fetch_pages(source: str, url: str, page_size: int = PAGE_SIZE) -> dict:
    """Paginate an offset-based tracker API into one pinned payload."""
    headers = headers_for(source)
    rows: list[dict] = []
    total = None
    start = 0
    for page in range(MAX_PAGES):
        body = fetch(url.format(page_size=page_size, start=start), headers=headers)
        page_rows = body.get("data") or []
        total = body.get("total", total)
        rows.extend(page_rows)
        print(f"  {source} start={start}: +{len(page_rows)} (累计 {len(rows)}/{total})", flush=True)
        if not page_rows or (total is not None and len(rows) >= int(total)):
            break
        start += len(page_rows)
        sleep(0.25)
    if total is not None and len(rows) < int(total):
        raise RuntimeError(f"{source}: 仅取到 {len(rows)}/{total} 行")
    return {"source": url, "total": total, "page_size": page_size, "rows": rows,
            "retrieved_at_utc": utc_now()}


def summarise(source: str, body: dict) -> dict:
    if isinstance(body.get("rows"), list):
        rows = body["rows"]
        if not rows:
            raise ValueError(f"{source}: empty row list")
        times = [int(row["time"]) for row in rows if str(row.get("time", "")).isdigit()]
        tokens: dict[str, int] = {}
        for row in rows:
            tokens[str(row.get("tokenName"))] = tokens.get(str(row.get("tokenName")), 0) + 1
        return {"rows": len(rows), "total_reported": body.get("total"),
                "by_token": tokens,
                "first_time_utc": datetime.fromtimestamp(min(times), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if times else None,
                "last_time_utc": datetime.fromtimestamp(max(times), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if times else None}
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
    source = SOURCES[args.source]
    if source.get("paginated"):
        url = source["url"].format(page_size=PAGE_SIZE, start="{start}")
        body = fetch_pages(args.source, source["url"], PAGE_SIZE)
        url = source["url"].format(page_size=PAGE_SIZE, start=0)
    else:
        url = source["url"].format(limit=args.limit)
        body = fetch(url, headers=headers_for(args.source))
    entry = save_snapshot(args.source, body, args.output, url)
    print(json.dumps(entry, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
