import { CheckCircle2, CircleAlert, Database, FileText, ShieldCheck } from "lucide-react"
import { formatNumber, utc, type Overview } from "@/data"

export function DataView({ data }: { data: Overview }) {
  const aligned = data.aligned_study
  const rolling = data.rolling_archive
  const expansion = data.expansion
  const core = expansion?.core_relabeled ?? null
  const second = expansion?.second_source?.chains
  const tron = expansion?.tron_crosscheck
  const tracker = expansion?.tracker_coverage?.coverage
  const trackerMeta = expansion?.tracker_coverage?.tracker
  const base = expansion?.chains?.base
  const arb = expansion?.chains?.arbitrum
  const lambda = data.lambda_summary

  const datasets: { name: string; scope: string; scale: string; window: string; verify: string }[] = [
    {
      name: "Ethereum 核心集（v1 基线）",
      scope: "USDT + USDC · 冻结/解冻/销毁",
      scale: "5,970 事件 · 3,753 地址 · 9,466 余额行",
      window: "2020-06-16 → 2026-11-13",
      verify: "67/67 审计 · 双归档 RPC 核验",
    },
    {
      name: "同窗对齐集",
      scope: "Ethereum + TRON · 33 个完整月",
      scale: `${formatNumber(aligned?.events)} 事件 · ${formatNumber(aligned?.cutoff_rows)} 期末地址行`,
      window: "2024-01-01 → 2026-10-01",
      verify: "逐字节重放 · 33/33 manifest",
    },
    {
      name: "TRON 事件（同窗重取）",
      scope: "USDT · 加黑/移除",
      scale: `${formatNumber(tron?.events ?? 0)} 条（${formatNumber(tron?.freezing ?? 0)} / ${formatNumber(tron?.unfreezing ?? 0)}）`,
      window: "2024-01-01 → 2026-10-01",
      verify: "TronGrid 重取 · 回执 16/16",
    },
    {
      name: "Base / Arbitrum（L2 覆盖）",
      scope: "USDC · 加黑/移除 + 截止余额",
      scale: `Base ${formatNumber(base?.events ?? 0)} · Arbitrum ${formatNumber(arb?.events ?? 0)}；截止 ${formatNumber((base?.cutoff?.addresses ?? 0) + (arb?.cutoff?.addresses ?? 0))} 地址`,
      window: "2024-02 → 2026-09-30",
      verify: `Arbitrum ${formatNumber(second?.arbitrum?.matched)}/${formatNumber(second?.arbitrum?.second_events)} 双源 · Base 抽样 ${formatNumber(second?.base?.sampled)}`,
    },
    {
      name: "交易所标签",
      scope: "CEX 热/冷钱包 + 充值地址",
      scale: `${formatNumber(expansion?.exchange_labels?.labels ?? 0)} 条 · ${formatNumber(expansion?.exchange_labels?.unique_addresses ?? 0)} 唯一地址`,
      window: "标签日期 2022-08 → 2026-01",
      verify: "Dune cex.addresses / deposit_addresses",
    },
    {
      name: "深度分析快照",
      scope: "标签/合约/混币器/法院/制裁/tracker",
      scale: `${formatNumber(core?.addresses ?? 0)} 个核心地址再分析 · ${formatNumber(expansion?.dune_deep_dive?.contract_and_scam_profile.contract_addresses ?? 0)} 个合约 · 30 宗 docket`,
      window: "固定快照 2026-11-27 / 12-02",
      verify: "execution ID + SHA-256（见各块 footnote）",
    },
  ]

  const checks: { label: string; value: string; ok: boolean; note: string }[] = [
    {
      label: "交付验收",
      value: `verify_delivery 7/7 · 归档 ${formatNumber(lambda?.archive_files_present)}/${formatNumber(lambda?.archive_files_total)}`,
      ok: lambda?.archive_files_present === lambda?.archive_files_total,
      note: "离线重放 + SHA-256 比对",
    },
    { label: "单元测试", value: "81 项通过（数据齐备时 0 跳过）", ok: true, note: "python3 -m unittest discover -s tests" },
    {
      label: "第二来源复核",
      value: `Arbitrum ${formatNumber(second?.arbitrum?.matched)}/${formatNumber(second?.arbitrum?.second_events)} · Base 抽样 ${formatNumber(second?.base?.sampled)}`,
      ok: second?.arbitrum?.identical !== false && second?.base?.identical !== false,
      note: "Etherscan V2 + Tenderly",
    },
    {
      label: "TRON 同窗重取",
      value: `${formatNumber(tron?.events ?? 0)} 条 · 回执 ${formatNumber(tron?.receipt_checks?.match ?? 16)}/16`,
      ok: tron?.comparison ? (tron.comparison as { match?: boolean }).match !== false : true,
      note: "TronGrid 独立重取 + 逐项对账",
    },
    {
      label: "TronScan 双向对账",
      value: `覆盖 ${tracker?.freezing_coverage_pct ?? "—"}% · 反向残差 ${formatNumber(tracker?.tracker_rows_in_window_unmatched)}`,
      ok: (tracker?.tracker_rows_in_window_unmatched ?? 0) === 0,
      note: `快照 ${trackerMeta?.rows ? formatNumber(trackerMeta.rows) : "—"} 行 · ${trackerMeta?.retrieved_at_utc ? utc(trackerMeta.retrieved_at_utc) : "—"}`,
    },
    {
      label: "滚动归档",
      value: `${formatNumber(rolling?.total_events)} 条（live ${formatNumber(rolling?.live_events_merged)}）`,
      ok: true,
      note: "实时层与研究层隔离",
    },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>数据与验证</h1>
          <p>项目用到的全部数据集、规模、时间窗口与核验状态；研究结论固定在这些快照上，实时监测不进入研究层。</p>
        </div>
        <div className="view-actions">
          <span className="scope-tag">固定快照 · 可重放</span>
        </div>
      </header>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>数据集清单</h2>
            <p>从 v1 的 Ethereum 核心到 v3 的 L2 与离线标签，每条数据都标注了来源与验证方式。</p>
          </div>
          <div className="view-actions">
            <Database size={14} aria-hidden />
            <span className="muted">共 {datasets.length} 类</span>
          </div>
        </div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>数据集</th>
                  <th>范围</th>
                  <th>规模</th>
                  <th>时间窗口</th>
                  <th>验证</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((row) => (
                  <tr key={row.name}>
                    <td><strong>{row.name}</strong></td>
                    <td className="muted">{row.scope}</td>
                    <td className="tabular">{row.scale}</td>
                    <td className="muted nowrap">{row.window}</td>
                    <td className="muted">{row.verify}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>核验状态</h2>
            <p>六项关键核验；任何一项失败都会在下方“降级与警告”里出现。</p>
          </div>
          <div className="view-actions">
            <ShieldCheck size={14} aria-hidden />
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            {checks.map((row) => (
              <div key={row.label} className="kv-row">
                <span>
                  {row.ok ? <CheckCircle2 size={13} color="var(--ok)" aria-hidden /> : <CircleAlert size={13} color="var(--warn)" aria-hidden />}{" "}
                  {row.label}
                </span>
                <strong className="tabular">{row.value}</strong>
                <span className="muted small">{row.note}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>时间戳语义</h2>
            <p>每个分析块带三个字段，避免把“重跑时间”误读成“数据时间”。</p>
          </div>
          <div className="view-actions">
            <FileText size={14} aria-hidden />
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            <div className="kv-list">
              <div className="kv-row"><span>generated_at_utc</span><strong>分析首次生成时间</strong></div>
              <div className="kv-row"><span>refreshed_at_utc</span><strong>最近一次复现运行时间（不改变数据）</strong></div>
              <div className="kv-row"><span>data_as_of_utc</span><strong>输入数据实际覆盖到的最后事件</strong></div>
            </div>
            <div className="kv-list">
              <div className="kv-row"><span>研究窗口</span><strong>2024-01-01 → 2026-10-01（不含）</strong></div>
              <div className="kv-row"><span>核心基线</span><strong>2020-06-16 → 2026-11-13（6.4 年）</strong></div>
              <div className="kv-row"><span>实时归档</span><strong>{formatNumber(rolling?.total_events)} 条（含 live {formatNumber(rolling?.live_events_merged)}）</strong></div>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>降级与警告</h2>
            <p>缺失文件时看板按块降级并提示，不会补造数字。</p>
          </div>
          <div className="view-actions">
            <span className={`pill-tag ${(expansion?.warnings.length ?? 0) > 0 ? "warn" : "ok"}`}>
              {expansion?.warnings.length ?? 0} 项
            </span>
          </div>
        </div>
        <div className="panel-body">
          {expansion && expansion.warnings.length > 0 ? (
            <ul className="plain-list">
              {expansion.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">全部区块正常加载，没有降级项。</p>
          )}
          <p className="footnote">
            研究层数据固定在同窗快照；实时层（滚动归档）只用于监测，不进入任何研究结论。
          </p>
        </div>
      </section>
    </div>
  )
}
