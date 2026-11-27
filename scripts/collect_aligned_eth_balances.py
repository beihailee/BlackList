"""Read and reconcile Ethereum USDT state at the aligned cutoff in batches."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path

from build_cross_chain_balances import ETH_METHODS, eth_block
from build_study import OBSERVATIONS, read_csv
from recon.observation import Http, ROOT, address, json_file, number, write_json

MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
ALIGNED = OBSERVATIONS / "aligned-study"
BATCH = 60


def word(value):
    return f"{value:064x}"


def encode_calls(contract, wallets):
    chunks = []
    for wallet in wallets:
        for selector in ETH_METHODS.values():
            call = selector[2:] + wallet[2:].zfill(64)
            chunks.append(contract[2:].zfill(64) + word(0) + word(96) + word(len(call) // 2) + call.ljust(128, "0"))
    offset = 32 * len(chunks)
    offsets = []
    for chunk in chunks:
        offsets.append(word(offset))
        offset += len(chunk) // 2
    return "0x82ad56cb" + word(32) + word(len(chunks)) + "".join(offsets) + "".join(chunks)


def decode_calls(response, expected):
    raw = bytes.fromhex(response.removeprefix("0x"))

    def read(offset):
        if offset < 0 or offset + 32 > len(raw):
            raise ValueError("Multicall return offset is out of bounds")
        return int.from_bytes(raw[offset:offset + 32], "big")

    start = read(0)
    if read(start) != expected:
        raise ValueError("Multicall count does not match the submitted addresses")
    base = start + 32
    values = []
    for index in range(expected):
        entry = base + read(base + 32 * index)
        if read(entry) != 1:
            raise ValueError("Multicall reported a failed USDT read")
        data = entry + read(entry + 32)
        if read(data) != 32:
            raise ValueError("USDT result is not one ABI word")
        values.append(read(data + 32))
    return list(zip(values[::2], values[1::2]))


def collect(folder, sample):
    pin = json_file(folder / "inputs" / "ethereum_bounds.json")["end"]["previous"]
    height = hex(pin["number"])
    contract = json_file(ROOT / "config" / "contracts.json")["tokens"]["USDT"]["contract"]
    wallets = sorted({address(row["address"]) for row in read_csv(folder / "cutoff_addresses.csv")
                      if row["chain"] == "ethereum" and row["token"] == "USDT" and row["event_state"] == "blacklisted"})
    if sample:
        wallets = wallets[:2]
    rpcs = [Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co")),
            Http(os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io"))]
    if len({rpc.host for rpc in rpcs}) != 2:
        raise ValueError("Two distinct Ethereum RPC hosts are required")
    code = []
    for rpc in rpcs:
        if number(rpc.rpc("eth_chainId", [])) != 1 or eth_block(rpc, height) != pin:
            raise ValueError("Unexpected Ethereum cutoff block")
        code.append(rpc.rpc("eth_getCode", [MULTICALL, height]))
    if code[0] != code[1] or len(code[0]) < 100:
        raise ValueError("Multicall bytecode does not match between archive providers")

    def run(offset):
        group = wallets[offset:offset + BATCH]
        path = folder / "inputs" / "ethereum_reads" / f"{offset:05}.json"
        if path.is_file() and not sample:
            evidence = json_file(path)
            if evidence["wallets"] != group or evidence["pin"] != pin:
                raise ValueError("Archived Ethereum state query has a different address order or cutoff")
            return path
        call = {"to": MULTICALL, "data": encode_calls(contract, group)}
        reads = [rpc.rpc("eth_call", [call, height]) for rpc in rpcs]
        results = [decode_calls(value, len(group) * len(ETH_METHODS)) for value in reads]
        if results[0] != results[1] or any(flag not in (0, 1) for flag, _ in results[0]):
            raise ValueError("Ethereum block-end balance or blacklist state differs across providers")
        print(f"Ethereum state: {offset + len(group)} / {len(wallets)} addresses", flush=True)
        if not sample:
            write_json(path, {"wallets": group, "pin": pin, "providers": [rpc.host for rpc in rpcs],
                              "call": call, "responses": reads})
        return path

    if sample:
        run(0)
    else:
        offsets = range(0, len(wallets), BATCH)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(run, offsets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ALIGNED)
    parser.add_argument("--sample", action="store_true", help="Verify provider support on two addresses")
    args = parser.parse_args()
    collect(args.folder, args.sample)
