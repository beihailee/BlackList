"""Record fixed Ethereum time bounds and paginated TRON USDT burn evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
from urllib.parse import urlencode

from backfill_tron_usdt import CONTRACT, millis, tron_address
from build_study import OBSERVATIONS
from build_cross_chain_balances import eth_block, tron_head
from recon.observation import Http, json_file, number, write_json

START = "2024-01-01T00:00:00+00:00"
END = "2026-10-01T00:00:00+00:00"
BURN = "DestroyedBlackFunds"
TOPIC = "61e6e66b0d6339b2980aecc6ccc0039736791f0ccde9ed512e789a7fbdd698c6"
OUT = OBSERVATIONS / "aligned-study" / "inputs"


def month_ranges():
    months = [f"{y}-{m:02}-01" for y in range(2024, 2027) for m in range(1, 13)]
    return [(left, right) for left, right in zip(months, months[1:]) if right <= END[:10]]


def bounds(read, low, high, timestamp):
    if not read(low)["timestamp_ms"] < timestamp <= read(high)["timestamp_ms"]:
        raise ValueError("Block search did not bracket the requested time")
    while low + 1 < high:
        middle = (low + high) // 2
        if read(middle)["timestamp_ms"] < timestamp:
            low = middle
        else:
            high = middle
    return {"previous": read(low), "next": read(high)}


def ethereum_bounds(output):
    primary = Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co"))
    ref = Http(os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io"))
    cache = {}

    def read(height):
        if height not in cache:
            cache[height] = eth_block(primary, hex(height))
        return cache[height]

    result = {}
    for label, date, lo, hi in (
        ("start", START, 17_000_000, 20_000_000), ("end", END, 25_800_000, 26_420_000),
    ):
        result[label] = bounds(read, lo, hi, millis(date))
        if any(eth_block(ref, hex(row["number"])) != row for row in result[label].values()):
            raise ValueError("Ethereum block sources disagree")
    write_json(output / "ethereum_bounds.json", {**result, "providers": [primary.host, ref.host]})
    print("Ethereum UTC boundary heads:", result, flush=True)


def decode_burn(item, lo, hi):
    stamp = number(item["block_timestamp"])
    result = item["result"]
    if (not lo <= stamp < hi or item.get("_unconfirmed") or item["event_name"] != BURN
            or tron_address(item["contract_address"]) != tron_address(CONTRACT)):
        raise ValueError("Invalid TRON burn in requested window")
    return dict(chain="tron", token="USDT", event_type="destruction", block_number=number(item["block_number"]),
                block_time_utc=datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(),
                transaction_hash=item["transaction_id"].lower().removeprefix("0x"),
                log_index=number(item["event_index"]), address=tron_address(result["0"]),
                destroyed_raw=str(number(result["1"])))


def check_burn_receipt(api, row):
    receipt = api.request("/walletsolidity/gettransactioninfobyid", {"value": row["transaction_hash"]})
    log = receipt["log"][row["log_index"]]
    topics = [topic.lower().removeprefix("0x") for topic in log["topics"]]
    if (number(receipt["blockNumber"]) != row["block_number"] or topics[0] != TOPIC
            or tron_address(log["address"]) != tron_address(CONTRACT)
            or tron_address(topics[1][-40:]) != row["address"]
            or int(log["data"].removeprefix("0x"), 16) != int(row["destroyed_raw"])):
        raise ValueError("TRON burn index and receipt disagree")
    return receipt


def tron_burns(output):
    key = os.getenv("TRONGRID_API_KEY")
    api = Http(os.getenv("TRON_API_URL") or "https://api.trongrid.io",
               {"TRON-PRO-API-KEY": key} if key else None)
    if tron_head(api)["timestamp_ms"] < millis(END):
        raise ValueError("TRON source has not confirmed the study end")
    all_rows, months = [], []
    for left, right in month_ranges():
        lo, hi = (millis(date + "T00:00:00+00:00") for date in (left, right))
        path = output / "tron_burn_pages" / (left[:7] + ".json")
        if path.is_file():
            saved = json_file(path)
            if (saved["start_ms"], saved["end_ms"], saved["provider"]) != (lo, hi, api.host):
                raise ValueError("Refusing to reuse a different month's evidence")
        else:
            seen, pages = set(), []
            params = dict(event_name=BURN, only_confirmed="true", limit=200, order_by="block_timestamp,asc",
                          min_timestamp=lo, max_timestamp=hi - 1)
            while True:
                page = api.request(f"/v1/contracts/{CONTRACT}/events?" + urlencode(params))
                if page.get("success") is not True or not isinstance(page.get("data"), list):
                    raise ValueError("Invalid TRON event page")
                pages.append(page["data"])
                cursor = page.get("meta", {}).get("fingerprint")
                if not cursor:
                    break
                if cursor in seen or not page["data"]:
                    raise ValueError("TRON burn cursor failed to advance")
                seen.add(cursor)
                params["fingerprint"] = cursor
            saved = dict(start_ms=lo, end_ms=hi, provider=api.host, pages=pages)
            write_json(path, saved)
        rows = [decode_burn(item, lo, hi) for page in saved["pages"] for item in page]
        all_rows.extend(rows)
        months.append({"month": left[:7], "pages": len(saved["pages"]), "rows": len(rows),
                       "sha256": sha256(path.read_bytes()).hexdigest()})
        print(f"{left[:7]}: {len(rows)} TRON burns", flush=True)
    if len({(row["transaction_hash"], row["log_index"]) for row in all_rows}) != len(all_rows):
        raise ValueError("Duplicate burn log found")
    controls = []
    for index in sorted({0, len(all_rows)//4, len(all_rows)//2, 3*len(all_rows)//4, len(all_rows)-1}):
        if all_rows:
            row = all_rows[index]
            controls.append({"event": row, "receipt": check_burn_receipt(api, row)})
    write_json(output / "tron_burn_coverage.json", {"provider": api.host, "months": months, "receipt_checks": controls})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["ethereum", "tron"])
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    (ethereum_bounds if args.source == "ethereum" else tron_burns)(args.output)


if __name__ == "__main__":
    main()
