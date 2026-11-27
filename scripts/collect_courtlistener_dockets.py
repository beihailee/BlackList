#!/usr/bin/env python3
"""Enumerate crypto-freeze litigation on CourtListener and mine addresses.

C4's remaining gap was "only six hand-curated cases, no systematic docket
extraction". This script takes the systematic route with the free CourtListener
API:

1. run a fixed set of RECAP searches (crypto forfeiture, Tether blacklist,
   Circle/USDC freeze, Tornado Cash sanctions);
2. collect every docket hit together with the RECAP documents the search
   response embeds;
3. download the documents that are actually available in the free RECAP
   archive, extract text with ``pypdf`` and mine EVM / TRON addresses;
4. match those addresses against our freeze-event tables.

Documents that are not in the archive (``filepath_local = null``) are counted
but cannot be mined - that limitation is reported instead of hidden.

The free API allows 5 requests/minute, so calls are paced and cached on disk
(``data/raw/courtlistener/``), making reruns free.

Usage::

    python3 scripts/collect_courtlistener_dockets.py --max-dockets 12 --max-docs 20
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from recon.observation import ROOT, utc_now, write_csv, write_json

SCHEMA_VERSION = "court_dockets.v1"
BASE = "https://www.courtlistener.com/api/rest/v4"
STORAGE = "https://storage.courtlistener.com/"
EVM_RE = re.compile(r"0x[0-9a-fA-F]{40}")
TRON_RE = re.compile(r"T[1-9A-HJ-NP-Za-km-z]{33}")
QUERIES = {
    "stablecoin_forfeiture": '"stablecoin" AND "forfeiture"',
    "tether_blacklist": '"Tether" AND "blacklist"',
    "circle_freeze": '"Circle" AND "freeze" AND "USDC"',
    "tornado_sanctions": '"Tornado Cash" AND "sanctions"',
}
MATCH_FIELDS = ("case_name docket_number court document_id address chain document_sha256").split()
MAX_PDF_BYTES = 40 * 1024 * 1024


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_bytes(url: str, headers: dict, timeout: int = 60) -> bytes:
    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def api_get(path: str, params: dict | None, token: str, cache_dir: Path) -> dict:
    query = urlencode(params or {})
    key = hashlib.sha1((path + "?" + query).encode()).hexdigest()[:16]
    cached = cache_dir / f"api_{key}.json"
    if cached.is_file():
        return json.loads(cached.read_text(encoding="utf-8"))
    url = BASE + path + ("?" + query if query else "")
    for attempt in range(3):
        try:
            body = read_bytes(url, {"Authorization": f"Token {token}",
                                    "User-Agent": "BlackListResearch/1.0"}, timeout=45)
            break
        except HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                wait = int(exc.headers.get("Retry-After", "20"))
                print(f"  throttled, waiting {wait}s", file=sys.stderr, flush=True)
                sleep(wait + 1)
                continue
            raise
    payload = json.loads(body)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(body)
    print(f"  api {path} {query[:40]} -> count={payload.get('count')}", flush=True)
    sleep(13)  # free tier: 5 requests/minute
    return payload


def collect_dockets(token: str, cache_dir: Path, max_dockets: int) -> tuple[dict[str, dict], dict]:
    dockets: dict[str, dict] = {}
    stats: dict[str, int] = {}
    for name, query in QUERIES.items():
        payload = api_get("/search/", {"q": query, "type": "r", "order_by": "score desc"}, token, cache_dir)
        stats[name] = payload.get("count") or 0
        for row in (payload.get("results") or []):
            docket_id = row.get("docket_id")
            if not docket_id or str(docket_id) in dockets:
                continue
            documents = []
            for doc in row.get("recap_documents") or []:
                documents.append({
                    "id": doc.get("id"),
                    "description": (doc.get("description") or doc.get("short_description") or "")[:300],
                    "filepath_local": doc.get("filepath_local"),
                    "is_available": bool(doc.get("is_available")),
                    "page_count": doc.get("page_count"),
                    "document_number": doc.get("document_number"),
                })
            dockets[str(docket_id)] = {
                "docket_id": docket_id,
                "case_name": row.get("caseName") or "",
                "docket_number": row.get("docketNumber") or "",
                "court": row.get("court") or "",
                "date_filed": row.get("dateFiled"),
                "query": name,
                "documents": documents,
            }
            if len(dockets) >= max_dockets:
                break
        if len(dockets) >= max_dockets:
            break
    return dockets, stats


def extract_addresses(text: str) -> tuple[set[str], set[str]]:
    evm = {match.lower() for match in EVM_RE.findall(text)}
    tron = {match for match in TRON_RE.findall(text)}
    return evm, tron


def mine_documents(token: str, dockets: dict[str, dict], cache_dir: Path, max_docs: int) -> dict:
    headers = {"Authorization": f"Token {token}", "User-Agent": "BlackListResearch/1.0"}
    scanned = 0
    addresses: dict[str, dict] = {}
    records: list[dict] = []
    for docket in dockets.values():
        for document in docket["documents"]:
            if scanned >= max_docs:
                break
            if not document.get("filepath_local"):
                continue
            doc_id = str(document["id"])
            pdf_path = cache_dir / "docs" / f"{doc_id}.pdf"
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            if pdf_path.is_file():
                data = pdf_path.read_bytes()
            else:
                try:
                    data = read_bytes(STORAGE + document["filepath_local"], headers, timeout=90)
                except (HTTPError, OSError) as exc:
                    document["error"] = f"download failed: {exc}"
                    continue
                if len(data) > MAX_PDF_BYTES:
                    document["error"] = "pdf too large"
                    continue
                pdf_path.write_bytes(data)
            document["sha256"] = sha256_bytes(data)
            document["bytes"] = len(data)
            scanned += 1
            try:
                from pypdf import PdfReader
                reader = PdfReader(pdf_path)
                text = "\n".join((page.extract_text() or "") for page in reader.pages[:40])
            except Exception as exc:  # noqa: BLE001 - malformed PDFs are reported per document
                document["error"] = f"pdf parse failed: {exc}"
                continue
            evm, tron = extract_addresses(text)
            document["addresses"] = sorted(evm | tron)
            records.append({
                "docket_id": docket["docket_id"],
                "case_name": docket["case_name"],
                "docket_number": docket["docket_number"],
                "court": docket["court"],
                "document_id": document["id"],
                "document_sha256": document.get("sha256", ""),
                "evm": sorted(evm),
                "tron": sorted(tron),
            })
            for address in evm:
                meta = addresses.setdefault(address, {"address": address, "chain_hint": "evm", "documents": set()})
                meta["documents"].update([docket["docket_id"], document["id"]])
            for address in tron:
                meta = addresses.setdefault(address, {"address": address, "chain_hint": "tron", "documents": set()})
                meta["documents"].update([docket["docket_id"], document["id"]])
    return {"documents_scanned": scanned, "unique_addresses": addresses, "records": records}


def our_addresses(root: Path) -> dict[str, set[str]]:
    """Reuse the sanctions comparison helper so both panels share one universe."""
    sys.path.insert(0, str(root / "scripts"))
    from compare_sanctions_lists import our_addresses as load

    return load(root)


def match_records(records: list[dict], ours: dict[str, set[str]], root: Path) -> list[dict]:
    sys.path.insert(0, str(root / "scripts"))
    from compare_sanctions_lists import tron_hex_to_base58

    tron_display = {tron_hex_to_base58(value): value for value in ours.get("tron", set())}
    matches = []
    for record in records:
        for address in record["evm"]:
            for chain in ("ethereum", "base", "arbitrum"):
                if address in ours.get(chain, set()):
                    matches.append({
                        "case_name": record["case_name"], "docket_number": record["docket_number"],
                        "court": record["court"], "document_id": record["document_id"],
                        "address": address, "chain": chain,
                        "document_sha256": record["document_sha256"],
                    })
        for address in record["tron"]:
            if address in tron_display:
                matches.append({
                    "case_name": record["case_name"], "docket_number": record["docket_number"],
                    "court": record["court"], "document_id": record["document_id"],
                    "address": address, "chain": "tron",
                    "document_sha256": record["document_sha256"],
                })
    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-dockets", type=int, default=12)
    parser.add_argument("--max-docs", type=int, default=20)
    parser.add_argument("--token-env", default="COURTLISTENER_API_TOKEN")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "data/raw/courtlistener")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/observations/expansion/court_dockets.json")
    args = parser.parse_args()
    import os

    token = os.getenv(args.token_env, "").strip()
    if not token:
        raise SystemExit(f"{args.token_env} is required")
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    dockets, query_counts = collect_dockets(token, args.cache_dir, args.max_dockets)
    mined = mine_documents(token, dockets, args.cache_dir, args.max_docs)
    addresses = mined["unique_addresses"]
    ours = our_addresses(ROOT)
    matches = match_records(mined["records"], ours, ROOT)
    matched_by_docket: dict[str, set[str]] = {}
    for match in matches:
        matched_by_docket.setdefault(match["docket_number"], set()).add(match["address"])
    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "source": {
            "api": BASE,
            "storage": STORAGE,
            "queries": QUERIES,
            "query_counts": query_counts,
            "rate_limit": "free tier 5 requests/minute, 125/day; responses cached on disk",
        },
        "dockets": [
            {**{k: v for k, v in docket.items() if k != "documents"},
             "documents_total": len(docket["documents"]),
             "documents_available": sum(1 for doc in docket["documents"] if doc.get("filepath_local")),
             "addresses_found": len({address for doc in docket["documents"]
                                     for address in doc.get("addresses") or []}),
             "matched_addresses": len(matched_by_docket.get(docket["docket_number"], set())),
             "documents": docket["documents"]}
            for docket in dockets.values()
        ],
        "totals": {
            "dockets": len(dockets),
            "documents_total": sum(len(d["documents"]) for d in dockets.values()),
            "documents_available": sum(1 for d in dockets.values() for doc in d["documents"] if doc.get("filepath_local")),
            "documents_scanned": mined["documents_scanned"],
            "unique_addresses": len(addresses),
            "addresses_in_our_tables": len({(m["chain"], m["address"]) for m in matches}),
            "match_rows": len(matches),
            "cases_with_matches": len({m["docket_number"] for m in matches}),
        },
        "addresses": [
            {"address": meta["address"], "chain_hint": meta["chain_hint"],
             "documents": sorted(str(item) for item in meta.get("documents", []))}
            for meta in sorted(addresses.values(), key=lambda m: m["address"])
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    write_csv(args.output.with_name("court_docket_addresses.csv"), MATCH_FIELDS, matches)
    totals = report["totals"]
    print(f"dockets={totals['dockets']} docs_available={totals['documents_available']} "
          f"docs_scanned={totals['documents_scanned']} addresses={totals['unique_addresses']} "
          f"matches={totals['addresses_in_our_tables']}")


if __name__ == "__main__":
    main()
