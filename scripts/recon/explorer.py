"""Address and transaction lifecycle lookup engine across historical, archive, and live layers."""
from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from merge_live_archive import build_merged, load_watchlist, norm_addr, norm_tx
from recon.observation import ROOT, address, json_file

CORE_DIR = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
EXT_DIR = ROOT / "data/observations/extensions"
ALIGNED_DIR = ROOT / "data/observations/aligned-study"


_CSV_CACHE: dict[Path, tuple[float, list[dict]]] = {}
_MERGED_CACHE: tuple[tuple[tuple[str, float, int], ...], list[dict]] | None = None

_MERGED_WATCH_PATHS = [
    ROOT / "data/observations/ethereum-study/ethereum-logs.json",
    ROOT / "data/observations/tron/events.csv",
    ROOT / "data/observations/archive/merged_events.csv",
    ROOT / "data/observations/ethereum/events.csv",
    ROOT / "data/observations/tron-live/events.csv",
]


def _get_merged_rows() -> list[dict]:
    global _MERGED_CACHE
    sig = tuple(
        (str(p), p.stat().st_mtime, p.stat().st_size) if p.is_file() else (str(p), -1.0, -1)
        for p in _MERGED_WATCH_PATHS
    )
    if _MERGED_CACHE is not None and _MERGED_CACHE[0] == sig:
        return _MERGED_CACHE[1]
    rows = build_merged(write=False)["rows"]
    _MERGED_CACHE = (sig, rows)
    return rows


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    mtime = path.stat().st_mtime
    cached = _CSV_CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    _CSV_CACHE[path] = (mtime, rows)
    return rows


def _fmt_usdt(raw: str | int | None) -> str:
    if raw in (None, ""):
        return ""
    try:
        return f"{Decimal(str(raw)) / Decimal(10**6):,.6f}"
    except Exception:
        return str(raw)


def _explorer_tx_url(chain: str, tx: str) -> str:
    if chain == "ethereum":
        return f"https://etherscan.io/tx/{norm_tx('ethereum', tx)}"
    return f"https://tronscan.org/#/transaction/{norm_tx('tron', tx)}"


def _explorer_addr_url(chain: str, addr: str) -> str:
    if chain == "ethereum":
        return f"https://etherscan.io/address/{addr}"
    return f"https://tronscan.org/#/address/{addr}"


