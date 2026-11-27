#!/usr/bin/env python3
"""Download and filter OpenSanctions crypto wallets into a pinned local table.

C3 of the course feedback asks for a systematic match against sanctions lists,
but the delivered dataset only used OFAC's SDN XML. OpenSanctions aggregates the
US, EU, UN, UK and other sanctions programmes and normalises the crypto wallet
addresses into ``CryptoWallet`` entities, so one pinned snapshot lets us compare
"OFAC only" against "all aggregated lists" at the address level.

The bulk file is large (~400 MB), so this script streams it to disk while
computing SHA-256, then filters line by line instead of loading it into memory.

Usage::

    python3 scripts/fetch_sanctions_wallets.py
    # -> data/raw/sanctions/sanctions_entities_<stamp>.ftm.json   (raw, pinned)
    # -> data/raw/sanctions/sanctions_crypto_wallets.csv          (filtered)
    # -> data/raw/sanctions/sanctions_crypto_wallets.summary.json (provenance)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from recon.observation import ROOT, utc_now, write_csv, write_json

SCHEMA_VERSION = "sanctions_wallets.v1"
DEFAULT_URL = "https://data.opensanctions.org/datasets/latest/sanctions/entities.ftm.json"
FIELDS = ("address address_type entity_id caption holder_caption schema datasets topics first_seen last_change").split()
EVM_RE = re.compile(r"^0x[0-9a-f]{40}$")
TRON_RE = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
ADDRESS_KEYS = ("publicKey", "cryptoWallet", "address", "walletAddress")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, output: Path, timeout: int = 300) -> dict:
    request = Request(url, headers={"User-Agent": "BlackListResearch/1.0"})
    output.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    with urlopen(request, timeout=timeout) as response, output.open("wb") as stream:
        last_report = 0
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            stream.write(chunk)
            digest.update(chunk)
            size += len(chunk)
            if size - last_report > 50 * 1024 * 1024:
                last_report = size
                print(f"  downloaded {size / 1e6:.0f} MB", flush=True)
    return {"bytes": size, "sha256": digest.hexdigest()}


def address_type(value: str) -> str:
    text = value.strip()
    if EVM_RE.match(text.lower()):
        return "evm"
    if TRON_RE.match(text):
        return "tron"
    return "other"


def entity_wallets(entity: dict) -> list[str]:
    properties = entity.get("properties") or {}
    wallets: list[str] = []
    for key in ADDRESS_KEYS:
        for value in properties.get(key) or []:
            text = str(value).strip()
            if EVM_RE.match(text.lower()) or TRON_RE.match(text):
                wallets.append(text)
    return wallets


def resolve_holders(path: Path, holder_ids: set[str]) -> dict[str, str]:
    """Second pass: map holder entity ids to their captions (entity names)."""
    captions: dict[str, str] = {}
    if not holder_ids:
        return captions
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                entity = json.loads(line)
            except json.JSONDecodeError:
                continue
            if str(entity.get("id") or "") in holder_ids:
                captions[str(entity["id"])] = str(entity.get("caption") or "")
    return captions


def filter_rows(path: Path) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    holder_ids: set[str] = set()
    holder_by_row: dict[str, str] = {}
    by_dataset: dict[str, int] = {}
    schemas = {"CryptoWallet": 0}
    scanned = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            scanned += 1
            try:
                entity = json.loads(line)
            except json.JSONDecodeError:
                continue
            schema = str(entity.get("schema") or "")
            schemas[schema] = schemas.get(schema, 0) + 1
            wallets = entity_wallets(entity)
            if not wallets:
                continue
            properties = entity.get("properties") or {}
            holders = [str(item) for item in properties.get("holder") or []]
            holder_ids.update(holders)
            holder = holders[0] if holders else ""
            datasets = sorted({str(item) for item in entity.get("datasets") or []})
            for wallet in wallets:
                holder_by_row[str(entity.get("id") or "")] = holder
                rows.append({
                    "address": wallet if address_type(wallet) == "tron" else wallet.lower(),
                    "address_type": address_type(wallet),
                    "entity_id": str(entity.get("id") or ""),
                    "caption": str(entity.get("caption") or ""),
                    "holder_caption": "",
                    "schema": schema,
                    "datasets": ";".join(datasets),
                    "topics": ";".join(sorted({str(item) for item in entity.get("topics") or []})),
                    "first_seen": str(entity.get("first_seen") or ""),
                    "last_change": str(entity.get("last_change") or ""),
                })
                for dataset in datasets:
                    by_dataset[dataset] = by_dataset.get(dataset, 0) + 1
    holders = resolve_holders(path, holder_ids)
    for row in rows:
        entity = holder_by_row.get(row["entity_id"], "")
        row["holder_caption"] = holders.get(entity, "") if entity else ""
    rows.sort(key=lambda row: (row["address"], row["entity_id"]))
    return rows, {"entities_scanned": scanned, "schemas": dict(sorted(schemas.items(), key=lambda kv: -kv[1])[:8]),
                  "wallets": len(rows), "by_dataset": dict(sorted(by_dataset.items(), key=lambda kv: -kv[1]))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/raw/sanctions")
    parser.add_argument("--keep-raw", action="store_true", default=True)
    parser.add_argument("--from-raw", type=Path, default=None,
                        help="复用已下载的原始 ftm.json（跳过下载，重新过滤）")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.from_raw:
        raw_path = args.from_raw
        meta = {"bytes": raw_path.stat().st_size, "sha256": sha256_file(raw_path)}
        print(f"reusing {raw_path.name} ({meta['bytes'] / 1e6:.1f} MB)")
    else:
        raw_path = args.output_dir / f"sanctions_entities_{stamp}.ftm.json"
        print(f"downloading {args.url}")
        meta = download(args.url, raw_path)
        print(f"  raw: {raw_path.name} ({meta['bytes'] / 1e6:.1f} MB, sha256 {meta['sha256'][:12]}…)")
    rows, stats = filter_rows(raw_path)
    if not rows:
        raise SystemExit("no crypto wallet entities found; check the dataset")
    csv_path = args.output_dir / "sanctions_crypto_wallets.csv"
    write_csv(csv_path, FIELDS, rows)
    summary = {
        "schema_version": SCHEMA_VERSION,
        "source_url": args.url,
        "retrieved_at_utc": utc_now(),
        "raw_file": raw_path.name,
        "raw_bytes": meta["bytes"],
        "raw_sha256": meta["sha256"],
        "csv_file": str(csv_path.relative_to(ROOT)) if csv_path.is_relative_to(ROOT) else str(csv_path),
        "csv_sha256": sha256_file(csv_path),
        "wallets": len(rows),
        "evm_wallets": sum(1 for row in rows if row["address_type"] == "evm"),
        "tron_wallets": sum(1 for row in rows if row["address_type"] == "tron"),
        **stats,
    }
    write_json(args.output_dir / "sanctions_crypto_wallets.summary.json", summary)
    if not args.keep_raw:
        raw_path.unlink(missing_ok=True)
    print(json.dumps({k: summary[k] for k in ("wallets", "evm_wallets", "tron_wallets", "by_dataset")},
                     ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
