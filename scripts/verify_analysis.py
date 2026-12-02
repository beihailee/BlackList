#!/usr/bin/env python3
"""Verify the fixed study layer: re-run every offline analysis from pinned inputs.

Design contract: the research conclusions are frozen on the aligned study window
(2024-01-01 → 2026-10-01). The live pipeline (``monitor_ethereum.py`` /
``monitor_tron.py``) only collects *new events* for monitoring; those events never
enter these analyses. So this script is a **reproducibility check**, not an
incremental refresh: it re-runs the offline steps in dependency order from the
same pinned inputs, records before/after SHA-256 (and a stamp-free diff so a
timestamp-only change is visible), and rebuilds ``expansion/overview.json`` so the
dashboard matches the code.

Network-only steps (issuer RPC scans, CourtListener, TronScan snapshot, Dune
executions, contract-target audit) are intentionally not included; they are
listed in the report as skipped so the boundary is explicit.

Usage::

    python3 scripts/verify_analysis.py                 # re-run all offline analyses (no archive write)
    python3 scripts/verify_analysis.py --dry-run       # show the plan only
    python3 scripts/verify_analysis.py --merge         # also fold live events into the rolling archive
    python3 scripts/verify_analysis.py --only sanctions,tracker
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/observations/expansion/verify_report.json"
GRAPH_EXCLUDE_SEEDS = "0x28c6c06298d514db089934071355e5743bf21d60"
STAMP_KEYS = {"generated_at_utc", "refreshed_at_utc", "data_as_of_utc", "data_as_of_by_chain"}

NETWORK_STEPS = (
    ("ofac_outflows / high_impact_outflows", "需要 Ethereum RPC（逐地址余额/日志）"),
    ("contract_targets", "需要逐地址 eth_getCode（RPC）"),
    ("court_dockets", "需要 CourtListener API（有磁盘缓存）"),
    ("sanctions_wallets", "需要下载 OpenSanctions 快照"),
    ("tracker_snapshot", "需要 TronScan API"),
    ("dune_sql", "需要 Dune 执行（定向流出/敏感性/图聚类的上游 CSV）"),
)


@dataclass
class Step:
    name: str
    title: str
    command: list[str]
    requires: list[str] = field(default_factory=list)
    produces: str = ""
    optional: bool = False
    skip_reason: str = ""


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def normalized_json(path: Path) -> str | None:
    """JSON content without the provenance stamps, for data-vs-timestamp diffs."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    def strip(value):
        if isinstance(value, dict):
            return {key: strip(item) for key, item in value.items() if key not in STAMP_KEYS}
        if isinstance(value, list):
            return [strip(item) for item in value]
        return value
    return json.dumps(strip(data), sort_keys=True, ensure_ascii=False)


def output_stamps(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: data.get(key) for key in ("generated_at_utc", "refreshed_at_utc", "data_as_of_utc") if data.get(key)}


