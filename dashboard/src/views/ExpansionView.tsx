import { useState } from "react"
import { ArrowDownToLine, CircleAlert, FileText } from "lucide-react"
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { formatNumber, utc, type Expansion, type ExpansionChain, type Overview } from "@/data"
import { LiquidSegment } from "../components/LiquidControls"

const amountFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 })
const tokenFmt = (value?: string | null) => (value == null || value === "" ? "—" : amountFmt.format(Number(value)))
const pctFmt = (value?: string | null) => {
  if (value == null || value === "") return "—"
  const pct = Number(value) * 100
  return `${pct.toFixed(pct !== 0 && Math.abs(pct) < 0.1 ? 3 : 2)}%`
}
const shortAddr = (addr: string) => (addr.length > 12 ? `${addr.slice(0, 6)}…${addr.slice(-4)}` : addr)

const provenanceLine = (block?: {
  data_as_of_utc?: string | null
  data_as_of_by_chain?: Record<string, string> | null
  refreshed_at_utc?: string | null
} | null) => {
  if (!block?.data_as_of_utc) return null
  const chains = block.data_as_of_by_chain
  const chainDetail = chains
    ? `（${Object.entries(chains).map(([chain, value]) => `${chain} ${String(value).slice(0, 10)}`).join(" / ")}）`
    : ""
  return (
    <>
      {`数据截至 ${String(block.data_as_of_utc).slice(0, 10)}${chainDetail}`}
      {block.refreshed_at_utc ? ` · 重算于 ${utc(block.refreshed_at_utc)}` : ""}
    </>
  )
}

const CHAIN_META: Record<"base" | "arbitrum", { label: string; color: string; hex: string }> = {
  base: { label: "Base", color: "var(--eth)", hex: "#2449c8" },
  arbitrum: { label: "Arbitrum", color: "var(--usdc)", hex: "#0a6782" },
}

const tooltipStyle = {
  contentStyle: {
    background: "var(--surface)",
    border: "1px solid var(--rule-strong)",
    borderRadius: 10,
    color: "var(--ink)",
    boxShadow: "var(--shadow-lg)",
    fontSize: 12,
    padding: "10px 12px",
  },
  labelStyle: { color: "var(--ink)", fontWeight: 600, marginBottom: 4 },
  cursor: { fill: "var(--surface-hover)" },
}

function IntegrityPill({ chain }: { chain: ExpansionChain }) {
  const { events_sha256_match, balances_sha256_match } = chain.integrity
  const flags = [events_sha256_match, balances_sha256_match].filter((v) => v != null)
  if (flags.length === 0) return <span className="pill-tag">未声明摘要</span>
  const ok = flags.every(Boolean)
  return (
    <span className={`pill-tag ${ok ? "ok" : "warn"}`}>
      {ok ? "SHA-256 校验通过" : "SHA-256 不一致"}
    </span>
  )
}

function ChainFacts({ chain }: { chain: ExpansionChain }) {
  const meta = CHAIN_META[chain.chain]
  const cutoff = chain.cutoff
  return (
    <tr>
      <td>
        <strong>{meta.label}</strong> <span className="muted">{chain.token}</span>
        <div className="muted mono" style={{ fontSize: "0.7rem" }}>{chain.contract ? shortAddr(chain.contract) : "—"}</div>
      </td>
      <td className="num">{formatNumber(chain.events)}</td>
      <td className="num nowrap">{formatNumber(chain.freezing)} / {formatNumber(chain.unfreezing)}</td>
      <td className="num">{formatNumber(chain.unique_addresses)}</td>
      <td className="num nowrap">{formatNumber(chain.first_block)} → {formatNumber(chain.last_block)}</td>
      <td className="num nowrap">{formatNumber(cutoff?.cutoff_block)}</td>
      <td className="num">{formatNumber(cutoff?.addresses)}</td>
      <td className="num nowrap">
        {formatNumber(cutoff?.zero_balance)}
        <span className="muted"> / {formatNumber(cutoff?.nonzero)}</span>
      </td>
      <td className="num nowrap"><strong>{tokenFmt(cutoff?.total_token)}</strong></td>
      <td><IntegrityPill chain={chain} /></td>
    </tr>
  )
}