def lookup_query(query: str) -> dict:
    q = (query or "").strip()
    if len(q) < 4:
        return {"query": q, "matched": False, "error": "请输入至少 4 位地址或交易哈希前缀"}

    q_lower = q.lower()
    q_no0x = q_lower.removeprefix("0x")
    rows = _get_merged_rows()

    # Match by exact/prefix address or transaction hash
    matched_rows = []
    for r in rows:
        addr_l = r["address"].lower()
        tx_l = r["transaction_hash"].lower()
        if (
            q_lower == addr_l
            or q_lower == tx_l
            or q_no0x == tx_l.removeprefix("0x")
            or addr_l.startswith(q_lower)
            or tx_l.removeprefix("0x").startswith(q_no0x)
        ):
            matched_rows.append(r)

    if not matched_rows:
        return {"query": q, "matched": False, "events": [], "candidate_addresses": []}

    # Group by (chain, address); pick the primary address with most events
    by_addr: dict[tuple[str, str], list[dict]] = {}
    for r in matched_rows:
        by_addr.setdefault((r["chain"], r["address"]), []).append(r)
    ranked = sorted(by_addr.items(), key=lambda kv: (-len(kv[1]), kv[0][1]))
    (chain, target_addr), target_events = ranked[0]

    # Enrich with Ethereum core archive balances (D1/D2) and aligned destruction amounts
    core_bal_map: dict[tuple[str, int], str] = {}
    d2_balance_raw = ""
    if chain == "ethereum":
        for e in _read_csv(CORE_DIR / "events.csv"):
            if e["affected_address"].lower() == target_addr.lower():
                core_bal_map[(norm_tx("ethereum", e["tx_hash"]), int(e["log_index"]))] = (
                    e.get("destruction_amount_raw") if e["event_class"] == "destruction" else e.get("balance_pre_event_raw", "")
                )
        for b in _read_csv(CORE_DIR / "balances.csv"):
            if b["balance_reference"] == "at_study_cutoff" and b["address"].lower() == target_addr.lower():
                d2_balance_raw = b.get("balance_raw", "")

    aligned_amt: dict[tuple[str, str, int], str] = {}
    for r in _read_csv(ALIGNED_DIR / "events.csv"):
        if r["chain"] == chain and r["address"].lower() == target_addr.lower():
            amt = r.get("destroyed_raw") or r.get("block_end_balance_raw") or r.get("tronscan_amount_raw") or ""
            aligned_amt[(chain, norm_tx(chain, r["transaction_hash"]), int(r["log_index"]))] = amt

    # Account type (EOA vs smart_contract) from Direction C
    account_type = "unknown"
    bytecode_bytes = None
    if chain == "ethereum":
        for r in _read_csv(EXT_DIR / "contract_targets.csv"):
            if r["address"].lower() == target_addr.lower():
                account_type = r["account_type"]
                bytecode_bytes = int(r["bytecode_bytes"])
                break

    # Pre-freeze outflows from Direction B (if OFAC matched)
    outflow_records = []
    if chain == "ethereum":
        for r in _read_csv(EXT_DIR / "ofac_pre_freeze_outflows.csv"):
            if r["address"].lower() == target_addr.lower():
                outflow_records.append({
                    "token": r["token"],
                    "block_time_utc": r["block_time_utc"],
                    "balance_at_freeze_token": _fmt_usdt(r["balance_at_freeze_raw"]),
                    "outflow_1d_token": _fmt_usdt(r["outflow_1d_raw"]),
                    "outflow_7d_token": _fmt_usdt(r["outflow_7d_raw"]),
                    "outflow_30d_token": _fmt_usdt(r["outflow_30d_raw"]),
                    "drain_share_7d": r["pre_freeze_drain_share_7d"],
                })

    watchlist = load_watchlist()
    wl_info = watchlist.get((chain, target_addr))

    timeline = []
    for r in sorted(target_events, key=lambda x: (x["block_number"], x["log_index"])):
        tx = r["transaction_hash"]
        lidx = int(r["log_index"])
        amt_raw = r.get("observed_balance_raw") or core_bal_map.get((tx, lidx), "") or aligned_amt.get((chain, tx, lidx), "")
        timeline.append({
            "token": r["token"],
            "event_type": r["event_type"],
            "block_number": r["block_number"],
            "block_time_utc": r["block_time_utc"],
            "transaction_hash": tx,
            "log_index": lidx,
            "source_layer": r["source_layer"],
            "amount_token": _fmt_usdt(amt_raw),
            "tx_url": _explorer_tx_url(chain, tx),
        })

    # Derive current state per token
    states: dict[str, str] = {}
    for ev in timeline:
        if ev["event_type"] == "freezing":
            states[ev["token"]] = "blacklisted"
        elif ev["event_type"] == "unfreezing":
            states[ev["token"]] = "unfrozen"

    return {
        "query": q,
        "matched": True,
        "chain": chain,
        "address": target_addr,
        "address_url": _explorer_addr_url(chain, target_addr),
        "account_type": account_type,
        "bytecode_bytes": bytecode_bytes,
        "watchlist": wl_info,
        "states": states,
        "d2_cutoff_balance_token": _fmt_usdt(d2_balance_raw),
        "event_count": len(timeline),
        "events": timeline,
        "ofac_outflows": outflow_records,
        "candidate_addresses": [
            {"chain": c, "address": a, "events": len(evs)}
            for (c, a), evs in ranked[:6]
        ],
    }


def featured_addresses() -> list[dict]:
    items = [
        {
            "label": "Binance 币安官方热钱包 (USDT+USDC 双重冻结)",
            "chain": "ethereum",
            "address": "0x28c6c06298d514db089934071355e5743bf21d60",
        },
        {
            "label": "Garantex 受制裁交易所 (OFAC 16条事件)",
            "chain": "ethereum",
            "address": "0xf4377eda661e04b6dda78969796ed31658d602d4",
        },
        {
            "label": "Lazarus Group · Ronin劫案 (30天转出 2,550万 USDC)",
            "chain": "ethereum",
            "address": "0x098b716b8aaf21512996dc57eb0615e2383e2f96",
        },
        {
            "label": "Roman Semenov · Tornado Cash联创 (冻住 25万 USDC)",
            "chain": "ethereum",
            "address": "0x931546d9e66836abf687d2bc64b30407bac8c568",
        },
    ]
    ct_summary_path = EXT_DIR / "contract_targets_summary.json"
    if ct_summary_path.is_file():
        ct = json_file(ct_summary_path)
        for tok in ("USDT", "USDC"):
            top_list = ct.get("by_token", {}).get(tok, {}).get("top_contracts", [])
            if top_list:
                c0 = top_list[0]
                ent = f" · {c0['ofac_entity']}" if c0.get("ofac_entity") else ""
                items.append({
                    "label": f"头部被冻智能合约 ({tok}{ent})",
                    "chain": "ethereum",
                    "address": c0["address"],
                })
                break
    tron_csv = ROOT / "data/observations/tron/events.csv"
    if tron_csv.is_file():
        with tron_csv.open(encoding="utf-8", newline="") as fh:
            first_tron = next(csv.DictReader(fh), None)
            if first_tron:
                items.append({
                    "label": "TRON USDT 典型冻结地址",
                    "chain": "tron",
                    "address": first_tron["address"],
                })
    return items