def existing_execution_id(path: str) -> str:
    """Reuse the provenance already recorded in a previous run of the step."""
    try:
        data = json.loads((ROOT / path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if isinstance(data, dict):
        if data.get("execution_id"):
            return str(data["execution_id"])
        source = data.get("source") or {}
        if isinstance(source, dict) and source.get("execution_id"):
            return str(source["execution_id"])
    return ""


def build_steps() -> list[Step]:
    graph_exec = existing_execution_id("data/observations/expansion/wallet_graph.json")
    sensitivity_exec = existing_execution_id("data/observations/expansion/outflow_window_sensitivity.meta.json")
    return [
        Step(
            "merge", "归档合并（实时监控 → 滚动归档）",
            ["scripts/merge_live_archive.py", "--write"],
            requires=["data/observations/ethereum/events.csv"],
            produces="data/observations/archive/merged_events.csv",
            optional=True,
        ),
        Step(
            "clusters", "聚类与 tracker 审计（批量/时间/跨发行人/合约目标）",
            ["scripts/analyze_clusters_and_discrepancies.py"],
            requires=[
                "data/recon/core_64c8c7f9452291663926113a2b1ecc20/events.csv",
                "data/observations/aligned-study/events.csv",
                "data/derived/d2_population_full.csv",
            ],
            produces="data/observations/extensions/wallet_cluster_and_tracker_audit.json",
        ),
        Step(
            "sanctions", "多名单制裁匹配（OpenSanctions 地址级）",
            ["scripts/compare_sanctions_lists.py"],
            requires=[
                "data/raw/sanctions/sanctions_crypto_wallets.csv",
                "data/observations/ethereum-study/ethereum-logs.json",
                "data/observations/tron-aligned/events.csv",
            ],
            produces="data/observations/expansion/sanctions_multi_list.json",
        ),
        Step(
            "tracker", "TronScan tracker 覆盖对账（固定快照双向）",
            ["scripts/compare_tracker_coverage.py"],
            requires=[
                "data/observations/tron-aligned/events.csv",
                "data/observations/tron-aligned/summary.json",
                "data/observations/trackers/tronscan_blacklist_*.json",
            ],
            produces="data/observations/expansion/tracker_coverage.json",
        ),
        Step(
            "graph", "转账图聚类（共同对手方 + 实体纯度）",
            ["scripts/analyze_wallet_graph.py", "--exclude-seeds", GRAPH_EXCLUDE_SEEDS]
            + (["--execution-id", graph_exec] if graph_exec else []),
            requires=[
                "data/observations/expansion/wallet_graph_shared_counterparties.csv",
                "data/observations/expansion/exchange_outflows.csv",
                "data/raw/exchange_labels/exchange_labels.csv",
                "data/raw/sanctions/sanctions_crypto_wallets.csv",
            ],
            produces="data/observations/expansion/wallet_graph.json",
        ),
        Step(
            "sensitivity", "流出窗口敏感性（6h→30d）",
            ["scripts/analyze_outflow_window_sensitivity.py"]
            + (["--execution-id", sensitivity_exec] if sensitivity_exec else []),
            requires=["data/observations/expansion/outflow_window_sensitivity.csv"],
            produces="data/observations/expansion/outflow_window_sensitivity.json",
        ),
        Step(
            "overview", "扩展层 overview 重建（看板 API 缓存）",
            ["scripts/expansion_overview.py", "--write"],
            requires=["data/observations/expansion/wallet_graph.json"],
            produces="data/observations/expansion/overview.json",
        ),
    ]


def expand_glob(pattern: str) -> list[Path]:
    return sorted(ROOT.glob(pattern))


def missing_inputs(step: Step) -> list[str]:
    missing = []
    for pattern in step.requires:
        if not expand_glob(pattern):
            missing.append(pattern)
    return missing


def select_steps(steps: list[Step], only: str, skip: str) -> list[Step]:
    wanted = {item.strip() for item in only.split(",") if item.strip()}
    unwanted = {item.strip() for item in skip.split(",") if item.strip()}
    if wanted:
        unknown = wanted - {step.name for step in steps}
        if unknown:
            raise SystemExit(f"unknown step(s) in --only: {', '.join(sorted(unknown))}")
    selected = []
    for step in steps:
        if wanted and step.name not in wanted:
            continue
        if step.name in unwanted:
            continue
        selected.append(step)
    return selected


def run_step(step: Step, dry_run: bool, timeout: int) -> dict:
    output = ROOT / step.produces if step.produces else None
    before = sha256(output) if output else None
    before_norm = normalized_json(output) if output and output.suffix == ".json" else None
    record = {
        "name": step.name, "title": step.title, "command": " ".join(step.command),
        "status": "pending", "reason": "", "seconds": 0.0,
        "sha256_before": before, "sha256_after": None, "changed": None,
        "data_changed": None, "stamps": {},
        "tail": "",
    }
    missing = missing_inputs(step)
    if missing:
        record.update(status="skipped", reason=f"缺少输入：{', '.join(missing)}")
        return record
    if dry_run:
        record.update(status="would_run")
        return record
    started = time.time()
    try:
        completed = subprocess.run(
            [sys.executable, *step.command], cwd=ROOT,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        record.update(status="failed", reason=f"超时（>{timeout}s）", seconds=time.time() - started)
        return record
    record["seconds"] = round(time.time() - started, 2)
    after = sha256(output) if output else None
    record["sha256_after"] = after
    record["changed"] = (before != after) if before and after else None
    if output and output.suffix == ".json":
        after_norm = normalized_json(output)
        if before_norm is not None and after_norm is not None:
            record["data_changed"] = before_norm != after_norm
        record["stamps"] = output_stamps(output)
    elif record["changed"] is not None:
        record["data_changed"] = record["changed"]
    output = (completed.stdout or "") + (completed.stderr or "")
    record["tail"] = "\n".join(output.strip().splitlines()[-3:])
    if completed.returncode != 0:
        record.update(status="failed", reason=f"退出码 {completed.returncode}")
    else:
        record.update(status="ran")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default="", help="只验证指定步骤（逗号分隔）")
    parser.add_argument("--skip", default="", help="跳过指定步骤（逗号分隔）")
    parser.add_argument("--merge", action="store_true",
                        help="把实时事件并入滚动归档（默认不做：验证不应改变监测层数据）")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    parser.add_argument("--timeout", type=int, default=900, help="单步超时秒数")
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args(argv)

    steps = build_steps()
    if not args.merge:
        steps = [step for step in steps if step.name != "merge"]
    steps = select_steps(steps, args.only, args.skip)

    print(f"验证固定研究层（{len(steps)} 步；不引入新事件）")
    results = []
    failed = 0
    for step in steps:
        result = run_step(step, args.dry_run, args.timeout)
        results.append(result)
        marker = {"ran": "✓", "skipped": "–", "failed": "✗", "would_run": "·", "pending": "?"}[result["status"]]
        if result["status"] == "would_run":
            detail = "将执行"
        elif result["status"] == "skipped":
            detail = result["reason"]
        elif result["status"] == "failed":
            detail = result["reason"]
        else:
            if not result["changed"]:
                detail = f"{result['seconds']}s，结果未变"
            elif result["data_changed"] is False:
                detail = f"{result['seconds']}s，仅时间戳变化"
            else:
                detail = f"{result['seconds']}s，数据有变化"
        print(f"  {marker} {step.name:12s} {step.title[:34]:34s} {detail}")
        if result["status"] == "failed":
            failed += 1

    report = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dry_run": args.dry_run,
        "steps": results,
        "summary": {
            "total": len(results),
            "ran": sum(1 for item in results if item["status"] == "ran"),
            "skipped": sum(1 for item in results if item["status"] == "skipped"),
            "failed": failed,
        },
        "network_skipped": [{"step": name, "reason": reason} for name, reason in NETWORK_STEPS],
    }
    if not args.dry_run:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\n报告：{args.report.relative_to(ROOT)}")
    print(f"汇总：ran={report['summary']['ran']} skipped={report['summary']['skipped']} failed={failed}")
    print("未包含的联网步骤：" + "；".join(f"{name}（{reason}）" for name, reason in NETWORK_STEPS))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