export function ExpansionView({ data, onSearchAddress }: { data: Overview; onSearchAddress: (addr: string) => void }) {
  const [eventType, setEventType] = useState<"freezing" | "unfreezing">("freezing")
  const expansion: Expansion | null = data.expansion
  if (!expansion) {
    return (
      <div className="panel">
        <div className="panel-body">
          未加载到扩展数据层。请先运行 <code>python3 scripts/import_dune_exchange_outflows.py</code> 与
          <code> python3 scripts/expansion_overview.py --write</code> 后刷新。
        </div>
      </div>
    )
  }

  const base = expansion.chains.base
  const arbitrum = expansion.chains.arbitrum
  const totals = expansion.totals
  const labels = expansion.exchange_labels
  const outflows = expansion.outflows
  const tron = expansion.tron_crosscheck
  const second = expansion.second_source
  const trackerCoverage = expansion.tracker_coverage
  const sanctions = expansion.sanctions_multi_list
  const courts = expansion.court_dockets
  const sensitivity = expansion.outflow_sensitivity
  const walletGraph = expansion.wallet_graph
  const exchangeEntities = expansion.exchange_entities
  const postUnfreeze = expansion.post_unfreeze
  const l2PreFreeze = expansion.l2_prefreeze
  const exchangeDaily = expansion.exchange_daily
  const depositLabels = expansion.deposit_labels
  const blocksecSnapshots = (expansion.tracker_cross_check ?? []).filter(
    (snapshot) => Object.keys(snapshot.by_event_type ?? {}).length > 0,
  )
  const ofac = outflows?.cohorts.ofac_matched_starts
  const cluster = outflows?.cohorts.oct29_2026_cluster
  const clusterRest = cluster?.excluding_hot_wallet
  const chainBlocks = [base, arbitrum].filter((c): c is ExpansionChain => Boolean(c))

  const months = [...new Set(chainBlocks.flatMap((c) => c.monthly.map((p) => p.month)))].sort()
  const chartRows = months.map((month) => ({
    month,
    base: base?.monthly.find((p) => p.month === month)?.[eventType] ?? 0,
    arbitrum: arbitrum?.monthly.find((p) => p.month === month)?.[eventType] ?? 0,
  }))
  const baseTotal = chartRows.reduce((sum, row) => sum + row.base, 0)
  const arbitrumTotal = chartRows.reduce((sum, row) => sum + row.arbitrum, 0)
  const zeroShare = totals.cutoff_addresses > 0 ? totals.cutoff_zero_balance / totals.cutoff_addresses : 0
  const presentSources = expansion.sources.filter((s) => s.present).length

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>链上扩展：Base / Arbitrum USDC 与交易所标签</h1>
          <p>
            2026-11 扩展层：Dune 导入的 Base / Arbitrum USDC 黑名单事件、2026-10-01 截止余额、
            交易所热钱包标签覆盖与冻结前定向流出。与固定研究快照分离，缺失文件时按块降级而不是隐藏。
          </p>
        </div>
        <div className="view-actions">
          <a className="btn-outline" href="/docs/expansion-dashboard.md" target="_blank" rel="noreferrer">
            <FileText size={14} aria-hidden />口径与数据契约
          </a>
          <a className="btn-outline" href="/base-events.csv" download><ArrowDownToLine size={14} aria-hidden />Base 事件</a>
          <a className="btn-outline" href="/arbitrum-events.csv" download><ArrowDownToLine size={14} aria-hidden />Arbitrum 事件</a>
          <a className="btn-outline" href="/exchange-outflows.csv" download><ArrowDownToLine size={14} aria-hidden />流出逐笔</a>
        </div>
      </header>

      {expansion.warnings.length > 0 && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>离线降级提示</h2>
              <p>以下数据块缺失或与声明摘要不一致，相应区块按空值渲染，不补造数字。</p>
            </div>
            <span className="pill-tag warn">{expansion.warnings.length} 项</span>
          </div>
          <div className="panel-body">
            <div className="kv-list">
              {expansion.warnings.map((warning) => (
                <div className="kv-row" key={warning}>
                  <span><CircleAlert size={13} aria-hidden /> {warning}</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      <section className="metric-strip" aria-label="扩展层核心指标">
        <div className="metric-cell">
          <span className="metric-label">Base + Arbitrum 黑名单事件</span>
          <span className="metric-value">{formatNumber(totals.events)}<span className="metric-unit">条</span></span>
          <span className="metric-sub">加黑 {formatNumber(totals.freezing)} · 移除 {formatNumber(totals.unfreezing)}</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">2026-10-01 截止仍冻结地址</span>
          <span className="metric-value">{formatNumber(totals.cutoff_addresses)}<span className="metric-unit">个</span></span>
          <span className="metric-sub">零余额 {formatNumber(totals.cutoff_zero_balance)}（{(zeroShare * 100).toFixed(1)}%）</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">截止余额合计</span>
          <span className="metric-value">{tokenFmt(totals.cutoff_total_token)}<span className="metric-unit">USDC</span></span>
          <span className="metric-sub">仅 {formatNumber(totals.cutoff_nonzero)} 个地址非零</span>
        </div>
        <div className="metric-cell">
          <span className="metric-label">带日期交易所标签</span>
          <span className="metric-value">{formatNumber(labels?.labels)}<span className="metric-unit">条</span></span>
          <span className="metric-sub">
            {formatNumber(labels?.unique_addresses)} 个唯一地址 · {Object.keys(labels?.by_chain ?? {}).length} 条链
          </span>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Base / Arbitrum USDC 事件与截止状态</h2>
            <p>Dune 导入的 Blacklisted / UnBlacklisted 日志；截止余额来自 Alchemy 归档端点 eth_call。</p>
          </div>
          <div className="view-actions">
            <a className="btn-outline" href="/base-cutoff-balances.csv" download>Base 截止余额</a>
            <a className="btn-outline" href="/arbitrum-cutoff-balances.csv" download>Arbitrum 截止余额</a>
          </div>
        </div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>链 / 代币</th>
                  <th className="num">事件</th>
                  <th className="num">加黑 / 移除</th>
                  <th className="num">唯一地址</th>
                  <th className="num">区块范围</th>
                  <th className="num">截止块</th>
                  <th className="num">地址</th>
                  <th className="num">零 / 非零</th>
                  <th className="num">余额合计</th>
                  <th>完整性</th>
                </tr>
              </thead>
              <tbody>
                {chainBlocks.map((chain) => <ChainFacts key={chain.chain} chain={chain} />)}
              </tbody>
            </table>
          </div>
          <p className="footnote">
            事件窗口截至 2026-09-30；截止余额是 <strong>D2 类口径</strong>（截止时仍被冻结），不能与 Ethereum 冻结瞬间 D1
            直接相加。状态只由 2024 起的事件序列重建，观察期开始前已冻结且窗口内无事件的地址不在表内。
          </p>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>月度事件走势</h2>
            <p>两条 L2 的 USDC 黑名单事件按月聚合，零事件月份补齐为 0</p>
          </div>
          <div className="view-actions">
            <LiquidSegment
              ariaLabel="事件类型"
              value={eventType}
              onChange={setEventType}
              options={[{ id: "freezing", label: "加黑" }, { id: "unfreezing", label: "移除" }]}
            />
          </div>
        </div>
        <div className="panel-body">
          <div className="chart-legend-bar">
            <span className="chart-legend-item">
              <i style={{ background: CHAIN_META.base.color }} />
              Base <strong className="tabular">{formatNumber(baseTotal)}</strong>
            </span>
            <span className="chart-legend-item">
              <i style={{ background: CHAIN_META.arbitrum.color }} />
              Arbitrum <strong className="tabular">{formatNumber(arbitrumTotal)}</strong>
            </span>
          </div>
          <div style={{ width: "100%", height: 264 }}>
            <ResponsiveContainer>
              <BarChart data={chartRows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2}>
                <CartesianGrid stroke="var(--rule)" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: "var(--ink-muted)", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "var(--rule)" }} dy={4} />
                <YAxis tick={{ fill: "var(--ink-muted)", fontSize: 11.5 }} tickLine={false} axisLine={false} width={40} />
                <Tooltip {...tooltipStyle} />
                <Bar isAnimationActive={false} dataKey="base" name="Base" fill={CHAIN_META.base.color} radius={[3, 3, 0, 0]} maxBarSize={16} />
                <Bar isAnimationActive={false} dataKey="arbitrum" name="Arbitrum" fill={CHAIN_META.arbitrum.color} radius={[3, 3, 0, 0]} maxBarSize={16} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {tron && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>TRON USDT 同窗重取复核（TronGrid）</h2>
              <p>
                用配置好的 TronGrid key 重取 {tron.window.start_utc?.slice(0, 10)} → {tron.window.end_exclusive_utc?.slice(0, 10)}（33 个月）的
                AddedBlackList / RemovedBlackList 日志，与交付版文档基准逐项对照。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${tron.comparison.match ? "ok" : "warn"}`}>
                {tron.comparison.status === "computed"
                  ? tron.comparison.match ? "与文档基准一致" : "与文档基准不一致"
                  : "无文档基准"}
              </span>
              <a className="btn-outline" href="/docs/tron-grid-verification.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/tron-aligned-events.csv" download><ArrowDownToLine size={14} aria-hidden />重取事件</a>
              <a className="btn-outline" href="/tron-receipt-sample.csv" download>回执抽样</a>
            </div>
          </div>
          <div className="panel-body">
            <div className="grid-2" style={{ gap: 18 }}>
              <div className="kv-list">
                <div className="kv-row">
                  <span>事件（加黑 / 移除）</span>
                  <strong className="tabular">
                    {formatNumber(tron.events)}（{formatNumber(tron.freezing)} / {formatNumber(tron.unfreezing)}）
                  </strong>
                </div>
                <div className="kv-row">
                  <span>回执抽样</span>
                  <strong className="tabular">
                    {formatNumber(tron.receipt_checks.match)} / {formatNumber(tron.receipt_sample_rows)} match
                  </strong>
                </div>
                <div className="kv-row">
                  <span>文档基准（加黑 / 移除）</span>
                  <strong className="tabular">
                    {tron.comparison.fields?.freezing
                      ? `${formatNumber(tron.comparison.fields.freezing.expected)} / ${formatNumber(tron.comparison.fields.unfreezing?.expected)}`
                      : "—"}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>窗口覆盖</span>
                  <strong className="tabular">
                    {tron.coverage.complete_requested_window ? "完整" : "不完整"}
                    <span className="muted"> 至 {tron.coverage.covered_end_exclusive_utc?.slice(0, 10)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>区块范围</span>
                  <strong className="tabular">
                    {formatNumber(tron.coverage.first_block)} → {formatNumber(tron.coverage.last_block)}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>事件表 SHA-256</span>
                  <strong className="mono" style={{ fontSize: "0.72rem" }}>{tron.source.sha256?.slice(0, 24) ?? "—"}…</strong>
                </div>
              </div>
              <div style={{ width: "100%", height: 232 }}>
                <ResponsiveContainer>
                  <BarChart data={tron.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="var(--rule)" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="month" tick={{ fill: "var(--ink-muted)", fontSize: 10 }} tickLine={false}
                      axisLine={{ stroke: "var(--rule)" }} dy={4} interval={3}
                      tickFormatter={(value) => String(value).slice(2)} />
                    <YAxis tick={{ fill: "var(--ink-muted)", fontSize: 11.5 }} tickLine={false} axisLine={false} width={40} />
                    <Tooltip {...tooltipStyle} />
                    <Bar isAnimationActive={false} dataKey="freezing" name="TRON USDT 加黑" fill="var(--tron)" radius={[3, 3, 0, 0]} maxBarSize={16} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <p className="footnote">
              {tron.source.note}。重取结果与交付版同窗数据集逐项一致说明计数可复现、回执可核验；
              TRON 的<strong>任意历史区块余额</strong>仍不可得（公开节点只执行最新合约状态），因此不做期末余额推断。
            </p>
          </div>
        </section>
      )}

      {second && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>单一来源复核：第二提供方对照</h2>
              <p>
                Dune 导入的 Base / Arbitrum 事件原先只有一个来源。此处用独立提供方复核：
                Arbitrum 全量重取逐条比对，Base 采用分层抽样（免费 RPC 限制 eth_getLogs 区间）。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${second.all_identical ? "ok" : "warn"}`}>
                {second.all_identical ? "全部一致" : "存在差异"}
              </span>
              <a className="btn-outline" href="/docs/second-source-verification.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/second-source-differences.csv" download>
                <ArrowDownToLine size={14} aria-hidden />差异明细
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>链</th>
                    <th>方式</th>
                    <th>第二提供方</th>
                    <th className="num">主来源事件</th>
                    <th className="num">复核量</th>
                    <th className="num">匹配</th>
                    <th className="num">缺失 / 差异</th>
                    <th>结论</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(second.chains).map(([chain, row]) => (
                    <tr key={chain}>
                      <td><strong>{CHAIN_META[chain as "base" | "arbitrum"]?.label ?? chain}</strong></td>
                      <td>{row.mode === "full" ? "全量逐条" : "分层抽样"}</td>
                      <td className="mono" style={{ fontSize: "0.72rem" }}>{row.provider ?? "—"}</td>
                      <td className="num">{formatNumber(row.primary_events)}</td>
                      <td className="num">{row.mode === "full" ? formatNumber(row.second_events) : formatNumber(row.sampled)}</td>
                      <td className="num"><strong>{formatNumber(row.matched)}</strong></td>
                      <td className="num">
                        {formatNumber(row.missing_in_second)}
                        <span className="muted"> / {formatNumber(row.field_mismatch_keys)}</span>
                      </td>
                      <td>
                        <span className={`pill-tag ${row.identical ? "ok" : "warn"}`}>
                          {row.identical ? "一致" : "不一致"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              {Object.values(second.chains).map((row) => row.limitations).filter(Boolean)[0] ??
                "免费额度内的独立提供方复核；两个来源的逐条记录与 SHA-256 见 comparison.json。"}
            </p>
          </div>
        </section>
      )}

      <div className="grid-2">
        {chainBlocks.map((chain) => (
          <section className="panel" key={`cutoff-${chain.chain}`}>
            <div className="panel-head">
              <div>
                <h2>{CHAIN_META[chain.chain].label} 截止余额 Top {chain.cutoff?.top_addresses.length ?? 0}</h2>
                <p className="mono" style={{ fontSize: "0.75rem" }}>
                  截止 {utc(chain.cutoff?.cutoff_block_time_utc)} · 区块 #{formatNumber(chain.cutoff?.cutoff_block)}
                </p>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>地址</th>
                      <th className="num">余额 (USDC)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(chain.cutoff?.top_addresses ?? []).length === 0 && (
                      <tr><td colSpan={2} className="muted">无可用截止余额</td></tr>
                    )}
                    {(chain.cutoff?.top_addresses ?? []).map((row) => (
                      <tr key={row.address}>
                        <td>
                          <button type="button" className="inline-link-btn mono" onClick={() => onSearchAddress(row.address)}>
                            {row.address}
                          </button>
                        </td>
                        <td className="num"><strong>{tokenFmt(row.balance_token)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="footnote">
                {formatNumber(chain.cutoff?.zero_balance)} / {formatNumber(chain.cutoff?.addresses)} 个截止时仍冻结地址余额为零；
                合计 {tokenFmt(chain.cutoff?.total_token)} {chain.token}。
              </p>
            </div>
          </section>
        ))}
      </div>

      {labels && (
        <div className="grid-2">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>交易所热/冷钱包标签覆盖</h2>
                <p>{formatNumber(labels.labels)} 条带日期标签，按实体与链分布</p>
              </div>
              <div className="view-actions">
                <a className="btn-outline" href="/exchange-labels.csv" download><ArrowDownToLine size={14} aria-hidden />标签 CSV</a>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>实体</th>
                      <th className="num">标签</th>
                      <th className="num">Ethereum</th>
                      <th className="num">Base</th>
                      <th className="num">Arbitrum</th>
                    </tr>
                  </thead>
                  <tbody>
                    {labels.entities.map((entity) => (
                      <tr key={entity.entity}>
                        <td>{entity.entity}</td>
                        <td className="num"><strong>{formatNumber(entity.labels)}</strong></td>
                        <td className="num">{formatNumber(entity.by_chain.ethereum)}</td>
                        <td className="num">{formatNumber(entity.by_chain.base)}</td>
                        <td className="num">{formatNumber(entity.by_chain.arbitrum)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="footnote">{labels.date_rule}</p>
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>冻结事件与交易所标签的重叠</h2>
                <p>仅当标签日期严格早于事件日期才计入；同日标签按日粒度不可判定</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>链</th>
                      <th className="num">检查的加黑事件</th>
                      <th className="num">重叠事件</th>
                      <th className="num">重叠地址</th>
                      <th>状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(labels.overlap).map(([chain, row]) => (
                      <tr key={chain}>
                        <td>{chain === "ethereum" ? "Ethereum" : CHAIN_META[chain as "base" | "arbitrum"]?.label ?? chain}</td>
                        <td className="num">{formatNumber(row.checked_events)}</td>
                        <td className="num"><strong>{row.freezing_events == null ? "—" : formatNumber(row.freezing_events)}</strong></td>
                        <td className="num">{row.addresses == null ? "—" : formatNumber(row.addresses)}</td>
                        <td>
                          <span className={`pill-tag ${row.status === "computed" ? "ok" : "warn"}`}>
                            {row.status === "computed" ? "已计算" : "事件缺失"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="footnote">
                标签来源 {labels.source.path}，SHA-256{" "}
                <span className="mono">{labels.source.sha256.slice(0, 16)}…</span>
                {labels.source.sha256_matches === false ? "（与声明摘要不一致）" : "（与声明一致）"}；
                唯一地址 {formatNumber(labels.unique_addresses)} 个（跨链去重）。重叠只统计加黑事件；
                把移除事件也计入时 Ethereum 为 4 起 / 2 个地址（与 exchange-outflow 文档口径一致）。
              </p>
            </div>
          </section>
        </div>
      )}

      {outflows && (ofac || cluster) && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>冻结前定向流出：OFAC 子集 vs 2026-10-29 集群</h2>
              <p>
                直接转出（tokens.transfers）到已标签交易所充值/热钱包地址的金额；窗口为冻结前 1 天与 7 天。
              </p>
            </div>
            <div className="view-actions">
              <a className="btn-outline" href="/docs/exchange-outflow.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />方法与边界
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>对照组</th>
                    <th className="num">事件 / 地址</th>
                    <th className="num">1 天总流出</th>
                    <th className="num">1 天流向交易所</th>
                    <th className="num">1 天占比</th>
                    <th className="num">7 天总流出</th>
                    <th className="num">7 天流向交易所</th>
                    <th className="num">7 天占比</th>
                  </tr>
                </thead>
                <tbody>
                  {ofac && (
                    <tr>
                      <td><strong>OFAC 匹配冻结起点</strong><div className="muted">USDT {formatNumber(ofac.tokens.USDT)} · USDC {formatNumber(ofac.tokens.USDC)}</div></td>
                      <td className="num">{formatNumber(ofac.events)} / {formatNumber(ofac.addresses)}</td>
                      <td className="num">{tokenFmt(ofac.windows["1d"].gross_token)}</td>
                      <td className="num">{tokenFmt(ofac.windows["1d"].labeled_token)}</td>
                      <td className="num">{pctFmt(ofac.windows["1d"].labeled_share)}</td>
                      <td className="num">{tokenFmt(ofac.windows["7d"].gross_token)}</td>
                      <td className="num">{tokenFmt(ofac.windows["7d"].labeled_token)}</td>
                      <td className="num">{pctFmt(ofac.windows["7d"].labeled_share)}</td>
                    </tr>
                  )}
                  {cluster && (
                    <tr>
                      <td><strong>2026-10-29 多地址集群</strong><div className="muted">公开诱因未知；含被冻结的交易所热钱包</div></td>
                      <td className="num">{formatNumber(cluster.events)} / {formatNumber(cluster.addresses)}</td>
                      <td className="num">{tokenFmt(cluster.windows["1d"].gross_token)}</td>
                      <td className="num">{tokenFmt(cluster.windows["1d"].labeled_token)}</td>
                      <td className="num"><strong>{pctFmt(cluster.windows["1d"].labeled_share)}</strong></td>
                      <td className="num">{tokenFmt(cluster.windows["7d"].gross_token)}</td>
                      <td className="num">{tokenFmt(cluster.windows["7d"].labeled_token)}</td>
                      <td className="num"><strong>{pctFmt(cluster.windows["7d"].labeled_share)}</strong></td>
                    </tr>
                  )}
                  {clusterRest && (
                    <tr>
                      <td><strong>集群 · 剔除 {clusterRest.entity} 热钱包</strong><div className="muted mono" style={{ fontSize: "0.7rem" }}>{shortAddr(clusterRest.address)}</div></td>
                      <td className="num">{formatNumber(clusterRest.events)} / {formatNumber(clusterRest.addresses)}</td>
                      <td className="num">{tokenFmt(clusterRest.windows["1d"].gross_token)}</td>
                      <td className="num">{tokenFmt(clusterRest.windows["1d"].labeled_token)}</td>
                      <td className="num">{pctFmt(clusterRest.windows["1d"].labeled_share)}</td>
                      <td className="num">{tokenFmt(clusterRest.windows["7d"].gross_token)}</td>
                      <td className="num">{tokenFmt(clusterRest.windows["7d"].labeled_token)}</td>
                      <td className="num">{pctFmt(clusterRest.windows["7d"].labeled_share)}</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="table-wrap" style={{ marginTop: 16 }}>
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>集群冻结事件（按 1 天流出降序）</th>
                    <th>代币</th>
                    <th className="num">冻结时间</th>
                    <th className="num">1 天流出</th>
                    <th className="num">1 天流向交易所</th>
                    <th className="num">7 天流出</th>
                    <th className="num">转出笔数</th>
                  </tr>
                </thead>
                <tbody>
                  {(outflows.top_events.oct29_2026_cluster ?? []).map((row) => (
                    <tr key={`${row.address}-${row.token}`}>
                      <td>
                        <button type="button" className="inline-link-btn mono" onClick={() => onSearchAddress(row.address)}>
                          {shortAddr(row.address)}
                        </button>
                      </td>
                      <td>{row.token}</td>
                      <td className="num nowrap mono">{utc(row.freeze_time_utc)}</td>
                      <td className="num">{tokenFmt(row.gross_1d_token)}</td>
                      <td className="num">{tokenFmt(row.labeled_1d_token)}</td>
                      <td className="num">{tokenFmt(row.gross_7d_token)}</td>
                      <td className="num">{formatNumber(row.transfer_count)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="footnote">
              {ofac && `OFAC 子集：1 天窗口内有转出的起点 ${formatNumber(ofac.windows["1d"].events_with_outflow)} 个、7 天 ${formatNumber(ofac.windows["7d"].events_with_outflow)} 个，其中流向标签交易所 ${formatNumber(ofac.windows["7d"].events_with_labeled_outflow)} 个；`}
              {cluster && `集群：1 天窗口内有转出的事件 ${formatNumber(cluster.windows["1d"].events_with_outflow)} / ${formatNumber(cluster.events)} 个；`}
              {outflows.method?.scope as string}
              。执行 ID：OFAC <span className="mono">{outflows.executions.ofac || "—"}</span>，集群{" "}
              <span className="mono">{outflows.executions.cluster || "—"}</span>。
              交易所热钱包转出可能包含内部归集/运营动作，不解释为用户行为；集群公开触发原因未知，结论仅作描述。
            </p>
          </div>
        </section>
      )}

      {exchangeEntities && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>定向流出的交易所归因（按实体，含前 30 天对照）</h2>
              <p>
                把「流向标签交易所」拆成具体交易所与钱包类型（热钱包 / 充值地址），
                并用冻结前第 31–60 天作对照：如果冻结窗口的份额没有明显高于对照，就不能说存在异常集中。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${exchangeEntities.reconcile.mismatched.length ? "warn" : "ok"}`}>
                {exchangeEntities.reconcile.mismatched.length
                  ? `${exchangeEntities.reconcile.mismatched.length} 个口径不一致`
                  : "口径与已发布 30d 份额一致"}
              </span>
              <a className="btn-outline" href="/docs/exchange-outflow.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
            </div>
          </div>
          <div className="panel-body">
            {Object.entries(exchangeEntities.cohorts).map(([cohort, data]) => {
              const delta = data.labeled_share_30d != null && data.labeled_share_prior30d != null
                ? (data.labeled_share_30d - data.labeled_share_prior30d) * 100
                : null
              return (
                <div key={cohort} style={{ marginBottom: "1.1rem" }}>
                  <div className="kv-list">
                    <div className="kv-row">
                      <span>
                        {cohort === "oct29_2026_cluster" ? "2026-10-29 集群" : "OFAC 匹配起点"}
                        {" · "}冻结前 30 天流向标签交易所
                      </span>
                      <strong className="tabular">
                        {pctFmt(String(data.labeled_share_30d ?? ""))}
                        <span className="muted">
                          {" "}· 对照（前 30 天）{pctFmt(String(data.labeled_share_prior30d ?? ""))}
                          {delta != null && ` · 差 ${delta >= 0 ? "+" : ""}${delta.toFixed(2)}pp`}
                        </span>
                      </strong>
                    </div>
                    <div className="kv-row">
                      <span>剔除 Binance 热钱包种子后</span>
                      <strong className="tabular">
                        {pctFmt(String(data.excluding_hot_wallet.labeled_share_30d ?? ""))}
                        <span className="muted">
                          {" "}· 对照 {pctFmt(String(data.excluding_hot_wallet.labeled_share_prior30d ?? ""))}
                        </span>
                      </strong>
                    </div>
                  </div>
                  <div className="table-wrap">
                    <table className="data-table compact">
                      <thead>
                        <tr>
                          <th>交易所</th>
                          <th>类型</th>
                          <th className="num">30d 金额</th>
                          <th className="num">30d 份额</th>
                          <th className="num">对照份额</th>
                          <th className="num">笔数</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.top_entities.map((row) => (
                          <tr key={`${cohort}-${row.entity}-${row.label_type}`}>
                            <td>{row.entity}</td>
                            <td className="muted">{row.label_type === "deposit" ? "充值地址" : "热钱包"}</td>
                            <td className="num">{tokenFmt(row.labeled_30d_token)}</td>
                            <td className="num">{row.share_30d == null ? "—" : pctFmt(String(row.share_30d))}</td>
                            <td className="num muted">{row.share_prior30d == null ? "—" : pctFmt(String(row.share_prior30d))}</td>
                            <td className="num">{formatNumber(row.tx)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )
            })}
            <p className="footnote">
              {exchangeEntities.window}；分母是该队列全部种子的同期总流出（含无标签的种子）。
              核对：实体拆分合计的 30d 份额与已发布敏感性结果
              {exchangeEntities.reconcile.mismatched.length ? "不一致（见警告）" : "一致"}。
              只统计直接转出；热钱包转出可能包含交易所内部归集；集群公开触发原因未知，结论仅作描述。
              <br />
              {exchangeEntities.generated_at_utc && `生成 ${utc(exchangeEntities.generated_at_utc)} · `}
              执行 ID <span className="mono">{exchangeEntities.source.execution_id || "—"}</span>
            </p>
          </div>
        </section>
      )}

      {postUnfreeze && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>解冻之后：资金去哪了（ETH 30 天窗）与 L2 冻结前转出</h2>
              <p>
                对 2024-01 之后的 Ethereum 解冻事件，比较解冻后 30 天与解冻前 30 天的直接转出；
                单列 2025-03 Tornado 除名批次（Van Loon）。L2 部分检查 Base/Arbitrum 冻结地址在冻结前 30 天有没有转出。
              </p>
            </div>
            <div className="view-actions">
              <a className="btn-outline" href="/docs/post-unfreeze-flows.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>队列</th>
                    <th className="num">有活动地址</th>
                    <th className="num">解冻后流出</th>
                    <th className="num">30d 流向交易所</th>
                    <th className="num">解冻前 30d 份额</th>
                    <th className="num">充值 / 热钱包</th>
                    <th className="num">首次流出中位</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(postUnfreeze.cohorts).map(([cohort, row]) => (
                    <tr key={cohort}>
                      <td>{cohort === "van_loon_2025" ? "Van Loon 除名批次（2025-03）" : "其他解冻"}</td>
                      <td className="num">{formatNumber(row.events_with_activity)} / {formatNumber(row.with_outflow_after)}</td>
                      <td className="num">{tokenFmt(row.gross_after_token)}</td>
                      <td className="num">{pctFmt(String(row.labeled_share_after ?? ""))}</td>
                      <td className="num muted">{pctFmt(String(row.labeled_share_before ?? ""))}</td>
                      <td className="num">
                        {row.deposit_share_of_labeled == null ? "—" : `${(row.deposit_share_of_labeled * 100).toFixed(0)}% / ${(row.hot_share_of_labeled! * 100).toFixed(0)}%`}
                      </td>
                      <td className="num">{row.median_first_outflow_hours == null ? "—" : `${row.median_first_outflow_hours.toFixed(1)}h`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {l2PreFreeze && (
              <div className="table-wrap" style={{ marginTop: "0.8rem" }}>
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>L2 链</th>
                      <th className="num">冻结事件</th>
                      <th className="num">冻结前 30d 有转出的地址</th>
                      <th className="num">30d 转出</th>
                      <th className="num">流向交易所</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(l2PreFreeze.chains).map(([chain, row]) => (
                      <tr key={chain}>
                        <td>{chain === "base" ? "Base" : "Arbitrum"}</td>
                        <td className="num">{formatNumber(row.freezing_events)}</td>
                        <td className="num">{formatNumber(row.addresses_with_outflow_30d)}</td>
                        <td className="num">{tokenFmt(row.gross_30d_token)}</td>
                        <td className="num">{pctFmt(String(row.labeled_share_30d ?? ""))}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="footnote">
              「有活动地址」= 解冻前后 30 天内有 USDT/USDC 转出的地址数（不是全部解冻事件）。
              解冻前窗口受"地址当时是否真的可转账"影响（可能因币种不同/重复冻结而失真），因此主要看解冻后；
              Van Loon 批次的解冻前窗口为 0 是结构性原因（当时处于黑名单）。
              L2：{Object.values(l2PreFreeze?.chains ?? {}).reduce((sum, row) => sum + row.freezing_events, 0)} 个冻结事件中只有{" "}
              {Object.values(l2PreFreeze?.chains ?? {}).reduce((sum, row) => sum + row.addresses_with_outflow_30d, 0)} 个地址在冻结前 30 天有过转出——
              L2 冻结多发生在资金转出之前。
              <br />
              {postUnfreeze.generated_at_utc && `生成 ${utc(postUnfreeze.generated_at_utc)} · `}
              执行 ID <span className="mono">{postUnfreeze.source.execution_id || "—"}</span> /{" "}
              <span className="mono">{l2PreFreeze?.source.execution_id || "—"}</span>
            </p>
          </div>
        </section>
      )}

      {trackerCoverage && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>TronScan 覆盖对照（固定快照）</h2>
              <p>
                把我们的 TronGrid 事件表与 TronScan 黑名单快照按交易哈希双向对齐：
                看我们的事件有多少被追踪器收录，也看追踪器在同一窗口内有多少行我们表里没有。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${(trackerCoverage.coverage.freezing_coverage_pct ?? 0) > 95 ? "ok" : "warn"}`}>
                覆盖 {trackerCoverage.coverage.freezing_coverage_pct ?? "—"}%
              </span>
              <a className="btn-outline" href="/docs/tracker-coverage.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/tracker-coverage-evidence.csv" download>
                <ArrowDownToLine size={14} aria-hidden />差异明细
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="grid-2" style={{ gap: 18 }}>
              <div className="kv-list">
                <div className="kv-row">
                  <span>快照（行 / 抓取时间）</span>
                  <strong className="tabular">
                    {formatNumber(trackerCoverage.tracker.rows)} · {utc(trackerCoverage.tracker.retrieved_at_utc)}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>我们窗口内加黑 / 移除</span>
                  <strong className="tabular">
                    {formatNumber(trackerCoverage.coverage.ours_freezing)} / {formatNumber(trackerCoverage.coverage.ours_unfreezing)}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>被追踪器收录</span>
                  <strong className="tabular">
                    {formatNumber(trackerCoverage.coverage.freezing_matched_in_tracker)}
                    <span className="muted"> · 缺 {formatNumber(trackerCoverage.coverage.freezing_missing_in_tracker)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>追踪器窗口内未匹配</span>
                  <strong className="tabular">
                    {formatNumber(trackerCoverage.coverage.tracker_rows_in_window_unmatched)}
                    <span className="muted"> / {formatNumber(trackerCoverage.coverage.tracker_rows_in_window)}</span>
                  </strong>
                </div>
                <div className="kv-row">
                  <span>重复交易哈希</span>
                  <strong className="tabular">{formatNumber(trackerCoverage.coverage.duplicate_transaction_hashes)}</strong>
                </div>
                <div className="kv-row">
                  <span>快照 SHA-256</span>
                  <strong className="mono" style={{ fontSize: "0.72rem" }}>
                    {trackerCoverage.tracker.sha256.slice(0, 24)}…
                  </strong>
                </div>
              </div>
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>年份</th>
                      <th className="num">我们加黑</th>
                      <th className="num">被收录</th>
                      <th className="num">覆盖率</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(trackerCoverage.coverage.by_year).map(([year, row]) => (
                      <tr key={year}>
                        <td>{year}</td>
                        <td className="num">{formatNumber(row.ours)}</td>
                        <td className="num">{formatNumber(row.matched)}</td>
                        <td className="num">{row.coverage_pct == null ? "—" : `${row.coverage_pct}%`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <p className="footnote">
              快照 {trackerCoverage.tracker.path}（SHA-256 {trackerCoverage.tracker.sha256.slice(0, 16)}…）；
              覆盖按交易哈希匹配、未做地址/金额二次校验；追踪器口径随快照变化，结论只绑定这一次快照。
              <br />
              {provenanceLine(trackerCoverage)}
            </p>
          </div>
        </section>
      )}

      {exchangeDaily && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>冻结前 60 天逐日流向与冻结地址的充值地址身份</h2>
              <p>
                把 1d/7d/30d 三个窗口点升级成逐日曲线（按冻结当天对齐），并展示回导的充值地址标签：
                我们冻结过的 EVM 地址里有多少本身就是交易所充值地址。
              </p>
            </div>
            <div className="view-actions">
              <a className="btn-outline" href="/docs/exchange-outflow.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
            </div>
          </div>
          <div className="panel-body">
            {Object.entries(exchangeDaily.cohorts).map(([cohort, data]) => {
              const points = data.series.map((point) => ({
                day: point.day,
                withHot: (point.share ?? 0) * 100,
                withoutHot: (point.share_excluding_hot_wallet ?? 0) * 100,
              }))
              return (
                <div key={cohort} style={{ marginBottom: "1rem" }}>
                  <div className="kv-row" style={{ marginBottom: "0.3rem" }}>
                    <strong>{cohort === "oct29_2026_cluster" ? "2026-10-29 集群" : "OFAC 匹配起点"}</strong>
                    <span className="muted">逐日「流向标签交易所」份额（%）</span>
                  </div>
                  {data.series.some((point) => point.share != null) ? (
                    <ResponsiveContainer width="100%" height={190}>
                      <LineChart data={points} margin={{ top: 4, right: 12, bottom: 0, left: -18 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
                        <XAxis dataKey="day" tick={{ fontSize: 10 }} interval={9} />
                        <YAxis tick={{ fontSize: 10 }} domain={[0, 100]} />
                        <Tooltip
                          formatter={(value) => `${Number(value ?? 0).toFixed(2)}%`}
                          labelFormatter={(day) => `冻结前 ${Math.abs(Number(day))} 天`}
                        />
                        <Line type="monotone" dataKey="withHot" name="含热钱包" stroke="var(--eth)" dot={false} strokeWidth={2} />
                        <Line type="monotone" dataKey="withoutHot" name="剔除热钱包种子" stroke="var(--warn)" dot={false} strokeWidth={2} />
                      </LineChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="muted">该队列在冻结前 60 天没有可用的逐日流出记录。</p>
                  )}
                  <div className="table-wrap">
                    <table className="data-table compact">
                      <thead>
                        <tr>
                          <th>冻结前</th>
                          <th className="num">1 天</th>
                          <th className="num">3 天</th>
                          <th className="num">7 天</th>
                          <th className="num">14 天</th>
                          <th className="num">30 天</th>
                          <th className="num">60 天</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>份额（含热钱包）</td>
                          {["-1", "-3", "-7", "-14", "-30", "-60"].map((key) => (
                            <td className="num" key={key}>{pctFmt(String(data.checkpoints[key]?.share ?? ""))}</td>
                          ))}
                        </tr>
                        <tr>
                          <td>份额（剔除热钱包）</td>
                          {["-1", "-3", "-7", "-14", "-30", "-60"].map((key) => (
                            <td className="num" key={key}>{pctFmt(String(data.checkpoints[key]?.share_excluding_hot_wallet ?? ""))}</td>
                          ))}
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )
            })}
            {depositLabels && (
              <div>
                <div className="kv-row">
                  <span>冻结过的 EVM 地址中，本身是交易所充值地址的</span>
                  <strong className="tabular">{formatNumber(depositLabels.frozen_addresses.total)} 个</strong>
                </div>
                <div className="table-wrap">
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th>交易所</th>
                        <th className="num">数量</th>
                        <th>示例地址</th>
                      </tr>
                    </thead>
                    <tbody>
                      {depositLabels.frozen_addresses.by_entity.slice(0, 6).map((row) => (
                        <tr key={row.entity}>
                          <td>{row.entity}</td>
                          <td className="num">{formatNumber(row.count)}</td>
                          <td className="mono muted" style={{ fontSize: "0.7rem" }}>
                            {depositLabels.frozen_addresses.sample.filter((item) => item.entity === row.entity).slice(0, 2).map((item) => shortAddr(item.address)).join(" · ") || "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
            <p className="footnote">
              逐日曲线按"冻结前第 N 天"对齐后汇总，day=-1 为冻结前 24 小时；「剔除热钱包」同时剔除 Binance 热钱包
              <span className="mono"> 0x28c6…1d60 </span>作为种子。充值地址来自 <span className="mono">cex.deposit_addresses</span>，
              与只导出热钱包的旧标签表互补（旧表只命中 2 个冻结地址）。
              <br />
              {exchangeDaily.generated_at_utc && `生成 ${utc(exchangeDaily.generated_at_utc)} · `}
              执行 ID <span className="mono">{exchangeDaily.source.execution_id || "—"}</span> /{" "}
              <span className="mono">{depositLabels?.source.execution_id || "—"}</span>
            </p>
          </div>
        </section>
      )}

      {walletGraph && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>转账图聚类（共同对手方，7 天窗口）</h2>
              <p>
                对 105 个冻结种子取冻结前 7 天的直接转入/转出对手方，把共享对手方的种子连通；
                再用 OpenSanctions 的实体归属（OFAC 持有人名称）检验簇的纯度。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${(walletGraph.totals.mean_entity_purity ?? 0) >= 0.8 ? "ok" : "warn"}`}>
                {walletGraph.totals.clusters} 簇 / 纯度 {walletGraph.totals.mean_entity_purity ?? "—"}
              </span>
              <a className="btn-outline" href="/docs/wallet-graph-clustering.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/wallet-graph-edges.csv" download>
                <ArrowDownToLine size={14} aria-hidden />共享对手方
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>簇</th>
                    <th className="num">成员</th>
                    <th className="num">共享对手方</th>
                    <th className="num">有实体标注</th>
                    <th className="num">纯度</th>
                    <th>主导实体 / 主要对手方</th>
                  </tr>
                </thead>
                <tbody>
                  {walletGraph.clusters.map((cluster, index) => (
                    <tr key={index}>
                      <td><strong>#{index + 1}</strong><div className="muted">{Object.entries(cluster.cohorts).map(([k, v]) => `${k === "oct29_2026_cluster" ? "10-29 集群" : "OFAC"}:${v}`).join(" · ")}</div></td>
                      <td className="num">{formatNumber(cluster.members)}</td>
                      <td className="num">{formatNumber(cluster.shared_counterparties)}</td>
                      <td className="num">{formatNumber(cluster.captioned_members)}</td>
                      <td className="num">{cluster.entity_purity == null ? "—" : cluster.entity_purity.toFixed(2)}</td>
                      <td>
                        <div><strong>{cluster.dominant_entity || "未标注"}</strong></div>
                        <div className="mono muted" style={{ fontSize: "0.7rem" }}>
                          {cluster.top_counterparties.slice(0, 3).map((cp) => `${shortAddr(cp.address)}${cp.label ? `(${cp.label})` : ""}`).join(" · ")}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              种子 {formatNumber(walletGraph.seeds.total)} 个（OFAC {formatNumber(walletGraph.seeds.ofac_matched_starts)} / 集群 {formatNumber(walletGraph.seeds.oct29_2026_cluster)}），
              共享对手方 {formatNumber(walletGraph.shared_counterparties)} 个；
              已剔除交易所热钱包种子 <span className="mono">{walletGraph.excluded_seeds.map(shortAddr).join(", ") || "—"}</span>，
              否则它的三万多个对手方会把所有地址连成一簇。纯度 = 主导实体人数 / 有实体标注的成员数；
              簇内若主要靠交易所热钱包相连，只能说明"共用交易所通道"，不等于同一实体。
              <br />
              {provenanceLine(walletGraph)}
            </p>
          </div>
        </section>
      )}

      {sensitivity && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>流出窗口敏感性（6h → 30d）</h2>
              <p>
                同一批冻结起点，把"冻结前多久的流出"从 6 小时拉到 30 天：份额是否稳定，
                还是由窗口长度决定。集群同时给出剔除 Binance 热钱包后的对照。
              </p>
            </div>
            <div className="view-actions">
              <span className={`pill-tag ${sensitivity.cohorts.ofac_matched_starts?.by_window["30d"]?.labeled_share ? "warn" : "ok"}`}>
                OFAC 30 天仍近零
              </span>
              <a className="btn-outline" href="/docs/outflow-window-sensitivity.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>队列</th>
                    {sensitivity.windows.map((window) => <th key={window} className="num">{window}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(sensitivity.cohorts).map(([cohort, block]) => (
                    <tr key={cohort}>
                      <td>
                        <strong>{cohort === "ofac_matched_starts" ? "OFAC 匹配起点" : "2026-10-29 集群"}</strong>
                        <div className="muted">{formatNumber(block.events)} 事件</div>
                      </td>
                      {sensitivity.windows.map((window) => (
                        <td key={window} className="num">
                          {pctFmt(block.by_window[window]?.labeled_share)}
                        </td>
                      ))}
                    </tr>
                  ))}
                  {sensitivity.cohorts.oct29_2026_cluster?.excluding_hot_wallet && (
                    <tr>
                      <td>
                        <strong>集群 · 剔除热钱包</strong>
                        <div className="muted">2 个 0x28c6… 事件</div>
                      </td>
                      {sensitivity.windows.map((window) => (
                        <td key={window} className="num">
                          {pctFmt(sensitivity.cohorts.oct29_2026_cluster.excluding_hot_wallet!.by_window[window]?.labeled_share)}
                        </td>
                      ))}
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              执行 ID <span className="mono">{sensitivity.source.execution_id || "—"}</span>；
              SQL <span className="mono">{sensitivity.source.query}</span>（sha256{" "}
              {(sensitivity.source.sql_sha256 ?? "").slice(0, 12)}…）。
              份额 = 流向标签交易所的金额 / 同期总流出；OFAC 队列在 6h/12h/1d 窗口内总流出为 0，
              因此显示为「—」而不是 0%。
              <br />
              {provenanceLine(sensitivity)}
            </p>
          </div>
        </section>
      )}

      {courts && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>司法文书地址抽取（CourtListener RECAP）</h2>
              <p>
                系统化枚举加密冻结相关联邦案件（稳定币没收、Tether/Circle 冻结诉讼、Tornado Cash 制裁），
                从免费 RECAP 存档的 PDF 中抽取 EVM / TRON 地址，并与我们的冻结表精确匹配。
              </p>
            </div>
            <div className="view-actions">
              <span className="pill-tag ok">
                命中 {formatNumber(courts.totals.addresses_in_our_tables)} 个地址 / {formatNumber(courts.totals.cases_with_matches)} 宗案件
              </span>
              <a className="btn-outline" href="/docs/court-dockets.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/court-docket-addresses.csv" download>
                <ArrowDownToLine size={14} aria-hidden />命中明细
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="grid-2" style={{ gap: 18 }}>
              <div className="kv-list">
                <div className="kv-row">
                  <span>案件 / 文书（可用 / 总计）</span>
                  <strong className="tabular">
                    {formatNumber(courts.totals.dockets)} · {formatNumber(courts.totals.documents_available)} / {formatNumber(courts.totals.documents_total)}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>已解析文书 / 抽出的唯一地址</span>
                  <strong className="tabular">
                    {formatNumber(courts.totals.documents_scanned)} / {formatNumber(courts.totals.unique_addresses)}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>API 速率与缓存</span>
                  <strong style={{ fontSize: "0.78rem" }}>{courts.source.rate_limit}</strong>
                </div>
                <div className="kv-row">
                  <span>检索式</span>
                  <strong style={{ fontSize: "0.76rem" }}>{Object.keys(courts.source.queries).length} 组固定查询</strong>
                </div>
              </div>
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>案件</th>
                      <th className="num">文书</th>
                      <th className="num">地址</th>
                      <th className="num">命中</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...courts.dockets]
                      .filter((row) => row.addresses_found > 0)
                      .sort((a, b) => b.matched_addresses - a.matched_addresses)
                      .slice(0, 8)
                      .map((row) => (
                        <tr key={row.docket_id}>
                          <td>
                            <div style={{ maxWidth: 260, whiteSpace: "normal" }}>{row.case_name}</div>
                            <div className="muted mono" style={{ fontSize: "0.7rem" }}>
                              {row.docket_number} · {row.date_filed ?? "—"}
                            </div>
                          </td>
                          <td className="num">{formatNumber(row.documents_available)}</td>
                          <td className="num">{formatNumber(row.addresses_found)}</td>
                          <td className="num"><strong>{formatNumber(row.matched_addresses)}</strong></td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
            <p className="footnote">
              只统计免费 RECAP 存档里实际可下载的文书（{formatNumber(courts.totals.documents_available)} / {formatNumber(courts.totals.documents_total)}），
              未上传的 PACER 文书无法抽取；地址用正则从 PDF 文本提取，命中要求与我们的地址表逐字符一致。
              检索结果与 PDF 均缓存并记录 SHA-256，重跑不重复消耗 API 额度。
            </p>
          </div>
        </section>
      )}

      {sanctions && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>多名单制裁匹配（OpenSanctions 快照）</h2>
              <p>
                交付版的匹配只用了 OFAC。这里用 OpenSanctions 聚合快照（US OFAC / UK FCDO / IL MOD /
                JP MOF / FR Trésor 等）按地址精确匹配，量化"只看 OFAC"漏掉了多少。
              </p>
            </div>
            <div className="view-actions">
              <span className="pill-tag ok">快照 {formatNumber(sanctions.source.wallets)} 个钱包地址</span>
              <a className="btn-outline" href="/docs/sanctions-multi-list.md" target="_blank" rel="noreferrer">
                <FileText size={14} aria-hidden />口径与边界
              </a>
              <a className="btn-outline" href="/sanctions-multi-list-matches.csv" download>
                <ArrowDownToLine size={14} aria-hidden />命中明细
              </a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>链</th>
                    <th className="num">地址数</th>
                    <th className="num">命中任意名单</th>
                    <th className="num">其中 OFAC</th>
                    <th className="num">仅非 OFAC</th>
                    <th className="num">命中率</th>
                    <th>主要名单</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(sanctions.chains).map(([chain, row]) => (
                    <tr key={chain}>
                      <td><strong>{CHAIN_META[chain as "base" | "arbitrum"]?.label ?? ({ ethereum: "Ethereum", tron: "TRON" } as Record<string, string>)[chain] ?? chain}</strong></td>
                      <td className="num">{formatNumber(row.addresses)}</td>
                      <td className="num"><strong>{formatNumber(row.matched_any)}</strong></td>
                      <td className="num">{formatNumber(row.matched_ofac)}</td>
                      <td className="num">
                        <strong style={{ color: row.matched_only_other_lists ? "var(--warn)" : undefined }}>
                          {formatNumber(row.matched_only_other_lists)}
                        </strong>
                      </td>
                      <td className="num">{row.matched_share_pct == null ? "—" : `${row.matched_share_pct}%`}</td>
                      <td className="mono" style={{ fontSize: "0.7rem" }}>
                        {Object.entries(row.by_list).slice(0, 3).map(([name, count]) => `${name}: ${count}`).join(" · ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              快照 {utc(sanctions.source.retrieved_at_utc)}，来源 {sanctions.source.url ?? "—"}，SHA-256{" "}
              <span className="mono">{(sanctions.source.raw_sha256 ?? "").slice(0, 16)}…</span>。
              按地址精确匹配（TRON 先转 Base58Check）；"仅非 OFAC"包含 IL MOD 反恐融资钱包清单
              （属政府限制/扣押名单，不等同 OFAC 制裁），结论只做描述、不推断法律状态。
              <br />
              {provenanceLine(sanctions)}
            </p>
          </div>
        </section>
      )}

      {blocksecSnapshots.length > 0 && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>BlockSec 追踪器快照对照</h2>
              <p>固定快照用于外部交叉核对，仅含各追踪器最近 100 条，不能与本地全量事件数直接比较</p>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>快照</th>
                    <th>抓取时间</th>
                    <th className="num">返回行数</th>
                    <th>按 chain_id 分布</th>
                    <th className="num">冻结 / 解冻</th>
                  </tr>
                </thead>
                <tbody>
                  {blocksecSnapshots.map((snapshot) => (
                    <tr key={snapshot.source}>
                      <td>{snapshot.source_name}</td>
                      <td className="num nowrap mono">{utc(snapshot.retrieved_at_utc)}</td>
                      <td className="num">{formatNumber(snapshot.rows)}</td>
                      <td className="mono">
                        {Object.entries(snapshot.by_chain_id).map(([id, count]) => `#${id}: ${count}`).join(" · ")}
                      </td>
                      <td className="num nowrap">
                        {formatNumber(snapshot.by_event_type.freeze)} / {formatNumber(snapshot.by_event_type.unfreeze)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              快照原始文件 SHA-256 记录在 <span className="mono">data/observations/trackers/manifest.json</span>；
              与本地事件的逐日对照见 <span className="mono">docs/dune-worklog.md</span>。
            </p>
          </div>
        </section>
      )}

      <p className="footnote">
        扩展层生成时间 {utc(expansion.generated_at_utc)}（schema <span className="mono">{expansion.schema_version}</span>）；
        数据源 {presentSources} / {expansion.sources.length} 个文件就位。所有数字均从本地固定文件重算，
        缺失文件按块降级为空值并列入上方提示，不做插值或补造。
      </p>
    </div>
  )
}
