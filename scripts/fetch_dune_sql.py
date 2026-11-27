#!/usr/bin/env python3
"""Execute an arbitrary SQL file through the Dune API and save the CSV result.

This is the export path used for the exchange-outflow and multi-chain queries.
It needs an active Dune trial/paid plan and a ``DUNE_API_KEY`` in the
environment; the key is never written to the output.

Usage:
    DUNE_API_KEY=... python3 scripts/fetch_dune_sql.py \
        --sql-file ../dune/ofac_exchange_outflow.sql \
        --output ../dune/ofac_exchange_outflow.csv
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

API = "https://api.dune.com/api/v1"


def request(url: str, key: str, *, data: bytes | None = None, accept: str = "application/json") -> bytes:
    req = Request(url, data=data, headers={
        "X-DUNE-API-KEY": key,
        "Content-Type": "application/json",
        "Accept": accept,
        "User-Agent": "BlackListResearch/1.0",
    }, method="POST" if data is not None else "GET")
    try:
        with urlopen(req, timeout=120) as response:
            return response.read()
    except HTTPError as exc:
        body = exc.read()[:500].decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code}: {body}") from None


def execute_sql(sql: str, key: str, performance: str = "") -> str:
    payload: dict[str, str] = {"sql": sql}
    if performance:
        payload["performance"] = performance
    body = request(f"{API}/sql/execute", key, data=json.dumps(payload).encode())
    response = json.loads(body)
    execution_id = response.get("execution_id")
    if not execution_id:
        raise RuntimeError(f"no execution_id in response: {response}")
    return execution_id


def wait_for(execution_id: str, key: str, timeout: int = 600) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = request(f"{API}/execution/{execution_id}/status", key)
        status = json.loads(body)
        state = str(status.get("state", ""))
        print(f"  {execution_id}: {state}", flush=True)
        if state in {"QUERY_STATE_COMPLETED", "QUERY_STATE_FAILED", "QUERY_STATE_CANCELLED", "QUERY_STATE_EXPIRED"}:
            if state != "QUERY_STATE_COMPLETED":
                raise RuntimeError(f"execution {state}: {status}")
            return status
        time.sleep(3)
    raise TimeoutError(f"execution {execution_id} did not finish in {timeout}s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--performance", default="", choices=["", "medium", "large"])
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()

    key = os.getenv("DUNE_API_KEY", "").strip()
    if not key:
        raise SystemExit("DUNE_API_KEY is required")
    sql = args.sql_file.read_text(encoding="utf-8")
    print(f"sql={args.sql_file} bytes={len(sql)}")
    execution_id = execute_sql(sql, key, args.performance)
    print(f"execution_id={execution_id}")
    wait_for(execution_id, key, args.timeout)
    data = request(f"{API}/execution/{execution_id}/results/csv", key, accept="text/csv")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    metadata = {
        "execution_id": execution_id,
        "sql_file": str(args.sql_file),
        "sql_sha256": hashlib.sha256(sql.encode()).hexdigest(),
        "output": str(args.output),
        "output_sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "saved_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    args.output.with_suffix(".meta.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
