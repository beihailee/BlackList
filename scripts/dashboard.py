"""Serve the local research dashboard and optionally supervise both collectors."""
from __future__ import annotations

import argparse
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
import sys
import webbrowser
from urllib.parse import parse_qs, urlsplit

from build_study import OBSERVATIONS, build
from expansion_overview import build as build_expansion
from merge_live_archive import MERGED_FIELDS, build_merged
from recon.explorer import featured_addresses, lookup_query
from recon.observation import ROOT, json_file, utc_now

COLLECTORS = {"ethereum": "monitor_ethereum.py", "tron": "monitor_tron.py"}
SUMMARY_PATHS = {"ethereum": "ethereum", "tron": "tron-live"}
STATIC = {
    "/": ("dashboard/dist/index.html", "text/html; charset=utf-8"),
    "/assets/dashboard.css": ("dashboard/dist/assets/dashboard.css", "text/css; charset=utf-8"),
    "/assets/dashboard.js": ("dashboard/dist/assets/dashboard.js", "application/javascript; charset=utf-8"),
    "/study_counts.csv": ("data/observations/comparison/study_counts.csv", "text/csv; charset=utf-8"),
    "/usdt_chain_comparison.csv": ("data/observations/comparison/usdt_chain_comparison.csv", "text/csv; charset=utf-8"),
    "/binance_coverage.csv": ("data/observations/comparison/binance_coverage.csv", "text/csv; charset=utf-8"),
    "/binance_matches.csv": ("data/observations/comparison/binance_matches.csv", "text/csv; charset=utf-8"),
    "/monthly_trends.csv": ("data/observations/review/monthly_trends.csv", "text/csv; charset=utf-8"),
    "/cutoff_concentration.csv": ("data/observations/review/cutoff_concentration.csv", "text/csv; charset=utf-8"),
    "/docs/aligned-study.md": ("docs/aligned-study.md", "text/plain; charset=utf-8"),
    "/study-events.csv": ("data/observations/aligned-study/events.csv", "text/csv; charset=utf-8"),
    "/study-monthly.csv": ("data/observations/aligned-study/monthly.csv", "text/csv; charset=utf-8"),
    "/study-cutoff.csv": ("data/observations/aligned-study/cutoff_addresses.csv", "text/csv; charset=utf-8"),
    "/aligned-study-manifest.json": ("data/observations/aligned-study/manifest.json", "application/json; charset=utf-8"),
    "/docs/review-data.md": ("docs/review-data.md", "text/plain; charset=utf-8"),
    "/docs/final-report.html": ("docs/final-report.html", "text/html; charset=utf-8"),
    "/docs/report.css": ("docs/report.css", "text/css; charset=utf-8"),
    "/data/observations/comparison/binance_verification.json": (
        "data/observations/comparison/binance_verification.json", "application/json; charset=utf-8"
    ),
    "/archive-comparison.csv": (
        "data/recon/compare_9f973ff43a20c53a9fdf9bfac13675be/comparison.csv", "text/csv; charset=utf-8"
    ),
    "/archive-differences.csv": (
        "data/recon/compare_9f973ff43a20c53a9fdf9bfac13675be/differences.csv", "text/csv; charset=utf-8"
    ),
    "/archive-sensitivity.csv": (
        "data/recon/compare_9f973ff43a20c53a9fdf9bfac13675be/sensitivity.csv", "text/csv; charset=utf-8"
    ),
    "/archive-timing-gaps.csv": (
        "data/recon/restrict_4c003f027d634313a28140234c40a510/timing_gaps.csv", "text/csv; charset=utf-8"
    ),
    "/archive-manual-signoff.csv": (
        "data/derived/manual_signoff_sample.csv", "text/csv; charset=utf-8"
    ),
    "/archive-dataset-audit.json": (
        "data/derived/dataset_audit.json", "application/json; charset=utf-8"
    ),
    "/extensions-ofac-outflows.csv": (
        "data/observations/extensions/ofac_pre_freeze_outflows.csv", "text/csv; charset=utf-8"
    ),
    "/extensions-high-impact-outflows.csv": (
        "data/observations/extensions/high_impact_pre_freeze_outflows.csv", "text/csv; charset=utf-8"
    ),
    "/extensions-contract-targets.csv": (
        "data/observations/extensions/contract_targets.csv", "text/csv; charset=utf-8"
    ),
    "/extensions-cluster-tracker-audit.json": (
        "data/observations/extensions/wallet_cluster_and_tracker_audit.json", "application/json; charset=utf-8"
    ),
    "/extensions-court-filings.csv": (
        "data/observations/extensions/court_filings_and_disclosures.csv", "text/csv; charset=utf-8"
    ),
    "/rolling-checkpoint.json": (
        "data/observations/archive/rolling_checkpoint.json", "application/json; charset=utf-8"
    ),
    "/expansion-overview.json": (
        "data/observations/expansion/overview.json", "application/json; charset=utf-8"
    ),
    "/base-events.csv": ("data/observations/base/events.csv", "text/csv; charset=utf-8"),
    "/arbitrum-events.csv": ("data/observations/arbitrum/events.csv", "text/csv; charset=utf-8"),
    "/base-cutoff-balances.csv": ("data/observations/base/cutoff_balances.csv", "text/csv; charset=utf-8"),
    "/arbitrum-cutoff-balances.csv": ("data/observations/arbitrum/cutoff_balances.csv", "text/csv; charset=utf-8"),
    "/exchange-labels.csv": ("data/raw/exchange_labels/exchange_labels.csv", "text/csv; charset=utf-8"),
    "/exchange-outflows.csv": (
        "data/observations/expansion/exchange_outflows.csv", "text/csv; charset=utf-8"
    ),
    "/tron-aligned-events.csv": ("data/observations/tron-aligned/events.csv", "text/csv; charset=utf-8"),
    "/wallet-graph.json": (
        "data/observations/expansion/wallet_graph.json", "application/json; charset=utf-8"
    ),
    "/wallet-graph-edges.csv": (
        "data/observations/expansion/wallet_graph_edges.csv", "text/csv; charset=utf-8"
    ),
    "/docs/wallet-graph-clustering.md": ("docs/wallet-graph-clustering.md", "text/plain; charset=utf-8"),
    "/outflow-sensitivity.json": (
        "data/observations/expansion/outflow_window_sensitivity.json", "application/json; charset=utf-8"
    ),
    "/outflow-sensitivity.csv": (
        "data/observations/expansion/outflow_window_sensitivity.csv", "text/csv; charset=utf-8"
    ),
    "/docs/outflow-window-sensitivity.md": (
        "docs/outflow-window-sensitivity.md", "text/plain; charset=utf-8"
    ),
    "/court-dockets.json": (
        "data/observations/expansion/court_dockets.json", "application/json; charset=utf-8"
    ),
    "/court-docket-addresses.csv": (
        "data/observations/expansion/court_docket_addresses.csv", "text/csv; charset=utf-8"
    ),
    "/docs/court-dockets.md": ("docs/court-dockets.md", "text/plain; charset=utf-8"),
    "/sanctions-multi-list.json": (
        "data/observations/expansion/sanctions_multi_list.json", "application/json; charset=utf-8"
    ),
    "/sanctions-multi-list-matches.csv": (
        "data/observations/expansion/sanctions_multi_list_matches.csv", "text/csv; charset=utf-8"
    ),
    "/docs/sanctions-multi-list.md": ("docs/sanctions-multi-list.md", "text/plain; charset=utf-8"),
    "/tracker-coverage.json": (
        "data/observations/expansion/tracker_coverage.json", "application/json; charset=utf-8"
    ),
    "/tracker-coverage-evidence.csv": (
        "data/observations/expansion/tracker_coverage_evidence.csv", "text/csv; charset=utf-8"
    ),
    "/docs/tracker-coverage.md": ("docs/tracker-coverage.md", "text/plain; charset=utf-8"),
    "/second-source-differences.csv": (
        "data/observations/expansion/second_source/differences.csv", "text/csv; charset=utf-8"
    ),
    "/second-source-comparison.json": (
        "data/observations/expansion/second_source/comparison.json", "application/json; charset=utf-8"
    ),
    "/docs/second-source-verification.md": (
        "docs/second-source-verification.md", "text/plain; charset=utf-8"
    ),
    "/tron-receipt-sample.csv": ("data/observations/tron-aligned/receipt_sample.csv", "text/csv; charset=utf-8"),
    "/tron-aligned-summary.json": ("data/observations/tron-aligned/summary.json", "application/json; charset=utf-8"),
    "/docs/expansion-dashboard.md": ("docs/expansion-dashboard.md", "text/plain; charset=utf-8"),
    "/docs/base-arbitrum-cutoff-balances.md": (
        "docs/base-arbitrum-cutoff-balances.md", "text/plain; charset=utf-8"
    ),
    "/docs/exchange-outflow.md": ("docs/exchange-outflow.md", "text/plain; charset=utf-8"),
    "/docs/tron-grid-verification.md": ("docs/tron-grid-verification.md", "text/plain; charset=utf-8"),
    "/docs/dune-worklog.md": ("docs/dune-worklog.md", "text/plain; charset=utf-8"),
}

