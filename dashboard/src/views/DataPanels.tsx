import { useState } from "react"
import { ArrowDownToLine, CircleAlert, FileText } from "lucide-react"
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { formatNumber, utc, type ExpansionChain, type Overview } from "@/data"
import { LiquidSegment } from "../components/LiquidControls"
import { CHAIN_META, ChainFacts, IntegrityPill, provenanceLine, tokenFmt, tooltipStyle } from "./expansionShared"

export function DataPanels({ data, onSearchAddress }: {
  data: Overview
  onSearchAddress?: (addr: string) => void
}) {
  const [eventType, setEventType] = useState<"freezing" | "unfreezing">("freezing")
  const expansion = data.expansion
  if (!expansion) return null
  const base = expansion.chains.base
  const arbitrum = expansion.chains.arbitrum
  const totals = expansion.totals
  const labels = expansion.exchange_labels
  const tron = expansion.tron_crosscheck
  const second = expansion.second_source
  const trackerCoverage = expansion.tracker_coverage
  const blocksecSnapshots = (expansion.tracker_cross_check ?? []).filter(
    (snapshot) => Object.keys(snapshot.by_event_type ?? {}).length > 0,
  )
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

  return (
    <div className="stack-lg">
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
                          <button type="button" className="inline-link-btn mono" onClick={() => onSearchAddress?.(row.address)}>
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

    </div>
  )
}
