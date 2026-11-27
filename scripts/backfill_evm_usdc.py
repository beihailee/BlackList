#!/usr/bin/env python3
"""Backfill USDC blacklist logs for an EVM chain (Base / Arbitrum).

The script is intentionally offline-first and dependency-free (Python 3.10+):
it paginates ``eth_getLogs`` over a UTC window, resolves block timestamps,
validates every log against the chain's USDC contract and topic0, and writes a
pinned snapshot (events/boundaries/summary/manifest) with SHA-256 digests.

Example (smoke window around a known freeze event):

    python3 scripts/backfill_evm_usdc.py --chain base \
        --start 2026-11-15T00:00:00Z --end 2026-11-22T00:00:00Z

Full aligned window:

    python3 scripts/backfill_evm_usdc.py --chain base
    python3 scripts/backfill_evm_usdc.py --chain arbitrum
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from recon.observation import Http, ROOT, address, json_file, number, utc_now, write_csv, write_json

CONFIG = ROOT / "config/chains.json"
ETHERSCAN_V2 = "https://api.etherscan.io/v2/api"
DEFAULT_START = "2024-01-01T00:00:00Z"
DEFAULT_END = "2026-10-01T00:00:00Z"
FIELDS = (
    "chain chain_id token contract event_type address block_number block_hash "
    "block_time_utc transaction_hash log_index topics data source_rpc host"
).split()


def parse_utc(text: str) -> float:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def iso(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


PACE_SECONDS = 0.25


def rpc_call(rpc: Http, method: str, params: list):
    """RPC call with pacing and a short retry window for public-gateway 403/429."""
    for attempt in range(5):
        sleep(PACE_SECONDS)
        try:
            return rpc.rpc(method, params)
        except RuntimeError as exc:
            text = str(exc)
            if "HTTP 403" in text or "HTTP 429" in text:
                sleep(min(30, 2 ** attempt))
                continue
            raise
    raise RuntimeError(f"{method}: public gateway kept throttling")


def block_by_number(rpc: Http, number_: int) -> dict:
    block = rpc_call(rpc, "eth_getBlockByNumber", [hex(number_), False])
    if not block or "timestamp" not in block:
        raise RuntimeError(f"missing block {number_}")
    return block


def first_block_at_or_after(rpc: Http, timestamp: float, head: int) -> int:
    """Binary search the first block whose timestamp >= ``timestamp``."""
    low, high = 0, head
    while low < high:
        middle = (low + high) // 2
        if number(block_by_number(rpc, middle)["timestamp"]) < timestamp:
            low = middle + 1
        else:
            high = middle
    return low


def fetch_logs(rpc: Http, chain: dict, first: int, last: int, page_blocks: int) -> list[dict]:
    """Fetch logs for [first, last] one topic at a time.

    Asking for an OR-list of topics makes some public gateways enforce a much
    smaller block range (Arbitrum's public RPC allows 5M blocks for a single
    topic but only 100k for an OR-list), so topics are queried separately.
    """
    rows: list[dict] = []
    for topic in chain["topics"].values():
        block = first
        page = page_blocks
        while block <= last:
            top = min(last, block + page - 1)
            try:
                logs = rpc_call(rpc, "eth_getLogs", [{
                    "address": chain["contract"],
                    "topics": [topic],
                    "fromBlock": hex(block),
                    "toBlock": hex(top),
                }])
            except RuntimeError:
                if page > 10_000:
                    page = max(10_000, page // 2)
                    continue
                raise
            if not isinstance(logs, list):
                raise RuntimeError(f"eth_getLogs returned {type(logs).__name__}")
            rows.extend(logs)
            print(f"  {topic[:10]} {block}..{top}: {len(logs)} logs", flush=True)
            block = top + 1
    return rows




def etherscan_get(params: dict) -> dict:
    url = ETHERSCAN_V2 + "?" + urlencode(params)
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    with urlopen(request, timeout=40) as response:
        return json.load(response)


def resolve_log_index(rpc: Http, log: dict) -> int:
    """Etherscan occasionally returns an empty ``logIndex`` ("0x"); ask the receipt."""
    raw = str(log.get("logIndex") or "").strip().lower()
    if raw not in ("", "0x"):
        return number(raw)
    receipt = rpc_call(rpc, "eth_getTransactionReceipt", [log["transactionHash"]])
    if not receipt or not receipt.get("logs"):
        raise RuntimeError("missing logIndex and no receipt logs available")
    for entry in receipt["logs"]:
        if (str(entry.get("address", "")).lower() == str(log.get("address", "")).lower()
                and [t.lower() for t in entry.get("topics", [])] == [t.lower() for t in log.get("topics", [])]
                and str(entry.get("data", "")).lower() == str(log.get("data", "")).lower()):
            return number(entry["logIndex"])
    raise RuntimeError("missing logIndex could not be resolved from the receipt")


def fetch_logs_etherscan(chain: dict, first: int, last: int, api_key: str,
                         chunk_blocks: int = 2_000_000) -> list[dict]:
    """Fetch logs via Etherscan V2 (one free key works across supported chains)."""
    rows: list[dict] = []
    for topic in chain["topics"].values():
        block = first
        while block <= last:
            top = min(last, block + chunk_blocks - 1)
            page = 1
            while True:
                sleep(0.22)
                payload = etherscan_get({
                    "chainid": str(chain["etherscan_chainid"]),
                    "module": "logs",
                    "action": "getLogs",
                    "address": chain["contract"],
                    "fromBlock": str(block),
                    "toBlock": str(top),
                    "topic0": topic,
                    "page": str(page),
                    "offset": "1000",
                    "apikey": api_key,
                })
                if str(payload.get("status")) == "0":
                    message = str(payload.get("message", ""))
                    result = str(payload.get("result", ""))
                    if "No records found" in message or "No records found" in result:
                        break
                    raise RuntimeError(f"etherscan: {message} / {result[:120]}")
                result = payload.get("result") or []
                if not isinstance(result, list):
                    raise RuntimeError(f"etherscan: unexpected result {type(result).__name__}")
                rows.extend(result)
                print(f"  etherscan {topic[:10]} {block}..{top} page {page}: {len(result)} logs", flush=True)
                if len(result) < 1000:
                    break
                page += 1
                if page > 100:
                    raise RuntimeError("etherscan pagination exceeded 100 pages")
            block = top + 1
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chain", required=True, choices=sorted(json_file(CONFIG)))
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument("--end", default=DEFAULT_END)
    parser.add_argument("--rpc", default="", help="override RPC URL (else env / config)")
    parser.add_argument("--page-blocks", type=int, default=0)
    parser.add_argument("--pace", type=float, default=0.25, help="seconds between RPC calls")
    parser.add_argument("--logs-source", choices=("auto", "rpc", "etherscan"), default="auto",
                        help="auto = 有 ETHERSCAN_API_KEY 时走 Etherscan V2，否则走 RPC")
    parser.add_argument("--etherscan-key", default=os.getenv("ETHERSCAN_API_KEY", ""),
                        help="Etherscan V2 key（默认读 ETHERSCAN_API_KEY）")
    parser.add_argument("--etherscan-chunk-blocks", type=int, default=2_000_000,
                        help="Etherscan 每页区块跨度（免费版实测 1 亿区块仍可返回）")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    global PACE_SECONDS
    PACE_SECONDS = max(0.0, args.pace)
    chains = json_file(CONFIG)
    if args.chain not in chains:
        raise SystemExit(f"unknown chain: {args.chain}")
    chain = chains[args.chain]
    rpc_url = args.rpc or os.getenv(chain["rpc_env"], "") or chain["rpc"]
    # Some public gateways reject non-browser user agents; keep a descriptive UA
    # while remaining compatible with the public endpoints used for the spike.
    rpc = Http(rpc_url, headers={"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    header_url = args.rpc or chain.get("header_rpc") or rpc_url
    header_rpc = Http(header_url, headers={"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    head = number(rpc_call(header_rpc, "eth_blockNumber", []))
    start_ts, end_ts = parse_utc(args.start), parse_utc(args.end)
    if start_ts >= end_ts:
        raise SystemExit("--start must be before --end")

    start_block = first_block_at_or_after(header_rpc, start_ts, head)
    end_block = first_block_at_or_after(header_rpc, end_ts, head) - 1
    if end_block < start_block:
        raise SystemExit("empty block window")
    page_blocks = args.page_blocks or int(chain["page_blocks"])
    etherscan_key = (args.etherscan_key or "").strip()
    logs_source = args.logs_source
    if logs_source == "auto":
        logs_source = "etherscan" if etherscan_key else "rpc"
    if logs_source == "etherscan" and not etherscan_key:
        raise SystemExit("--logs-source etherscan requires ETHERSCAN_API_KEY / --etherscan-key")
    if logs_source == "etherscan" and "etherscan_chainid" not in chain:
        raise SystemExit(f"{args.chain}: no etherscan_chainid in config")

    print(f"{args.chain}: head={head} window blocks={start_block}..{end_block} page={page_blocks} logs_source={logs_source}")
    if logs_source == "etherscan":
        logs = fetch_logs_etherscan(chain, start_block, end_block, etherscan_key,
                                    chunk_blocks=max(2_000, args.etherscan_chunk_blocks))
    else:
        logs = fetch_logs(rpc, chain, start_block, end_block, page_blocks)
    print(f"{args.chain}: fetched {len(logs)} candidate logs")

    # Resolve timestamps once per unique block (small for blacklist events).
    timestamps: dict[int, tuple[str, int, str]] = {}
    rows = []
    seen = set()
    for log in logs:
        block_number = number(log["blockNumber"])
        if not start_block <= block_number <= end_block:
            raise RuntimeError("provider returned a log outside the requested range")
        if log.get("removed"):
            raise RuntimeError("provider returned a removed log")
        contract = address(log["address"])
        if contract != address(chain["contract"]):
            raise RuntimeError(f"unexpected contract {contract}")
        topics = [topic.lower() for topic in log["topics"]]
        if not topics or topics[0] not in chain["topics"].values():
            raise RuntimeError("unexpected topic0")
        word = topics[1].removeprefix("0x") if len(topics) > 1 else ""
        if len(word) != 64 or word[:24] != "0" * 24:
            raise RuntimeError("malformed blacklist address word")
        key = (log["transactionHash"].lower(), resolve_log_index(rpc, log))
        if key in seen:
            raise RuntimeError("duplicate log")
        seen.add(key)
        stamp = log.get("timeStamp")
        if stamp is not None and str(stamp).strip():
            # Etherscan V2 的日志自带秒级 timeStamp：直接用同一提供方的值，省掉逐块时间查询
            timestamps[block_number] = (iso(number(stamp)), number(stamp), str(log.get("blockHash") or "").lower())
        if block_number not in timestamps:
            block = block_by_number(rpc, block_number)
            timestamps[block_number] = (iso(number(block["timestamp"])), number(block["timestamp"]),
                                        str(block.get("hash") or "").lower())
            sleep(0.02)
        block_time_utc, _, block_hash = timestamps[block_number]
        event_type = next(name for name, topic in chain["topics"].items() if topic == topics[0])
        rows.append({
            "chain": chain["chain"],
            "chain_id": str(chain["chain_id"]),
            "token": chain["token"],
            "contract": contract,
            "event_type": event_type,
            "address": address(word[-40:]),
            "block_number": str(block_number),
            "block_hash": str(log.get("blockHash") or block_hash).lower(),
            "block_time_utc": block_time_utc,
            "transaction_hash": log["transactionHash"].lower(),
            "log_index": str(key[1]),
            "topics": json.dumps(topics, separators=(",", ":")),
            "data": str(log.get("data", "")).lower(),
            "source_rpc": ETHERSCAN_V2 if logs_source == "etherscan" else rpc_url.rstrip("/"),
            "host": "api.etherscan.io" if logs_source == "etherscan" else rpc.host,
        })
    rows.sort(key=lambda row: (int(row["block_number"]), int(row["log_index"])))

    output = args.output or (ROOT / "data/observations" / chain["chain"])
    output.mkdir(parents=True, exist_ok=True)
    events_path = output / "events.csv"
    write_csv(events_path, FIELDS, rows)

    start_header = block_by_number(header_rpc, start_block)
    end_header = block_by_number(header_rpc, end_block)
    boundaries = {
        "chain": chain["chain"],
        "chain_id": chain["chain_id"],
        "contract": address(chain["contract"]),
        "topics": chain["topics"],
        "window_start_utc": args.start,
        "window_end_utc_exclusive": args.end,
        "start_block": start_block,
        "start_block_hash": start_header["hash"].lower(),
        "start_block_time_utc": iso(number(start_header["timestamp"])),
        "end_block": end_block,
        "end_block_hash": end_header["hash"].lower(),
        "end_block_time_utc": iso(number(end_header["timestamp"])),
        "head_at_capture": head,
        "rpc_host": rpc.host,
        "captured_at_utc": utc_now(),
    }
    write_json(output / "boundaries.json", boundaries)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["event_type"]] = counts.get(row["event_type"], 0) + 1
    summary = {
        "chain": chain["chain"],
        "chain_id": chain["chain_id"],
        "token": chain["token"],
        "contract": address(chain["contract"]),
        "window_start_utc": args.start,
        "window_end_utc_exclusive": args.end,
        "start_block": start_block,
        "end_block": end_block,
        "log_count": len(rows),
        "event_counts": counts,
        "unique_addresses": len({row["address"] for row in rows}),
        "rpc_host": rpc.host,
        "generated_at_utc": utc_now(),
    }
    write_json(output / "summary.json", summary)
    manifest = {
        "schema_version": "evm_usdc_observation.v1",
        "chain": chain["chain"],
        "chain_id": chain["chain_id"],
        "token": chain["token"],
        "contract": address(chain["contract"]),
        "topics": chain["topics"],
        "window": {"start": args.start, "end_exclusive": args.end,
                   "start_block": start_block, "end_block": end_block},
        "inputs": {"rpc_host": rpc.host},
        "outputs": {
            "events.csv": sha256_file(events_path),
            "boundaries.json": sha256_file(output / "boundaries.json"),
            "summary.json": sha256_file(output / "summary.json"),
        },
        "generated_at_utc": utc_now(),
        "provenance": "Base/Arbitrum public RPC eth_getLogs; no archive balance queries in this step",
    }
    write_json(output / "manifest.json", manifest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
