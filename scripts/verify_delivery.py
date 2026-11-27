"""Verify the portable study release without changing any saved data."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from backfill_tron_usdt import CONTRACT, millis
from build_aligned_study import ALIGNED, build as build_aligned
from build_study import OBSERVATIONS, build, read_csv, sha256
from dashboard import STATIC
from recon.observation import ROOT, json_file


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_study():
    pinned = json_file(ROOT / "config" / "study_snapshot.json")
    for relative, digest in pinned["files_sha256"].items():
        require(sha256(ROOT / relative) == digest, f"Fixed study input differs: {relative}")
    fixed = OBSERVATIONS / "comparison"
    with TemporaryDirectory(prefix="blacklist-check-") as temp:
        output = Path(temp)
        build(output=output)
        for generated in sorted(output.iterdir()):
            expected = fixed / generated.name
            require(expected.read_bytes() == generated.read_bytes(), f"Study output differs: {generated.name}")
    study = json_file(fixed / "study.json")
    require(study["window_end_exclusive"] == pinned["study_cutoff_utc_exclusive"],
            "Study cutoff differs from the published snapshot")
    scope = json_file(ROOT / "dataset_manifest.json")["scope"]
    ethereum = json_file(OBSERVATIONS / "ethereum-study" / "ethereum-logs.json")
    require(len(ethereum) == scope["events"], "Ethereum log count differs from the pinned manifest")
    require(all(scope["observation_start_block"] <= row["block_number"] <= scope["study_cutoff_block"]
                for row in ethereum), "Ethereum event outside the pinned block range")
    contracts = json_file(ROOT / "config" / "contracts.json")["tokens"]
    for row in ethereum:
        contract = contracts[row["token"]]
        topics = row["topics"]
        address_word = topics[1][2:] if len(topics) > 1 else row["data"][:64]
        require(row["contract"] == contract["contract"]
                and topics[0] == contract["events"][row["event_type"]]["topic0"]
                and address_word == "0" * 24 + row["address"][2:],
                "Ethereum event contents disagree with the contract registry")

    tron = OBSERVATIONS / "tron"
    rows = read_csv(tron / "events.csv")
    lower, upper = (millis(study[field]) for field in ("window_start", "window_end_exclusive"))
    require(all(lower <= int(row["timestamp_ms"]) < upper and row["contract"] == CONTRACT
                and row["token"] == "USDT" and row["event_type"] in {"freezing", "unfreezing"} for row in rows), "TRON log outside the study time window or contract")
    boundaries = json_file(tron / "tron-boundaries.json")
    for key in ("start_predecessor", "first_block", "last_block", "end_successor"):
        block = boundaries[key]
        require(len(block["hash"]) == 64 and int(block["hash"][:16], 16) == block["number"],
                f"Invalid TRON block identifier: {key}")
    for earlier, later, timestamp in (
        ("start_predecessor", "first_block", lower), ("last_block", "end_successor", upper),
    ):
        left, right = boundaries[earlier], boundaries[later]
        require(left["number"] + 1 == right["number"] and left["timestamp_ms"] < timestamp <= right["timestamp_ms"],
                f"TRON headers fail to bracket the timestamp: {earlier}")

    def key(row):
        return row["transaction_hash"], int(row["log_index"])

    indexed_tron = {key(row): row for row in rows}
    samples = read_csv(tron / "receipt_sample.csv")
    require(Counter(row["status"] for row in samples) == study["tron_receipt_checks"],
            "TRON receipt sample counts differ from the study summary")
    require(len({key(row) for row in samples}) == len(samples), "Duplicate TRON receipt samples")
    for sample in samples:
        fields = {name: value for name, value in sample.items() if name != "status"}
        require(indexed_tron.get(key(sample)) == fields, "TRON receipt sample does not match its study log")

    evidence = json_file(fixed / "binance_verification.json")["checks"]
    matches = {key(row): row for row in study["cases"] if row["status"] == "matched"}
    indexed_ethereum = {key(row): row for row in ethereum}
    providers = defaultdict(set)
    for check in evidence:
        identity = key(check)
        require(identity in matches and identity in indexed_ethereum, "Unexpected Binance evidence log")
        require(check["result"] == "match" and check["event_time_utc"] == matches[identity]["event_time_utc"]
                and check["block_hash"] == indexed_ethereum[identity]["block_hash"],
                "Binance RPC verification differs from the study log or timestamp")
        providers[identity].add(check["provider"])
    require(providers.keys() == matches.keys() and all(len(hosts) >= 2 for hosts in providers.values())
            and sum(map(len, providers.values())) == len(evidence),
            "Binance evidence is missing distinct-provider verification or duplicates an observation")
    print(f"PASS  Historical release: Ethereum {len(ethereum):,}, TRON {len(rows):,}, "
          f"TRON receipt samples {len(samples)}, Binance RPC checks {len(evidence)}")


def verify_aligned_study():
    with TemporaryDirectory(prefix="aligned-study-check-") as temp:
        folder = Path(temp)
        result = build_aligned(output=folder)
        for rebuilt in sorted(folder.iterdir()):
            require((ALIGNED / rebuilt.name).read_bytes() == rebuilt.read_bytes(),
                    f"Aligned study output differs: {rebuilt.name}")
    print(f"PASS  Aligned release: {result['events']:,} events, {len(result['months'])} months, "
          f"{result['cutoff_rows']:,} cutoff-address rows, byte-identical replay")


class AssetLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in {"href", "src"} and value:
                link = urlsplit(value)
                if not link.scheme and not link.netloc and link.path:
                    self.paths.append(unquote(link.path))


def verify_web_assets():
    for url, (relative, _) in STATIC.items():
        require((ROOT / relative).is_file(), f"Missing dashboard route asset: {url}")
    for url in ("/", "/docs/final-report.html"):
        relative, _ = STATIC[url]
        page = ROOT / relative
        parser = AssetLinks()
        parser.feed(page.read_text(encoding="utf-8"))
        for path in parser.paths:
            if path.startswith("/"):
                target = path
            else:
                target = "/" + (page.parent / path).resolve().relative_to(ROOT).as_posix()
            require(target in STATIC, f"Unserved document link: {url} -> {path}")
    print("PASS  Dashboard assets, downloadable tables and local report links")


def verify_optional_archives():
    for directory in ("ethereum", "tron-live"):
        db_path = OBSERVATIONS / directory / "monitor.sqlite"
        if db_path.is_file():
            with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
                require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)],
                        f"SQLite checkpoint integrity check failed: {directory}")
            print(f"PASS  SQLite checkpoint: {directory}")
    manifest = json_file(ROOT / "dataset_manifest.json")
    data_entries = [entry for entry in manifest["files"] if entry["path"].startswith("data/")]
    missing = [entry["path"] for entry in data_entries if not (ROOT / entry["path"]).is_file()]
    if missing:
        print(f"INFO  Legacy archival run requires {len(missing)} missing manifest files. See docs/delivery.md.")
    else:
        for entry in data_entries:
            require(sha256(ROOT / entry["path"]) == entry["sha256"],
                    f"Legacy archive file SHA-256 mismatch: {entry['path']}")
        print(f"PASS  Legacy archive: {len(data_entries)}/{len(data_entries)} manifest data files SHA-256 verified")


    archive_cp = OBSERVATIONS / "archive" / "rolling_checkpoint.json"
    archive_csv = OBSERVATIONS / "archive" / "merged_events.csv"
    if archive_cp.is_file() and archive_csv.is_file():
        cp = json_file(archive_cp)
        if cp.get("merged_csv_sha256"):
            require(sha256(archive_csv) == cp["merged_csv_sha256"],
                    "Rolling archive merged_events.csv SHA-256 differs from rolling_checkpoint.json")
            print(f"PASS  Rolling archive: {cp['total_events']:,} events compacted (live merged: {cp.get('live_events_merged', 0):,}), SHA-256 verified")


def verify_online():
    for label, cmd in (
        ("Online Ethereum archive D1/D2 balance spot-check", [sys.executable, str(ROOT / "scripts/verify_archive_balances_online.py"), "--samples", "12"]),
        ("Online Binance dual-RPC verification", [sys.executable, str(ROOT / "scripts/verify_binance_case.py")]),
        ("Unit regression suite", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
    ):
        print(f"RUN   {label}...")
        res = subprocess.run(cmd, cwd=ROOT)
        require(res.returncode == 0, f"{label} failed with exit code {res.returncode}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="Also run live dual-RPC Ethereum balance spot-checks, Binance RPC verification, and unit tests")
    cli_args = parser.parse_args()
    try:
        verify_study()
        verify_aligned_study()
        verify_web_assets()
        verify_optional_archives()
        if cli_args.online:
            verify_online()
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        print(f"FAIL  {error}", file=sys.stderr)
        sys.exit(1)
