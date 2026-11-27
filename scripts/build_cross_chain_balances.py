"""Verify a same-time historical USDT balance sample from two chains."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
from statistics import median_low

from backfill_tron_usdt import CONTRACT as TRON_USDT, tron_address
from build_study import OBSERVATIONS, read_csv, sha256
from recon.observation import Http, ROOT, address, json_file, number, write_csv, write_json

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ADMIN = [
    "0xcb8241adb0c3fdb35b70c24ce35c5eb0c17af7431c99f827d44a445ca624176a",  # Issue
    "0x702d5967f45f6513a38ffc42d6ba9bf230bd40e8f53b16363c7eb4fd2deb9a44",  # Redeem
    "0xcc358699805e9a8b7f77b522628c7cb9abd07d9efb86b6fb616af1609036a99e",  # Deprecate
]
ETH_METHODS = {"getBlackListStatus(address)": "0x59bf1abe", "balanceOf(address)": "0x70a08231"}
METHODS = tuple(ETH_METHODS)
ETH_SOURCE = OBSERVATIONS / "ethereum-study" / "ethereum-logs.json"
TRON_SOURCE = OBSERVATIONS / "tron" / "events.csv"
SIZE = 8
OUT = OBSERVATIONS / "review"


def parse_word(raw):
    digits = raw.removeprefix("0x")
    if len(digits) != 64:
        raise ValueError("Expected a 32-byte contract return")
    return int(digits, 16)


def wallet_samples(events, count):
    events = [row for row in events if row["token"] == "USDT"
              and row["event_type"] in {"freezing", "unfreezing"}]
    per_wallet = defaultdict(list)
    for row in events:
        per_wallet[address(row["address"])].append(row)
    active = []
    for wallet, rows in per_wallet.items():
        height = max(int(row["block_number"]) for row in rows)
        at_height = [row for row in rows if int(row["block_number"]) == height]
        if (at_height[0]["chain"] == "tron" and len({row["transaction_hash"] for row in at_height}) > 1
                and len({row["event_type"] for row in at_height}) > 1):
            continue  # TRON's supplied log index is transaction-local.
        last = max(at_height, key=lambda row: (int(row["log_index"]), row["transaction_hash"]))
        if last["event_type"] == "freezing":
            active.append((wallet, last))
    return sorted(active, key=lambda item: (-int(item[1]["block_number"]), item[0]))[:count], len(active)


def eth_block(rpc, tag):
    data = rpc.rpc("eth_getBlockByNumber", [tag, False])
    return dict(number=number(data["number"]), hash=data["hash"].lower(), timestamp_ms=1000 * number(data["timestamp"]))


def eth_pin(rpcs):
    if any(number(rpc.rpc("eth_chainId", [])) != 1 for rpc in rpcs):
        raise ValueError("Ethereum mainnet is required")
    height = min(eth_block(rpc, "finalized")["number"] for rpc in rpcs)
    first, second = [eth_block(rpc, hex(height)) for rpc in rpcs]
    if first != second:
        raise ValueError("Ethereum providers disagree on the shared cutoff")
    return first


def eth_flags(rpcs, contract, pin, wallet):
    def read(rpc):
        return tuple(parse_word(rpc.rpc("eth_call", [{"to": contract, "data": selector + wallet[2:].zfill(64)},
                                                       hex(pin["number"])])) for selector in ETH_METHODS.values())
    a, b = map(read, rpcs)
    if a != b:
        raise ValueError("Ethereum providers disagree on a wallet's cutoff state")
    return a


def tron_header(data):
    header = data["block_header"]["raw_data"]
    value = dict(number=number(header["number"]), hash="0x" + data["blockID"].lower(),
                 timestamp_ms=number(header["timestamp"]))
    if len(value["hash"]) != 66 or int(value["hash"][2:18], 16) != value["number"]:
        raise ValueError("Invalid TRON block ID")
    return value


def tron_head(api):
    return tron_header(api.request("/walletsolidity/getnowblock"))


def tron_pin(rpc, end, timestamp):
    if end["timestamp_ms"] <= timestamp:
        raise ValueError("TRON confirmed head has not passed the shared UTC cutoff")
    left, right = max(end["number"] - 4800, 1), end["number"]
    if eth_block(rpc, hex(left))["timestamp_ms"] > timestamp:
        raise ValueError("TRON validation span exceeds the supported one-pass log range")
    while left + 1 < right:
        middle = (left + right) // 2
        if eth_block(rpc, hex(middle))["timestamp_ms"] <= timestamp:
            left = middle
        else:
            right = middle
    cutoff, next_block = [eth_block(rpc, hex(height)) for height in (left, right)]
    if not cutoff["timestamp_ms"] <= timestamp < next_block["timestamp_ms"]:
        raise ValueError("TRON boundary blocks do not bracket the shared UTC cutoff")
    return cutoff, next_block


def tron_constant(api, name, parameter=""):
    result = api.request("/walletsolidity/triggerconstantcontract", {
        "visible": True, "owner_address": TRON_USDT, "contract_address": TRON_USDT,
        "function_selector": name, "parameter": parameter,
    })
    if result.get("result", {}).get("result") is not True:
        raise ValueError(f"TRON {name} read did not succeed")
    (value,) = result["constant_result"]
    return parse_word(value)


def check_tron_topic_filters(rpc, cutoff, contract, state_topics):
    # A positive control checks both indexed positions and an OR selector when
    # the actual sample interval returns no matching logs.
    transfers = rpc.rpc("eth_getLogs", [dict(fromBlock=hex(cutoff["number"] - 5),
                                            toBlock=hex(cutoff["number"]), address=contract,
                                            topics=[TRANSFER])])
    controls = []
    if not transfers:
        raise ValueError("TRON transfer topic positive control returned no logs")
    first = transfers[0]

    def verify(log, label, topics):
        block = log["blockNumber"]
        filt = dict(fromBlock=block, toBlock=block, address=contract, topics=topics)
        observed = rpc.rpc("eth_getLogs", [filt])
        if log not in observed:
            raise ValueError(f"TRON indexed log positive control failed: {label}")
        controls.append(dict(kind=label, filter=filt, matched_log=log))

    filler = "0x" + "f" * 64
    verify(first, "transfer_sender", [TRANSFER, [first["topics"][1], filler]])
    verify(first, "transfer_recipient", [TRANSFER, None, [first["topics"][2], filler]])
    example_height = hex(82092618)
    state = rpc.rpc("eth_getLogs", [dict(fromBlock=example_height, toBlock=example_height,
                                       address=contract, topics=[state_topics])])
    if not state:
        raise ValueError("TRON blacklist topic positive control returned no logs")
    verify(state[0], "blacklist_indexed_address", [state_topics, [state[0]["topics"][1], filler]])
    return controls


def tron_changes(rpc, start, end, wallets, state_topics):
    for bound in (start, end):
        if eth_block(rpc, hex(bound["number"])) != bound:
            raise ValueError("TRON HTTP and JSON-RPC block evidence differ")
    from_height = start["number"] + 1
    end_height = end["number"]
    if end_height - from_height + 1 > 5000:
        raise ValueError("TRON read interval exceeds the documented log range")
    if end_height < from_height:
        return set(), []

    contract = tron_address(TRON_USDT)
    wallet_topics = ["0x" + wallet[2:].zfill(64) for wallet in wallets]
    queries = {
        "transfer_from": [TRANSFER, wallet_topics],
        "transfer_to": [TRANSFER, None, wallet_topics],
        "blacklist_or_burn": [state_topics, wallet_topics],
        "issuance_or_deprecation": [ADMIN],
    }
    affected, audit = set(), []
    for name, topics in queries.items():
        filt = dict(fromBlock=hex(from_height), toBlock=hex(end_height), address=contract, topics=topics)
        logs = rpc.rpc("eth_getLogs", [filt])
        audit.append({"kind": name, "filter": filt, "logs": logs})
        for log in logs:
            log_topics = [topic.lower() for topic in log["topics"]]
            if (not from_height <= number(log["blockNumber"]) <= end_height
                    or tron_address(log["address"]) != contract or log.get("removed")):
                raise ValueError("TRON provider returned a log outside the bracket")
            if name == "issuance_or_deprecation":
                raise ValueError("USDT contract changed through issuance, redemption or deprecation inside the TRON bracket")
            index = 2 if name == "transfer_to" else 1
            if len(log_topics) <= index or log_topics[index] not in wallet_topics:
                raise ValueError("TRON provider did not honor indexed address filters")
            affected.add(address(log_topics[index][-40:]))
    return affected, audit


def sample_row(chain, wallet, source, state, raw, changed=False):
    if state not in {0, 1}:
        raise ValueError("A blacklist state is not boolean")
    eligible = state == 1 and not changed
    return dict(chain=chain, address=wallet, last_add_tx=source["transaction_hash"],
                last_add_block=int(source["block_number"]), balance_raw=str(raw) if eligible else None,
                status="included" if eligible else "changed_after_cutoff" if changed else "not_blacklisted",
                observed_state=bool(state))


def summarize(chain, rows, populations, pin):
    sample = [int(row["balance_raw"]) for row in rows if row["chain"] == chain and row["status"] == "included"]
    return dict(chain=chain, pin=pin, candidates=populations[chain],
                selected=sum(row["chain"] == chain for row in rows), included=len(sample),
                positive=sum(value > 0 for value in sample),
                sum_raw=str(sum(sample)) if sample else None,
                lower_median_raw=str(median_low(sample)) if sample else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=SIZE)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    if not 1 <= args.count <= 16:
        parser.error("use 1–16 addresses per chain for this review sample")

    rpcs = [Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co")),
            Http(os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io"))]
    if rpcs[0].host == rpcs[1].host:
        raise ValueError("Two Ethereum sources are required")
    api = Http("https://api.trongrid.io")
    tron_rpc = Http("https://api.trongrid.io/jsonrpc")
    cfg = json_file(ROOT / "config" / "contracts.json")["tokens"]["USDT"]
    state_topics = sorted(event["topic0"] for event in cfg["events"].values())
    eth_samples, eth_population = wallet_samples(json_file(ETH_SOURCE), args.count)
    trx_samples, trx_population = wallet_samples(read_csv(TRON_SOURCE), args.count)
    ep = eth_pin(rpcs)
    print(f"Ethereum cutoff block {ep['number']}", flush=True)
    before = tron_head(api)
    tp, tp_next = tron_pin(tron_rpc, before, ep["timestamp_ms"])
    if tron_constant(api, "deprecated()") != 0 or tron_constant(api, "decimals()") != 6:
        raise ValueError("TRON USDT contract configuration differs")
    print(f"TRON cutoff block {tp['number']}", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tron_values = list(pool.map(lambda item: tuple(tron_constant(api, method, item[0][2:].zfill(64))
                                                       for method in METHODS), trx_samples))
    after = tron_head(api)
    if not tp["number"] <= before["number"] <= after["number"]:
        raise ValueError("TRON provider moved backwards during contract reads")
    affected, queries = tron_changes(tron_rpc, tp, after, [wallet for wallet, _ in trx_samples], state_topics)
    controls = check_tron_topic_filters(tron_rpc, tp, tron_address(TRON_USDT), state_topics)
    print("TRON sample reads, interval logs and three positive controls verified", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        eth_values = list(pool.map(lambda item: eth_flags(rpcs, cfg["contract"], ep, item[0]), eth_samples))
    rows = [sample_row("ethereum", *item, *result) for item, result in zip(eth_samples, eth_values)]
    rows.extend(sample_row("tron", *item, *result, changed=item[0] in affected)
                for item, result in zip(trx_samples, tron_values))
    populations = {"ethereum": eth_population, "tron": trx_population}
    data = {
        "cutoff_utc": datetime.fromtimestamp(ep["timestamp_ms"] / 1000, timezone.utc).isoformat(),
        "unit": "USDT", "decimals": 6,
        "sampling_basis": "Latest distinct visible add addresses at the fixed study end by block, ties by normalized address",
        "scope": "Purposeful sample; no population estimate",
        "providers": {"ethereum": [rpc.host for rpc in rpcs], "tron": api.host},
        "chains": [summarize("ethereum", rows, populations, ep), summarize("tron", rows, populations, tp)],
        "selection_inputs_sha256": {"ethereum": sha256(ETH_SOURCE), "tron": sha256(TRON_SOURCE)},
    }
    details = {**data, "tron_next_block": tp_next, "tron_read_head_before": before,
               "tron_read_head_after": after, "tron_interval_queries": queries,
               "tron_filter_controls": controls, "rows": rows}
    write_csv(args.output / "usdt_cross_chain_balances.csv", list(rows[0]), rows)
    write_json(args.output / "usdt_cross_chain_balance_evidence.json", details)
    write_json(args.output / "usdt_cross_chain_balances.json", data)
    print(data["chains"])


if __name__ == "__main__":
    main()