for document in ("study-scope.md", "definitions.md", "validation-table.md",
                 "restricted-subset-analyses.md", "issuer-comparison.md",
                 "cross-chain-usdt-balances.md", "known-issues.md",
                 "adr/0002-entity-level-designation-dates.md",
                 "delivery.md", "delivery-review.md", "data-dictionary.md", "../DATASET.md"):
    source = (Path("docs") / document) if document != "../DATASET.md" else Path("DATASET.md")
    STATIC[f"/{source.as_posix()}"] = (source.as_posix(), "text/plain; charset=utf-8")
for table in ("usdt_chain_comparison.csv", "binance_matches.csv"):
    source = f"data/observations/comparison/{table}"
    STATIC[f"/{source}"] = (source, "text/csv; charset=utf-8")



def _read_csv_rows(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_archive_baseline():
    comp_rows = _read_csv_rows(ROOT / "data/recon/compare_9f973ff43a20c53a9fdf9bfac13675be/comparison.csv")
    timing_rows = _read_csv_rows(ROOT / "data/recon/restrict_4c003f027d634313a28140234c40a510/timing_gaps.csv")
    signoff_rows = _read_csv_rows(ROOT / "data/derived/manual_signoff_sample.csv")
    audit_path = ROOT / "data/derived/dataset_audit.json"
    if not comp_rows or not timing_rows:
        return None
    metrics = {}
    for row in comp_rows:
        metrics.setdefault(row["metric_id"], {})[row["issuer"]] = {
            "label": row.get("metric_label", ""),
            "value": row.get("value", ""),
            "status": row.get("status", ""),
            "scope": row.get("coverage_scope", ""),
        }
    timing = {}
    for row in timing_rows:
        timing.setdefault(row["issuer"], {})[row["metric_id"]] = {
            "value": row.get("value", ""),
            "numerator": row.get("numerator", ""),
            "denominator": row.get("denominator", ""),
        }
    audit_summary = None
    if audit_path.is_file():
        audit = json_file(audit_path)
        checks = audit.get("checks", [])
        audit_summary = {
            "total": audit.get("total") or audit.get("total_checks") or len(checks),
            "passed": audit.get("passed") or audit.get("passed_checks") or sum(1 for c in checks if c.get("passed") or c.get("status") == "pass"),
        }
    manifest = json_file(ROOT / "dataset_manifest.json")
    data_files = [f for f in manifest.get("files", []) if f["path"].startswith("data/")]
    present_files = sum(1 for f in data_files if (ROOT / f["path"]).is_file())
    return {
        "window_start_block": manifest["scope"]["observation_start_block"],
        "window_cutoff_block": manifest["scope"]["study_cutoff_block"],
        "manifest_data_files_present": present_files,
        "manifest_data_files_total": len(data_files),
        "signoff_total": len(signoff_rows),
        "signoff_matched": sum(1 for r in signoff_rows if r.get("decision") == "match"),
        "audit": audit_summary,
        "metrics": metrics,
        "timing": timing,
    }


EMPTY_COVERAGE = {"wallets": 0, "logs_scanned": 0, "matched_logs": 0, "matched_wallets": 0}


def _study_data():
    path = OBSERVATIONS / "comparison" / "study.json"
    if path.is_file():
        return json_file(path)
    return {
        "window_start": "", "window_end_exclusive": "", "history": [], "cases": [],
        "binance_coverage": {"ethereum": dict(EMPTY_COVERAGE), "tron": dict(EMPTY_COVERAGE)},
    }


def overview(workers, interval):
    analysis = OBSERVATIONS / "review" / "analysis.json"
    aligned_path = OBSERVATIONS / "aligned-study" / "summary.json"
    aligned_data = json_file(aligned_path) if aligned_path.is_file() else None
    study_data = _study_data()
    live = {
        chain: {
            "summary": json_file(path) if (path := OBSERVATIONS / directory / "summary.json").is_file() else None,
            "worker_active": chain in workers and workers[chain].poll() is None,
        }
        for chain, directory in SUMMARY_PATHS.items()
    }
    archive = load_archive_baseline()
    ext_dir = OBSERVATIONS / "extensions"
    ofac_outflows_path = ext_dir / "ofac_pre_freeze_outflows_summary.json"
    high_impact_path = ext_dir / "high_impact_pre_freeze_outflows_summary.json"
    contract_targets_path = ext_dir / "contract_targets_summary.json"
    cluster_tracker_path = ext_dir / "wallet_cluster_and_tracker_audit.json"
    court_filings_path = ext_dir / "court_filings_and_disclosures.csv"
    rolling = build_merged(write=False)["checkpoint"]
    try:
        expansion = build_expansion()
    except (OSError, ValueError):
        expansion = None
    live_delta = rolling["live_events_merged"]
    return {
        "served_at": utc_now(), "interval_seconds": interval,
        "analysis": json_file(analysis) if analysis.is_file() else None,
        "aligned_study": aligned_data,
        "study": study_data,
        "archive_baseline": archive,
        "rolling_archive": rolling,
        "ofac_outflows": json_file(ofac_outflows_path) if ofac_outflows_path.is_file() else None,
        "high_impact_outflows": json_file(high_impact_path) if high_impact_path.is_file() else None,
        "contract_targets": json_file(contract_targets_path) if contract_targets_path.is_file() else None,
        "cluster_tracker_audit": json_file(cluster_tracker_path) if cluster_tracker_path.is_file() else None,
        "court_filings": _read_csv_rows(court_filings_path),
        "expansion": expansion,
        "featured_addresses": featured_addresses(),
        "lambda_summary": {
            "aligned_events": aligned_data["events"] if aligned_data else 0,
            "aligned_cutoff_rows": aligned_data["cutoff_rows"] if aligned_data else 0,
            "historical_events": sum(row["logs"] for row in study_data.get("history", [])),
            "rolling_total_events": rolling["total_events"],
            "archive_files_present": archive["manifest_data_files_present"] if archive else 0,
            "archive_files_total": archive["manifest_data_files_total"] if archive else 0,
            "live_delta_events": live_delta,
            "live_balances_captured": rolling["live_balances_captured"],
            "watchlist_alert_count": len(rolling["live_watchlist_alerts"]),
        },
        "live": live,
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == "/api/overview":
            try:
                payload = json.dumps(overview(self.server.workers, self.server.interval), ensure_ascii=False).encode()
            except (OSError, ValueError):
                self.send_error(503, "Dashboard data unavailable")
                return
            self.send_content(payload, "application/json; charset=utf-8")
        elif path == "/api/lookup":
            q = parse_qs(parsed.query).get("q", [""])[0]
            try:
                payload = json.dumps(lookup_query(q), ensure_ascii=False).encode()
            except (OSError, ValueError):
                self.send_error(500, "Lookup failed")
                return
            self.send_content(payload, "application/json; charset=utf-8")
        elif path == "/merged-live-events.csv":
            try:
                rows = build_merged(write=False)["rows"]
                buf = io.StringIO()
                writer = csv.DictWriter(buf, fieldnames=MERGED_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
                payload = buf.getvalue().encode("utf-8")
            except (OSError, ValueError):
                self.send_error(503, "Merged archive unavailable")
                return
            self.send_content(payload, "text/csv; charset=utf-8")
        elif path in STATIC:
            filename, mime = STATIC[path]
            try:
                payload = (ROOT / filename).read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_content(payload, mime)
        else:
            self.send_error(404)

    def send_content(self, data, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        if len(args) > 1 and str(args[1]) != "200":
            super().log_message(format, *args)


def workers_start(workers, interval=None):
    for chain, script in COLLECTORS.items():
        cmd = [sys.executable, str(ROOT / "scripts" / script)]
        if interval is not None:
            cmd.extend(["--interval", str(interval)])
        workers[chain] = subprocess.Popen(cmd, cwd=ROOT)


def workers_stop(workers):
    for worker in workers.values():
        if worker.poll() is None:
            worker.terminate()
    for worker in workers.values():
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="serve and start both polling workers")
    mode.add_argument("--sync-once", action="store_true", help="run each collector once and exit")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--interval", type=int, default=120)
    parser.add_argument("--open", action="store_true", help="open the dashboard in the default browser")
    args = parser.parse_args()
    if args.interval < 1 or not 1 <= args.port <= 65535:
        parser.error("invalid port or interval")
    try:
        build()
    except (OSError, ValueError) as exc:
        # 固定研究快照缺失时仍然启动：/api/overview 已按块降级，扩展层与实时区块可独立查看。
        print(f"warning: 研究快照未加载（{exc}）；跨链对比与深度实证将显示为空。"
              "完整快照见 docs/delivery.md。", file=sys.stderr, flush=True)
    workers = {}
    try:
        if args.sync_once:
            workers_start(workers)
            return int(any([worker.wait() != 0 for worker in workers.values()]))
        with ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler) as server:
            server.workers = workers
            server.interval = args.interval
            if args.live:
                workers_start(workers, args.interval)
            url = f"http://127.0.0.1:{args.port}"
            print(f"BlackList Observatory  {url}", flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        workers_stop(workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
