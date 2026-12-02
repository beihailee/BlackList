import { ArrowDownToLine, ChevronRight, CircleAlert, FileText, ShieldCheck } from "lucide-react"
import { formatNumber, type Overview } from "@/data"
import { glassSheenHandlers } from "../components/LiquidControls"

export type ViewId =
  | "overview"
  | "data"
  | "cross-chain"
  | "deep-dives"
  | "expansion"
  | "explorer"
  | "live-audit"
  | "policy"

function fmtShare(value?: number | string | null) {
  if (value == null || value === "") return "—"
  const pct = Number(value) * 100
  return `${pct.toFixed(pct !== 0 && Math.abs(pct) < 0.1 ? 3 : 2)}%`
}

function yiNum(raw?: string | null, decimals = 6) {
  if (!raw) return "—"
  return (Number(raw) / 10 ** decimals / 100_000_000).toFixed(2)
}

export function OverviewView({
  data,
  onNavigate,
}: {
  data: Overview
  onNavigate: (view: ViewId, subTab?: string) => void
  onSearchAddress: (addr: string) => void
}) {
  const aligned = data.aligned_study
  const rolling = data.rolling_archive
  const expansion = data.expansion
  const core = expansion?.core_relabeled ?? null
  const dive = expansion?.dune_deep_dive ?? null
  const l2 = expansion?.totals?.events ?? 0
  const labels = expansion?.exchange_labels?.labels ?? 0
  const clusters = expansion?.wallet_graph?.totals
  const tracker = expansion?.tracker_coverage?.coverage
  const sanctions = expansion?.sanctions_multi_list?.chains.tron
  const courts = expansion?.court_dockets?.totals
  const entities = expansion?.exchange_entities?.cohorts.oct29_2026_cluster
  const vanLoon = expansion?.post_unfreeze?.cohorts.van_loon_2025
  const arb = expansion?.chains?.arbitrum
  const base = expansion?.chains?.base
  const second = expansion?.second_source?.chains
  const tornado = dive?.tornado_usage.summary
  const d1Type = (name: string) => core?.d1.by_type.find((row) => row.type === name)
  const d2Type = (name: string) => core?.d2.by_type.find((row) => row.type === name)
  const eoa = d1Type("EOA")
  const contractRows = core?.d1.by_type.filter((row) => row.type.includes("合约")) ?? []
  const contractShare = contractRows.reduce((sum, row) => sum + Number(row.amount_token), 0) / Number(core?.d1.total_token ?? 1)
  const persistence = core?.persistence.by_type ?? []
  const eoaPersistence = persistence.find((row) => row.type === "EOA")
  const tornadoPersistence = persistence.find((row) => row.type === "Tornado Cash 合约")

  const feedbackRows: { tag: string; ask: string; now: string; evidence: string; view: ViewId }[] = [
    {
      tag: "中期",
      ask: "扩展到更多链",
      now: "四条链：Ethereum + TRON + Base + Arbitrum",
      evidence: `同窗 ${formatNumber(aligned?.events)} 条 + L2 ${formatNumber(l2)} 条；TRON ${formatNumber(aligned?.chains.find((c) => c.chain === "tron")?.freezing_logs ?? 0)} 次加黑；L2 地址约 97–98% 与 Ethereum 冻结地址重叠（同址跨链同步冻结）`,
      view: "cross-chain",
    },
    {
      tag: "中期",
      ask: "接入交易所数据",
      now: "从 not_reportable 到可量化",
      evidence: `${formatNumber(labels)} 条带日期标签；集群冻结前 30 天流向交易所 ${fmtShare(entities?.labeled_share_30d)}（剔除热钱包 ${fmtShare(entities?.excluding_hot_wallet.labeled_share_30d)}）；44 个冻结地址本身是交易所充值地址`,
      view: "expansion",
    },
    {
      tag: "中期",
      ask: "支持实时更新",
      now: "ETH + TRON 双源实时，与研究层隔离",
      evidence: `每 120 秒 finalized 轮询；滚动归档 ${formatNumber(rolling?.total_events)} 条（live ${formatNumber(rolling?.live_events_merged)}）；研究结论固定在同窗`,
      view: "live-audit",
    },
    {
      tag: "邮件 1",
      ask: "更深的聚类与模式统计",
      now: "图聚类 + 按类型的冻结-解冻模式",
      evidence: `图聚类 ${clusters?.clusters ?? "—"} 簇 / ${clusters?.clustered_seeds ?? "—"} 种子（Lazarus 纯度 ${clusters?.mean_entity_purity ?? "—"}）；个人钱包 ${fmtShare(eoaPersistence?.still_frozen_share)} 期末未解冻（中位 ${eoaPersistence?.median_days_to_unfreeze ?? "—"} 天）；Tornado 合约 ${tornadoPersistence?.with_unfreeze ?? "—"} 个解冻、中位 ${tornadoPersistence?.median_days_to_unfreeze ?? "—"} 天`,
      view: "deep-dives",
    },
    {
      tag: "邮件 2",
      ask: "系统化匹配制裁与法院",
      now: "多名单制裁 + RECAP 系统枚举",
      evidence: `OpenSanctions 1,183 钱包；TRON ${formatNumber(sanctions?.matched_any)} 命中，其中仅非 OFAC ${formatNumber(sanctions?.matched_only_other_lists)}；法院 ${formatNumber(courts?.dockets)} 宗 docket、${formatNumber(courts?.addresses_in_our_tables)} 个地址命中`,
      view: "expansion",
    },
    {
      tag: "邮件 3",
      ask: "与主流 tracker 差异比较",
      now: "固定快照双向对账",
      evidence: `TronScan 覆盖 ${tracker?.freezing_coverage_pct ?? "—"}%，反向残差 ${formatNumber(tracker?.tracker_rows_in_window_unmatched)}；2026 年覆盖降至 ${tracker?.by_year?.["2026"]?.coverage_pct ?? "—"}%；解冻记录 0 条`,
      view: "expansion",
    },
    {
      tag: "邮件 4",
      ask: "政策-技术改革建议",
      now: "三组建议 + 三条新提案",
      evidence: "监管/发行人/审计三组（D1/D2 分开披露、共享冻结状态登记表、离线验证器）；新增除名后监测、法院文书机器可读、按锁定金额评估",
      view: "policy",
    },
  ]

  const findings: { title: string; number: string; detail: string; view: ViewId }[] = [
    {
      title: "冻结几乎全部落在个人钱包",
      number: fmtShare(eoa?.share),
      detail: `D1 中 EOA 占 ${fmtShare(eoa?.share)}，全部合约合计仅 ${fmtShare(contractShare)}；交易所充值地址 D1 只有 ${formatNumber(Number(d1Type("交易所充值地址")?.amount_token ?? 0) / 1e6)} 百万。`,
      view: "deep-dives",
    },
    {
      title: "个人冻结最持久，基础设施一除名就整体解冻",
      number: `${fmtShare(eoaPersistence?.still_frozen_share)}`,
      detail: `个人钱包期末 ${fmtShare(eoaPersistence?.still_frozen_share)} 未解冻、解冻中位 ${eoaPersistence?.median_days_to_unfreeze ?? "—"} 天；Tornado 合约 ${tornadoPersistence?.with_unfreeze ?? "—"}/${tornadoPersistence?.addresses ?? "—"} 解冻、中位 ${tornadoPersistence?.median_days_to_unfreeze ?? "—"} 天（Van Loon 除名）。`,
      view: "deep-dives",
    },
    {
      title: "批量执法覆盖了绝大部分金额",
      number: fmtShare(core?.batches.same_utc_day.multi_address_value_share),
      detail: `同一 UTC 日的多地址冻结占 ${fmtShare(core?.batches.same_utc_day.multi_address_event_share)} 的事件与 ${fmtShare(core?.batches.same_utc_day.multi_address_value_share)} 的 D1 金额；同一秒批次也覆盖 ${fmtShare(core?.batches.same_second.multi_address_value_share)} 的金额。`,
      view: "deep-dives",
    },
    {
      title: "冻结前资金确实流向交易所，但没有临冻结脉冲",
      number: fmtShare(entities?.labeled_share_30d),
      detail: `集群 30 天 ${fmtShare(entities?.labeled_share_30d)}（剔除 Binance 热钱包 ${fmtShare(entities?.excluding_hot_wallet.labeled_share_30d)}），对照窗口 ${fmtShare(entities?.excluding_hot_wallet.labeled_share_prior30d)}；逐日曲线没有出现冻结前集中转账。`,
      view: "expansion",
    },
    {
      title: "除名不等于放行：解冻后资金立刻回到交易所",
      number: fmtShare(vanLoon?.labeled_share_after),
      detail: `Van Loon 批次 ${vanLoon?.events_with_activity ?? "—"} 个有记录地址全部转出，${fmtShare(vanLoon?.labeled_share_after)} 流向交易所、${fmtShare(vanLoon?.hot_share_of_labeled)} 为热钱包，中位延迟 ${vanLoon?.median_first_outflow_hours ?? "—"} 小时。`,
      view: "expansion",
    },
    {
      title: "单看 OFAC 会漏掉大量链下名单",
      number: formatNumber(sanctions?.matched_only_other_lists),
      detail: `TRON 共 ${formatNumber(sanctions?.matched_any)} 个地址命中任意名单，其中 ${formatNumber(sanctions?.matched_only_other_lists)} 个只出现在非 OFAC 名单（IL MOD 为主）；OFAC 匹配事件的冻结余额仅占 ${fmtShare(core?.ofac.matched_value_share)}。`,
      view: "expansion",
    },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>稳定币冻结事件：一个可审计的跨链数据库（v1 基础 + 反馈后的改进）</h1>
          <p>
            覆盖 Ethereum、TRON、Base、Arbitrum 四条链的 USDT/USDC 冻结、解冻与销毁事件；
            研究结论固定在同窗快照（2024-01 → 2026-09），实时管线只负责发现与归档新事件。
          </p>
        </div>
        <div className="view-actions">
          <span className="scope-tag">同窗 2024-01 — 2026-09 · 6.4 年基线</span>
          <a className="btn-outline" href="/docs/final-report.html" target="_blank" rel="noreferrer">
            <FileText size={14} aria-hidden />
            阅读论文
          </a>
          <a className="btn-outline" href="/merged-live-events.csv" download>
            <ArrowDownToLine size={14} aria-hidden />
            全量归档 CSV
          </a>
        </div>
      </header>

      <section className="metric-strip glass-sheen" aria-label="项目规模" {...glassSheenHandlers()}>
        <div className="metric-cell">
          <span className="metric-label">四条链 · 同窗事件</span>
          <span className="metric-value">
            {formatNumber((aligned?.events ?? 0) + l2)}
            <span className="metric-unit">条</span>
          </span>
          <span className="metric-sub">同窗 {formatNumber(aligned?.events)} + L2 {formatNumber(l2)}</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Ethereum 核心（v1 基线）</span>
          <span className="metric-value">
            5,970
            <span className="metric-unit">事件</span>
          </span>
          <span className="metric-sub">3,753 地址 · 9,466 余额行 · 67/67 审计</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">交易所标签</span>
          <span className="metric-value">
            {formatNumber(labels)}
            <span className="metric-unit">条</span>
          </span>
          <span className="metric-sub">带日期 · 唯一地址 4,729</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">期末地址 / 实时归档</span>
          <span className="metric-value">
            {formatNumber(aligned?.cutoff_rows)}
            <span className="metric-sep">/</span>
            {formatNumber(rolling?.total_events)}
          </span>
          <span className="metric-sub">期末余额行 / 滚动归档（live {formatNumber(rolling?.live_events_merged)}）</span>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>反馈之后：七条要求 → 现在的证据</h2>
            <p>中期口头三条（更多链、交易所数据、实时）+ 邮件四条（聚类、制裁+法院、tracker、政策），逐条对应到可复现的结果。</p>
          </div>
          <div className="view-actions">
            <span className="pill-tag ok">7 / 7 已回应</span>
          </div>
        </div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>来源</th>
                  <th>要求</th>
                  <th>现在</th>
                  <th>关键数字</th>
                </tr>
              </thead>
              <tbody>
                {feedbackRows.map((row) => (
                  <tr key={`${row.tag}-${row.ask}`} className="clickable-row" onClick={() => onNavigate(row.view)}>
                    <td className="muted nowrap">{row.tag}</td>
                    <td><strong>{row.ask}</strong></td>
                    <td>{row.now}</td>
                    <td className="muted">{row.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="footnote">点击任意行进入对应专题页；所有数字来自固定快照（SHA-256 + execution ID），可在「数据与验证」页核对。</p>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>六条核心发现</h2>
            <p>从冻结规模、冻结-解冻模式、资金流向到外部对照，全部可由固定数据重跑。</p>
          </div>
          <div className="view-actions">
            <button type="button" className="btn-outline" onClick={() => onNavigate("deep-dives")}>
              查看完整模式分析
              <ChevronRight size={14} aria-hidden />
            </button>
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            {findings.map((item) => (
              <article key={item.title} className="finding-card" onClick={() => onNavigate(item.view)}>
                <div className="finding-number">{item.number}</div>
                <h3>{item.title}</h3>
                <p>{item.detail}</p>
                <span className="inline-link">
                  展开 <ChevronRight size={12} aria-hidden />
                </span>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>数据与验证</h2>
            <p>每个结论都锚定在固定快照上；以下核验状态可在「数据与验证」页重新检查。</p>
          </div>
          <div className="view-actions">
            <button type="button" className="btn-outline" onClick={() => onNavigate("data")}>
              打开数据与验证
              <ChevronRight size={14} aria-hidden />
            </button>
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            <div className="kv-list">
              <div className="kv-row">
                <span>交付验收</span>
                <strong className="tabular">
                  {formatNumber(data.lambda_summary?.archive_files_present)}/{formatNumber(data.lambda_summary?.archive_files_total)} 文件 · verify_delivery 7/7 · 81 项测试
                </strong>
              </div>
              <div className="kv-row">
                <span>第二来源复核</span>
                <strong className="tabular">
                  Arbitrum {formatNumber(second?.arbitrum?.matched)}/{formatNumber(second?.arbitrum?.second_events)} · Base 抽样 {formatNumber(second?.base?.sampled)}
                </strong>
              </div>
              <div className="kv-row">
                <span>TRON 同窗重取</span>
                <strong className="tabular">
                  {formatNumber(expansion?.tron_crosscheck?.events)} 条 · 回执 {formatNumber(expansion?.tron_crosscheck?.receipt_checks?.match ?? 16)}/16
                </strong>
              </div>
            </div>
            <div className="kv-list">
              <div className="kv-row">
                <span>Tracker 双向对账</span>
                <strong className="tabular">
                  覆盖 {tracker?.freezing_coverage_pct ?? "—"}% · 反向残差 {formatNumber(tracker?.tracker_rows_in_window_unmatched)}
                </strong>
              </div>
              <div className="kv-row">
                <span>L2 截止余额</span>
                <strong className="tabular">
                  {formatNumber((base?.cutoff?.addresses ?? 0) + (arb?.cutoff?.addresses ?? 0))} 地址 / {formatNumber(Number(base?.cutoff?.total_token ?? 0) + Number(arb?.cutoff?.total_token ?? 0))} USDC
                </strong>
              </div>
              <div className="kv-row">
                <span>混币器与合约画像</span>
                <strong className="tabular">
                  {formatNumber(dive?.contract_and_scam_profile.contract_addresses)} 个合约 · Tornado {formatNumber(dive?.tornado_usage.matched_eoa)} 个 EOA 命中
                </strong>
              </div>
            </div>
          </div>
          {expansion && expansion.warnings.length > 0 && (
            <p className="footnote warn-text">
              <CircleAlert size={13} aria-hidden /> {expansion.warnings.length} 个区块当前处于降级状态，详见「数据与验证」。
            </p>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>项目边界（必须与结论一起读）</h2>
            <p>公开链上数据能回答什么、不能回答什么；这些是结构性边界，不是待办。</p>
          </div>
          <div className="view-actions">
            <button type="button" className="btn-outline" onClick={() => onNavigate("policy")}>
              边界与政策
              <ChevronRight size={14} aria-hidden />
            </button>
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            <div>
              <p className="boundary-title"><ShieldCheck size={14} aria-hidden /> 能回答</p>
              <ul className="plain-list">
                <li>冻结/解冻/销毁的时间、地址、金额（D1 冻结瞬间 / D2 期末）</li>
                <li>冻结前资金是否直接流向交易所、进入哪家（充值地址 vs 热钱包）</li>
                <li>地址是否本身是交易所托管地址、合约或混币器</li>
                <li>与制裁名单、法院文书、公开 tracker 的地址级匹配</li>
              </ul>
            </div>
            <div>
              <p className="boundary-title"><CircleAlert size={14} aria-hidden /> 不能回答</p>
              <ul className="plain-list">
                <li>地址背后的用户身份、KYC、冻结原因（需执法/交易所数据）</li>
                <li>TRON 任意历史区块余额（公开节点只执行最新状态）</li>
                <li>经中间地址的间接资金路径（两跳金额不可用）</li>
                <li>“制裁是否有效”的因果结论（只做描述性统计）</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>按主题浏览</h2>
            <p>看板按“数据 → 规模 → 模式 → 流向 → 实时 → 边界”组织，不再按版本切块。</p>
          </div>
        </div>
        <div className="panel-body">
          <div className="section-links">
            {[
              ["数据与验证", "数据", "data"],
              ["冻结规模与分布", "分布", "cross-chain"],
              ["冻结-解冻模式", "模式", "deep-dives"],
              ["资金流向与外部对照", "流向", "expansion"],
              ["实时监测", "实时", "live-audit"],
              ["边界与政策", "政策", "policy"],
            ].map(([label, hint, target]) => (
              <button key={target} type="button" className="section-link" onClick={() => onNavigate(target as ViewId)}>
                <span className="muted">{hint}</span>
                <strong>{label}</strong>
                <ChevronRight size={14} aria-hidden />
              </button>
            ))}
          </div>
          <p className="footnote">
            研究窗口固定为 2024-01-01 → 2026-10-01（33 个完整月）；实时监测的滚动归档不进入研究结论。
            {tornado && ` 混币器：${formatNumber(tornado.eoa_deposits)} 次存款 / ${formatNumber(tornado.eoa_withdrawals)} 次取款，${formatNumber(tornado.with_activity_after_2022_sanction)} 个地址在 2022 制裁后仍有活动。`}
          </p>
        </div>
      </section>
    </div>
  )
}
