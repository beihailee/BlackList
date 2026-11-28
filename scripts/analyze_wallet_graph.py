#!/usr/bin/env python3
"""Turn shared-counterparty edges into wallet clusters and validate them.

C1's last gap was transfer-graph clustering. The Dune query
``docs/dune-sql/wallet_graph_shared_counterparties.sql`` returns every
counterparty touched by at least two of our 105 freeze seeds inside their own
7-day pre-freeze window (OFAC 189 starts -> 94 addresses, 2026-10-29 cluster ->
11 addresses).

This script:

1. unions seeds that share a counterparty (disjoint sets);
2. labels the shared counterparties with our CEX table;
3. attributes seeds to sanctioned entities using the pinned OpenSanctions
   wallet table, then reports cluster "entity purity" as an external check -
   a graph cluster that is mostly Tornado Cash addresses is a true positive.

Usage::

    python3 scripts/analyze_wallet_graph.py
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from recon.observation import ROOT, write_csv, write_json
from recon.provenance import iso, stamps

SCHEMA_VERSION = "wallet_graph.v1"
ADDRESS_RE = re.compile(r"0x[0-9a-fA-F]{40}")
EDGE_FIELDS = ("counterparty seeds cohorts labeled_entity amount_token transfers").split()
DECIMALS = 6
TOP_COUNTERPARTIES = 5


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def token(raw: int) -> str:
    return str(Decimal(raw) / (Decimal(10) ** DECIMALS))


def load_seeds(path: Path) -> dict[str, dict]:
    """cohort + address -> earliest freeze time (dedupes dual-token episodes)."""
    seeds: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            address = (row.get("address") or "").lower()
            cohort = (row.get("cohort") or "").strip()
            stamp = (row.get("freeze_time_utc") or "").strip()
            if not address or not cohort:
                continue
            current = seeds.get(address)
            if current is None or stamp < current["freeze_time_utc"]:
                seeds[address] = {"address": address, "cohort": cohort, "freeze_time_utc": stamp}
    return seeds


def load_edges(path: Path) -> list[dict]:
    edges = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            raw_list = row.get("seed_list") or ""
            members = sorted({match.lower() for match in ADDRESS_RE.findall(raw_list)})
            if len(members) < 2:
                continue
            edges.append({
                "counterparty": (row.get("counterparty") or "").lower(),
                "seeds": int(row.get("seeds") or len(members)),
                "members": members,
                "cohorts": sorted({item.strip().strip("[]'\"") for item in (row.get("cohorts") or "").split(",") if item.strip(" []'\"")}),
                "amount_raw": int(row.get("amount_raw") or 0),
                "transfers": int(row.get("transfers") or 0),
            })
    return edges


def load_labels(path: Path) -> dict[str, str]:
    labels: dict[str, str] = {}
    if not path.is_file():
        return labels
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if (row.get("chain") or "") != "ethereum":
                continue
            address = (row.get("address") or "").lower()
            if address:
                labels.setdefault(address, row.get("entity") or "")
    return labels


def load_entities(path: Path) -> dict[str, str]:
    entities: dict[str, str] = {}
    if not path.is_file():
        return entities
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if (row.get("address_type") or "") != "evm":
                continue
            address = (row.get("address") or "").lower()
            caption = (row.get("holder_caption") or "").strip()
            if not caption:
                raw = (row.get("caption") or "").strip()
                caption = raw if raw and not raw.lower().startswith("0x") else ""
            if address and caption:
                entities.setdefault(address, caption)
    return entities


class DisjointSet:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def build_clusters(seeds: dict[str, dict], edges: list[dict], labels: dict[str, str],
                   entities: dict[str, str]) -> tuple[list[dict], dict]:
    dsu = DisjointSet()
    for address in seeds:
        dsu.parent[address] = address
    for edge in edges:
        members = [member for member in edge["members"] if member in seeds]
        for member in members[1:]:
            dsu.union(members[0], member)
    grouped: dict[str, list[str]] = defaultdict(list)
    for address in seeds:
        grouped[dsu.find(address)].append(address)

    clusters = []
    clustered = 0
    purities = []
    for members in grouped.values():
        if len(members) < 2:
            continue
        clustered += len(members)
        member_set = set(members)
        related = [edge for edge in edges if member_set.intersection(edge["members"])]
        labelled = Counter(labels.get(edge["counterparty"], "") for edge in related if labels.get(edge["counterparty"]))
        captions = Counter(entities[member] for member in members if member in entities)
        captioned = sum(captions.values())
        dominant, dominant_count = (captions.most_common(1)[0] if captions else ("", 0))
        purity = round(dominant_count / captioned, 3) if captioned else None
        if purity is not None:
            purities.append(purity)
        clusters.append({
            "members": len(members),
            "cohorts": dict(Counter(seeds[member]["cohort"] for member in members)),
            "shared_counterparties": len(related),
            "labelled_shared_counterparties": sum(labelled.values()),
            "top_counterparties": [
                {"address": edge["counterparty"], "seeds": edge["seeds"],
                 "label": labels.get(edge["counterparty"], ""), "amount_token": token(edge["amount_raw"])}
                for edge in sorted(related, key=lambda item: (-item["seeds"], -item["amount_raw"]))[:TOP_COUNTERPARTIES]
            ],
            "dominant_entity": dominant,
            "entity_purity": purity,
            "captioned_members": captioned,
            "entities": dict(captions),
            "member_addresses": sorted(members),
        })
    clusters.sort(key=lambda item: (-item["members"], -item["shared_counterparties"]))
    totals = {
        "clusters": len(clusters),
        "clustered_seeds": clustered,
        "unclustered_seeds": len(seeds) - clustered,
        "clusters_with_entity": sum(1 for cluster in clusters if cluster["dominant_entity"]),
        "captioned_seeds": sum(1 for cluster in clusters for member in cluster["member_addresses"] if member in entities),
        "mean_entity_purity": round(sum(purities) / len(purities), 3) if purities else None,
    }
    return clusters, totals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path,
                        default=ROOT / "data/observations/expansion/wallet_graph_shared_counterparties.csv")
    parser.add_argument("--seeds", type=Path,
                        default=ROOT / "data/observations/expansion/exchange_outflows.csv")
    parser.add_argument("--labels", type=Path, default=ROOT / "data/raw/exchange_labels/exchange_labels.csv")
    parser.add_argument("--sanctions", type=Path,
                        default=ROOT / "data/raw/sanctions/sanctions_crypto_wallets.csv")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/observations/expansion/wallet_graph.json")
    parser.add_argument("--execution-id", default="")
    parser.add_argument("--exclude-seeds", default="",
                        help="逗号分隔的种子地址；交易所热钱包等 hub 可剔除后再聚类")
    args = parser.parse_args()
    seeds = load_seeds(args.seeds)
    excluded = {item.strip().lower() for item in args.exclude_seeds.split(",") if item.strip()}
    if excluded:
        seeds = {address: seed for address, seed in seeds.items() if address not in excluded}
    edges = load_edges(args.edges)
    if excluded:
        edges = [{**edge, "members": [member for member in edge["members"] if member not in excluded]}
                 for edge in edges]
        edges = [{**edge, "seeds": len(edge["members"])} for edge in edges if len(edge["members"]) >= 2]
    labels = load_labels(args.labels)
    entities = load_entities(args.sanctions)
    clusters, totals = build_clusters(seeds, edges, labels, entities)
    data_as_of = iso(max((seed["freeze_time_utc"] for seed in seeds.values() if seed["freeze_time_utc"]), default=None))
    report = {
        "schema_version": SCHEMA_VERSION,
        **stamps(args.output, data_as_of),
        "decimals": DECIMALS,
        "window": "冻结前 7 天（每个种子独立窗口）",
        "excluded_seeds": sorted(excluded),
        "seeds": {"total": len(seeds),
                  "ofac_matched_starts": sum(1 for item in seeds.values() if item["cohort"] == "ofac_matched_starts"),
                  "oct29_2026_cluster": sum(1 for item in seeds.values() if item["cohort"] == "oct29_2026_cluster")},
        "shared_counterparties": len(edges),
        "totals": totals,
        "clusters": clusters,
        "source": {"edges_csv": str(args.edges), "sha256": sha256(args.edges),
                   "query": "docs/dune-sql/wallet_graph_shared_counterparties.sql",
                   "execution_id": args.execution_id,
                   "labels": str(args.labels), "entities": str(args.sanctions)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    write_csv(args.output.with_name("wallet_graph_edges.csv"), EDGE_FIELDS, [
        {"counterparty": edge["counterparty"], "seeds": edge["seeds"],
         "cohorts": "|".join(edge["cohorts"]), "labeled_entity": labels.get(edge["counterparty"], ""),
         "amount_token": token(edge["amount_raw"]), "transfers": edge["transfers"]}
        for edge in edges
    ])
    print(f"seeds={len(seeds)} shared_cp={len(edges)} clusters={totals['clusters']} "
          f"clustered={totals['clustered_seeds']} purity={totals['mean_entity_purity']}")
    for cluster in clusters[:5]:
        print(f"  cluster({cluster['members']}): {cluster['dominant_entity'] or '未标注'} "
              f"purity={cluster['entity_purity']} shared_cp={cluster['shared_counterparties']}")


if __name__ == "__main__":
    main()
