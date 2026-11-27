"""Cross-check the study's Binance case against two Ethereum RPC providers."""
from __future__ import annotations

from argparse import ArgumentParser
from datetime import datetime
import os

from build_study import OBSERVATIONS
from recon.observation import Http, json_file, number, utc_now, write_json


def main():
    parser = ArgumentParser(description=__doc__)
    parser.parse_args()
    out = OBSERVATIONS / "comparison"
    study = json_file(out / "study.json")
    rpc_sources = [
        Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co")),
        Http(os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io")),
    ]
    if len({rpc.host for rpc in rpc_sources}) != 2:
        raise ValueError("Select different RPC hosts")
    history = json_file(OBSERVATIONS / "ethereum-study" / "ethereum-logs.json")
    by_key = {(row["transaction_hash"], row["log_index"]): row for row in history}
    checks = []
    for case in study["cases"]:
        if case["chain"] != "ethereum" or case["status"] != "matched":
            continue
        tx = case["transaction_hash"]
        position = int(case["log_index"])
        expected = by_key[tx, position]
        for rpc in rpc_sources:
            receipt = rpc.rpc("eth_getTransactionReceipt", [tx])
            block = rpc.rpc("eth_getBlockByNumber", [hex(expected["block_number"]), False])
            logs = [log for log in receipt["logs"] if number(log["logIndex"]) == position]
            if not (len(logs) == 1 and number(receipt["status"]) == 1
                    and receipt["transactionHash"].lower() == tx
                    and block["hash"].lower() == receipt["blockHash"].lower() == expected["block_hash"]
                    and number(block["timestamp"]) == datetime.fromisoformat(case["event_time_utc"]).timestamp()):
                raise ValueError(f"{rpc.host}: receipt or block evidence mismatch for {tx}")
            log = logs[0]
            if not (log["address"].lower() == expected["contract"]
                    and [value.lower() for value in log["topics"]] == expected["topics"]
                    and log["data"].lower().removeprefix("0x") == expected["data"]):
                raise ValueError(f"{rpc.host}: log mismatch for {tx}")
            checks.append({"provider": rpc.host, "transaction_hash": tx,
                           "log_index": position, "block_hash": expected["block_hash"],
                           "event_time_utc": case["event_time_utc"], "result": "match"})
    if not checks:
        raise ValueError("No eligible Ethereum transactions to verify")
    write_json(out / "binance_verification.json", {"checked_at": utc_now(), "checks": checks})
    print(f"{len(checks)} Binance receipt checks matched")


if __name__ == "__main__":
    main()
