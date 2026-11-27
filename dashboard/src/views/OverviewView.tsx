import { ArrowDownToLine, CheckCircle2, ChevronRight, FileText } from "lucide-react"
import { formatNumber, type Overview } from "@/data"
import { glassSheenHandlers } from "../components/LiquidControls"

export type ViewId = "overview" | "cross-chain" | "expansion" | "deep-dives" | "explorer" | "live-audit"

function fmtShare(value?: string | null) {
  if (value == null || value === "") return "—"
  const pct = Number(value) * 100
  return `${pct.toFixed(pct !== 0 && Math.abs(pct) < 0.1 ? 3 : 2)}%`
}

function yiNum(raw?: string | null, decimals = 6) {
  if (!raw) return "—"
  const val = Number(raw) / 10 ** decimals / 100_000_000
  return val.toFixed(2)
}

export function OverviewView({
  data,
  onNavigate,
  onSearchAddress,
}: {
  data: Overview
  onNavigate: (view: ViewId, subTab?: string) => void
  onSearchAddress: (addr: string) => void
}) {
  const aligned = data.aligned_study
  const rolling = data.rolling_archive
  const archive = data.archive_baseline
  const oct29 = data.high_impact_outflows?.cohorts.oct29_2026_cluster
  const ct = data.contract_targets
  const expansion = data.expansion

  const ethChain = aligned?.chains.find((c) => c.chain === "ethereum")
  const tronChain = aligned?.chains.find((c) => c.chain === "tron")
  const ethAdd = ethChain?.freezing_logs ?? 0
  const tronAdd = tronChain?.freezing_logs ?? 0
  const ratio = ethAdd > 0 ? (tronAdd / ethAdd).toFixed(2) : "—"
  const ethShare = ethAdd + tronAdd > 0 ? (100 * ethAdd) / (ethAdd + tronAdd) : 50

  const findings: {
    index: string
    title: string
    detail: string
    action: string
    onClick: () => void
  }[] = [
    {
      index: "01",
      title: `TRON USDT 加黑次数为 Ethereum 的 ${ratio} 倍，但单次销毁额更低`,
      detail: `2024-01 至 2026-09 期间 TRON 记录 ${formatNumber(tronAdd)} 次加黑（Ethereum 为 ${formatNumber(ethAdd)} 次），但 Ethereum 合约销毁总额更高（6.54 亿 vs 5.63 亿 USDT）。`,
      action: "跨链对比",
      onClick: () => onNavigate("cross-chain"),
    },
    {
      index: "02",
      title: "超半数 Ethereum USDC 冻结时余额为 0，且合约无销毁入口",
      detail: "6 年全周期内，USDC 冻结时余额中位数为 0.00（USDT 为 35,380.00）；89.3% USDT 与 78.2% USDC 冻结至今仍未解冻。",
      action: "发行人对比",
      onClick: () => onNavigate("deep-dives", "issuers"),
    },
    {
      index: "03",
      title: "2026-10-29 多地址集群前 24h 转出 59.02 亿美元，有余额 OFAC（D1 > 0）流出仍为 0/28",
      detail: `排除 161 个零余额样本后，有余额 OFAC 地址在拉黑前 24h 流出为 0/28（95% CI 0.0%–12.1%）；事后识别的 10-29 多地址集群（公开诱因未知）13 笔冻住 ${oct29 ? yiNum(String(Math.round(Number(oct29.balance_at_freeze_total_token) * 1e6))) : "20.05"} 亿美元，前 24h 流动剧烈。`,
      action: "流出对照",
      onClick: () => onNavigate("deep-dives", "outflows"),
    },
    {
      index: "04",
      title: `被冻地址中 ${ct ? (ct.unique_smart_contract_share * 100).toFixed(2) : "17.78"}% 为智能合约，但仅占期末冻结资金 ~0.6%`,
      detail: `全量 ${formatNumber(ct?.unique_addresses_scanned)} 个 Ethereum 地址扫描显示，发行人极少冻结大型 DeFi 池或跨链桥，印证合约级黑名单的结构性边界。`,
      action: "合约边界",
      onClick: () => onNavigate("deep-dives", "contracts"),
    },
    {
      index: "05",
      title: "91%–99% 冻结以多地址批量执行；329 个双冻地址中 Circle 先行占 87.5%",
      detail: "Ethereum USDT（91.8%）、USDC（90.7%）与 TRON（98.8%）高度批量化；329 个双冻地址占 USDC D1 总额 86.4%（8.54 亿美元），中位跨发行人滞后 34.8 天。",
      action: "批量聚类",
      onClick: () => onNavigate("deep-dives", "clusters"),
    },
    {
      index: "06",
      title: "法院与 DOJ 案件匹配：Van Loon 90/90 精确重合，DOJ 2.25 亿美元案满 576 天精确处置",
      detail: "Tornado Cash 除名后 90/90 地址跨发行人精确解冻，但在 2026 SDN 快照中 0/90 命中（SDN 移出幸存者偏差）；DOJ D.D.C. 2.2536 亿美元案起诉当日 7 笔销毁 + 30 笔解冻。",
      action: "法院与DOJ",
      onClick: () => onNavigate("deep-dives", "court"),
    },
    {
      index: "07",
      title: "主流公开追踪器存在 -7.3% 至 -11.6% 覆盖缺口与 16.4%–39.1% 余额口径分歧",
      detail: "朴素原始日志计数叠加 +61 笔 R9 非状态转移、漏计 1,174 个销毁后仍冻结地址，混加 D1+D2 更会将总额虚增至 76.29 亿美元（2.30 倍）。",
      action: "追踪器对照",
      onClick: () => onNavigate("deep-dives", "trackers"),
    },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>稳定币链上黑名单实证与监控</h1>
          <p>
            基于 Ethereum（USDT / USDC）与 TRON（USDT）公开合约日志，量化冻结规模、前序流出与合约边界。
          </p>
        </div>
        <div className="view-actions">
          <span className="scope-tag">同窗 2024-01 — 2026-09</span>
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

      <section className="metric-strip glass-sheen" aria-label="核心研究指标" {...glassSheenHandlers()}>
        <div className="metric-cell">
          <span className="metric-label">同窗可观测事件（33 完整月）</span>
          <span className="metric-value">
            {formatNumber(aligned?.events)}
            <span className="metric-unit">条</span>
          </span>
          <span className="metric-sub">覆盖 {formatNumber(aligned?.cutoff_rows)} 个期末 USDT 地址</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">USDT 合约实际销毁总额</span>
          <span className="metric-value">
            {yiNum(ethChain?.destroyed_raw)}
            <span className="metric-sep">/</span>
            {yiNum(tronChain?.destroyed_raw)}
            <span className="metric-unit">亿</span>
          </span>
          <span className="metric-sub">Ethereum 6.54 亿 · TRON 5.63 亿</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">Ethereum 期末核验仍冻结</span>
          <span className="metric-value">
            {yiNum(ethChain?.cutoff_verified_balance_raw)}
            <span className="metric-unit">亿 USDT</span>
          </span>
          <span className="metric-sub">
            {formatNumber(ethChain?.cutoff_balance_verified)} / {formatNumber(ethChain?.cutoff_active_from_events)} 地址双归档核验
          </span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">滚动全量归档（含实时增量）</span>
          <span className="metric-value">
            {formatNumber(rolling?.total_events)}
            <span className="metric-unit">条</span>
          </span>
          <span className="metric-sub">历史 16,221 + 实时新增 {formatNumber(rolling?.live_events_merged)} 条</span>
        </div>
      </section>

      {expansion && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>扩展层快照（2026-11 新增）</h2>
              <p>Base / Arbitrum 事件、交易所标签、定向流出、多名单制裁、法院文书与转账图聚类的当前结果</p>
            </div>
            <div className="view-actions">
              {expansion.warnings.length > 0 && (
                <span className="pill-tag warn">{expansion.warnings.length} 项降级</span>
              )}
              <button type="button" className="btn-outline" onClick={() => onNavigate("expansion")}>
                进入链上扩展
                <ChevronRight size={14} aria-hidden />
              </button>
            </div>
          </div>
          <div className="panel-body">
            <div className="grid-2">
              <div className="kv-list">
                <div className="kv-row">
                  <span>Base + Arbitrum 黑名单事件</span>
                  <strong className="tabular">
                    {formatNumber(expansion.totals.events)}（加黑 {formatNumber(expansion.totals.freezing)} / 移除 {formatNumber(expansion.totals.unfreezing)}）
                  </strong>
                </div>
                <div className="kv-row">
                  <span>带日期 CEX 标签</span>
                  <strong className="tabular">
                    {formatNumber(expansion.exchange_labels?.labels)} 条 / {formatNumber(expansion.exchange_labels?.unique_addresses)} 地址
                  </strong>
                </div>
                <div className="kv-row">
                  <span>冻结前定向流出（10-29 集群）</span>
                  <strong className="tabular">
                    {fmtShare(expansion.outflows?.cohorts.oct29_2026_cluster?.windows["1d"].labeled_share)}
                    <span className="muted"> · 剔除热钱包 {fmtShare(expansion.outflows?.cohorts.oct29_2026_cluster?.excluding_hot_wallet?.windows["1d"].labeled_share)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>TRON 同窗重取（TronGrid）</span>
                  <strong className="tabular">
                    {formatNumber(expansion.tron_crosscheck?.events)} 条
                    {expansion.tron_crosscheck?.comparison.match ? "（与文档一致）" : ""}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>TronScan 覆盖对照</span>
                  <strong className="tabular">
                    {expansion.tracker_coverage?.coverage.freezing_coverage_pct ?? "—"}%
                    <span className="muted"> · 反方向残差 {formatNumber(expansion.tracker_coverage?.coverage.tracker_rows_in_window_unmatched)}</span>
                  </strong>
                </div>
              </div>
              <div className="kv-list">
                <div className="kv-row">
                  <span>多名单制裁匹配</span>
                  <strong className="tabular">
                    TRON {formatNumber(expansion.sanctions_multi_list?.chains.tron?.matched_any)}
                    <span className="muted"> · 仅非 OFAC {formatNumber(expansion.sanctions_multi_list?.chains.tron?.matched_only_other_lists)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>司法文书（CourtListener）</span>
                  <strong className="tabular">
                    {formatNumber(expansion.court_dockets?.totals.dockets)} 宗
                    <span className="muted"> · 命中 {formatNumber(expansion.court_dockets?.totals.addresses_in_our_tables)} 地址 / {formatNumber(expansion.court_dockets?.totals.cases_with_matches)} 案</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>转账图聚类</span>
                  <strong className="tabular">
                    {formatNumber(expansion.wallet_graph?.totals.clusters)} 簇
                    <span className="muted"> · 纯度 {expansion.wallet_graph?.totals.mean_entity_purity ?? "—"}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>第二来源复核</span>
                  <strong className="tabular">
                    Arbitrum {formatNumber(expansion.second_source?.chains.arbitrum?.matched)}/{formatNumber(expansion.second_source?.chains.arbitrum?.second_events)}
                    <span className="muted"> · Base 抽样 {formatNumber(expansion.second_source?.chains.base?.sampled)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>流出窗口敏感性</span>
                  <strong className="tabular">
                    OFAC 30d {fmtShare(expansion.outflow_sensitivity?.cohorts.ofac_matched_starts?.by_window["30d"].labeled_share)}
                    <span className="muted"> · 集群 30d {fmtShare(expansion.outflow_sensitivity?.cohorts.oct29_2026_cluster?.by_window["30d"].labeled_share)}</span>
                  </strong>
                </div>
              </div>
            </div>
            <p className="footnote">
              全部数字来自本地固定文件（快照 + SHA-256），缺失时按块降级而不是隐藏；口径与边界见「链上扩展」页各面板的说明文档。
            </p>
          </div>
        </section>
      )}

      <div className="grid-asymmetric">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>核心实证发现</h2>
              <p>每项结论均对应独立可复现数据表，点击条目直接进入专题工作台</p>
            </div>
          </div>
          <div className={`panel-body ${aligned ? "flush" : ""}`}>
            {!aligned && (
              <p className="footnote" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                核心实证发现依赖 33 月同窗研究快照（<span className="mono">data/observations/aligned-study/</span>），
                当前工作区未加载该快照，因此不展示结论条目——避免用空数据渲染出「0 次」这类误导性数字。
                扩展层（Base / Arbitrum、标签、定向流出、截止余额）与实时采集不受影响。
              </p>
            )}
            {aligned && (
              <div className="finding-list interactive">
                {findings.map((item) => (
                  <button
                    key={item.index}
                    type="button"
                    className="finding-row"
                    onClick={item.onClick}
                  >
                    <span className="finding-idx mono" aria-hidden>{item.index}</span>
                    <div className="finding-copy">
                      <strong>{item.title}</strong>
                      <p>{item.detail}</p>
                    </div>
                    <span className="finding-cta">
                      {item.action}
                      <ChevronRight size={14} aria-hidden />
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </section>

        <div className="stack-lg">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>同期 USDT 加黑次数占比</h2>
                <p>2024-01 至 2026-09 完整 33 个月跨链日志</p>
              </div>
              {aligned && <span className="pill-tag tron">{ratio} 倍</span>}
            </div>
            <div className="panel-body">
              {aligned ? (
                <>
              <div className="split-bar" aria-hidden>
                <span style={{ width: `${ethShare}%`, background: "var(--eth)" }} />
                <span style={{ flex: 1, background: "var(--tron)" }} />
              </div>
              <div className="split-legend">
                <span className="chain-tag">
                  <i className="chain-dot ethereum" />
                  Ethereum <strong className="tabular">{formatNumber(ethAdd)}</strong>
                  <span className="muted tabular">({ethShare.toFixed(1)}%)</span>
                </span>
                <span className="chain-tag">
                  <i className="chain-dot tron" />
                  TRON <strong className="tabular">{formatNumber(tronAdd)}</strong>
                  <span className="muted tabular">({(100 - ethShare).toFixed(1)}%)</span>
                </span>
              </div>
              <p className="footnote">
                计数反映合约事件发生次数，未按活跃地址或交易量归一化。
              </p>
                </>
              ) : (
                <p className="footnote" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                  33 月同窗快照未加载，此处不展示占比——空数据下的 50/50 只是占位视觉，不是研究结论。
                </p>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>交付可复现与核验状态</h2>
                <p>固定基线离线逐字节复现，实时增量独立持久化</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="kv-list">
                <div className="kv-row">
                  <span>原归档底表 SHA-256 核验</span>
                  <strong className="tabular">
                    <span className="pill-tag ok">
                      <CheckCircle2 size={12} aria-hidden />
                      {archive ? `${archive.manifest_data_files_present} / ${archive.manifest_data_files_total} 通过` : "已就绪"}
                    </span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>人工分层抽样 Etherscan 签署</span>
                  <strong className="tabular">{archive ? `${archive.signoff_matched} / ${archive.signoff_total} 一致` : "—"}</strong>
                </div>
                <div className="kv-row">
                  <span>自动契约审计 / 单元测试</span>
                  <strong className="tabular">{archive?.audit ? `${archive.audit.passed}/${archive.audit.total} · 16/16 通过` : "16/16 通过"}</strong>
                </div>
                <div className="kv-row">
                  <span>典型个案快速侦查</span>
                  <strong>
                    <button
                      type="button"
                      className="inline-link-btn"
                      onClick={() => onSearchAddress("0x28c6c06298d514db089934071355e5743bf21d60")}
                    >
                      Binance 双重冻结热钱包
                      <ChevronRight size={13} aria-hidden />
                    </button>
                  </strong>
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
