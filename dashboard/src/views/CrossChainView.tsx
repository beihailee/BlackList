import { useState } from "react"
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { ArrowDownToLine, FileText } from "lucide-react"
import { formatNumber, utc, type Overview, type TrendPoint } from "@/data"
import { LiquidSegment } from "../components/LiquidControls"

const amountFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 })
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
  cursor: { stroke: "var(--rule-strong)", strokeDasharray: "3 3" },
}

export function CrossChainView({ data }: { data: Overview }) {
  const [comparison, setComparison] = useState<"chain" | "issuer">("chain")
  const [eventType, setEventType] = useState<"freezing" | "unfreezing">("freezing")
  const [year, setYear] = useState("all")

  const study = data.aligned_study
  if (!study) {
    return (
      <div className="panel">
        <div className="panel-body">未加载到同窗研究数据，请运行 <code>python3 scripts/build_aligned_study.py</code> 后刷新。</div>
      </div>
    )
  }

  const years = [...new Set(study.trend.map((p) => p.month.slice(0, 4)))].reverse()
  const trendRows = study.trend.filter((p) => year === "all" || p.month.startsWith(year))
  const groups = comparison === "chain"
    ? [
      { id: "eth_usdt", label: "Ethereum USDT", color: "var(--eth)", hex: "#2F45C5" },
      { id: "tron_usdt", label: "TRON USDT", color: "var(--tron)", hex: "#C8372D" },
    ]
    : [
      { id: "eth_usdt", label: "Ethereum USDT", color: "var(--eth)", hex: "#2F45C5" },
      { id: "eth_usdc", label: "Ethereum USDC", color: "var(--usdc)", hex: "#0E7490" },
    ]

  const chartPoints = trendRows.map((row) => ({
    month: row.month,
    first: row[`${groups[0].id}_${eventType}` as keyof TrendPoint] as number,
    second: row[`${groups[1].id}_${eventType}` as keyof TrendPoint] as number,
  }))

  const firstTotal = chartPoints.reduce((s, p) => s + p.first, 0)
  const secondTotal = chartPoints.reduce((s, p) => s + p.second, 0)

  const scale = 10 ** study.decimals
  const burnRows = study.months
    .filter((m) => year === "all" || m.month.startsWith(year))
    .map((m) => ({
      month: m.month,
      ethereum: Number(m.ethereum_destroyed_raw) / scale,
      tron: Number(m.tron_destroyed_raw) / scale,
    }))

  const eth = study.chains.find((c) => c.chain === "ethereum")!
  const tron = study.chains.find((c) => c.chain === "tron")!
  const displayAmt = (raw: string | null) => raw == null ? "缺少归档状态" : amountFmt.format(Number(raw) / scale)

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>冻结规模与分布</h1>
          <p>
            严格对齐 33 个完整自然月（2024-01 至 2026-09 UTC）：加黑趋势、销毁规模、期末余额与截止余额；L2 与 TRON 的覆盖与验证细节见「数据与验证」。
          </p>
        </div>
        <div className="view-actions">
          <a className="btn-outline" href="/docs/aligned-study.md" target="_blank" rel="noreferrer"><FileText size={14} aria-hidden />口径文档</a>
          <a className="btn-outline" href="/study-events.csv" download><ArrowDownToLine size={14} aria-hidden />逐笔事件 (13,647)</a>
          <a className="btn-outline" href="/study-monthly.csv" download><ArrowDownToLine size={14} aria-hidden />月度汇总</a>
          <a className="btn-outline" href="/study-cutoff.csv" download><ArrowDownToLine size={14} aria-hidden />期末地址 (11,786)</a>
        </div>
      </header>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>月度黑名单事件走势</h2>
            <p>支持按跨链（USDT）或同链发行人（Ethereum USDT vs USDC）、事件类型与年份筛选</p>
          </div>
          <div className="view-actions">
            <LiquidSegment
              ariaLabel="比较维度"
              value={comparison}
              onChange={setComparison}
              options={[
                { id: "chain", label: "USDT 跨链" },
                { id: "issuer", label: "Ethereum 发行人" },
              ]}
            />
            <LiquidSegment
              ariaLabel="事件类型"
              value={eventType}
              onChange={setEventType}
              options={[
                { id: "freezing", label: "加黑" },
                { id: "unfreezing", label: "移除" },
              ]}
            />
            <LiquidSegment
              ariaLabel="年份筛选"
              value={year}
              onChange={setYear}
              options={[{ id: "all", label: "全部" }, ...years.map((y) => ({ id: y, label: y }))]}
            />
          </div>
        </div>
        <div className="panel-body">
          <div className="chart-legend-bar">
            <span className="chart-legend-item">
              <i style={{ background: groups[1].color }} />
              {groups[1].label}
              <strong className="tabular">{formatNumber(secondTotal)} 次</strong>
            </span>
            <span className="chart-legend-item">
              <i style={{ background: groups[0].color }} />
              {groups[0].label}
              <strong className="tabular">{formatNumber(firstTotal)} 次</strong>
            </span>
          </div>
          <div style={{ width: "100%", height: 276 }}>
            <ResponsiveContainer>
              <AreaChart data={chartPoints} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="gradSecond" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={groups[1].hex} stopOpacity={0.18} />
                    <stop offset="100%" stopColor={groups[1].hex} stopOpacity={0.0} />
                  </linearGradient>
                  <linearGradient id="gradFirst" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={groups[0].hex} stopOpacity={0.2} />
                    <stop offset="100%" stopColor={groups[0].hex} stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="var(--rule)" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: "var(--ink-muted)", fontSize: 11.5 }} tickLine={false} axisLine={{ stroke: "var(--rule)" }} dy={4} />
                <YAxis tick={{ fill: "var(--ink-muted)", fontSize: 11.5 }} tickLine={false} axisLine={false} width={44} />
                <Tooltip {...tooltipStyle} />
                <Area isAnimationActive={false} type="monotone" dataKey="second" name={groups[1].label} stroke={groups[1].color} fill="url(#gradSecond)" strokeWidth={2} activeDot={{ r: 4, strokeWidth: 0 }} />
                <Area isAnimationActive={false} type="monotone" dataKey="first" name={groups[0].label} stroke={groups[0].color} fill="url(#gradFirst)" strokeWidth={2} activeDot={{ r: 4, strokeWidth: 0 }} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>月度 USDT 合约销毁金额（百万美元）</h2>
              <p>直接读取 DestroyedBlackFunds 合约事件；销毁不会自动解除黑名单状态</p>
            </div>
          </div>
          <div className="panel-body">
            <div className="chart-legend-bar">
              <span className="chart-legend-item">
                <i style={{ background: "var(--eth)" }} />
                Ethereum USDT
                <strong className="tabular">6.54 亿</strong>
              </span>
              <span className="chart-legend-item">
                <i style={{ background: "var(--tron)" }} />
                TRON USDT
                <strong className="tabular">5.63 亿</strong>
              </span>
            </div>
            <div style={{ width: "100%", height: 244 }}>
              <ResponsiveContainer>
                <BarChart data={burnRows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2}>
                  <CartesianGrid stroke="var(--rule)" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: "var(--ink-muted)", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "var(--rule)" }} dy={4} />
                  <YAxis tickFormatter={(v) => `${Math.round(v / 1_000_000)}M`} tick={{ fill: "var(--ink-muted)", fontSize: 11.5 }} tickLine={false} axisLine={false} width={44} />
                  <Tooltip
                    {...tooltipStyle}
                    cursor={{ fill: "var(--surface-hover)" }}
                    formatter={(val) => [amountFmt.format(Number(val ?? 0)) + " USDT", undefined]}
                  />
                  <Bar isAnimationActive={false} dataKey="ethereum" name="Ethereum USDT" fill="var(--eth)" radius={[3, 3, 0, 0]} maxBarSize={14} />
                  <Bar isAnimationActive={false} dataKey="tron" name="TRON USDT" fill="var(--tron)" radius={[3, 3, 0, 0]} maxBarSize={14} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>期末截止块状态与余额核验</h2>
              <p className="mono" style={{ fontSize: "0.75rem" }}>
                Eth #{formatNumber(study.cutoff_blocks.ethereum.number)} · TRON #{formatNumber(study.cutoff_blocks.tron.number)}
              </p>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th className="num">Ethereum</th>
                    <th className="num">TRON</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="nowrap">加黑 / 移除日志</td>
                    <td className="num nowrap">{formatNumber(eth.freezing_logs)} / {formatNumber(eth.unfreezing_logs)}</td>
                    <td className="num nowrap">{formatNumber(tron.freezing_logs)} / {formatNumber(tron.unfreezing_logs)}</td>
                  </tr>
                  <tr>
                    <td className="nowrap">销毁日志次数</td>
                    <td className="num nowrap">{formatNumber(eth.destruction_logs)}</td>
                    <td className="num nowrap">{formatNumber(tron.destruction_logs)}</td>
                  </tr>
                  <tr>
                    <td className="nowrap">合约销毁总额 (USDT)</td>
                    <td className="num nowrap"><strong>{displayAmt(eth.destroyed_raw)}</strong></td>
                    <td className="num nowrap"><strong>{displayAmt(tron.destroyed_raw)}</strong></td>
                  </tr>
                  <tr>
                    <td className="nowrap">期末仍被加黑地址</td>
                    <td className="num nowrap">{formatNumber(eth.cutoff_active_from_events)}</td>
                    <td className="num nowrap">{formatNumber(tron.cutoff_active_from_events)}</td>
                  </tr>
                  <tr>
                    <td className="nowrap">双归档核验余额 (USDT)</td>
                    <td className="num nowrap"><strong>{displayAmt(eth.cutoff_verified_balance_raw)}</strong></td>
                    <td className="num nowrap muted">公开节点无历史状态</td>
                  </tr>
                  <tr>
                    <td className="nowrap">截止区块时间 (UTC)</td>
                    <td className="num nowrap muted">{utc(study.cutoff_blocks.ethereum.timestamp_ms).slice(0, 19).replace("T", " ")}</td>
                    <td className="num nowrap muted">{utc(study.cutoff_blocks.tron.timestamp_ms).slice(0, 19).replace("T", " ")}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="footnote">
              TRON 外部索引在 6,555 条重叠中有 {formatNumber(tron.two_values_agree)} 条一致、{formatNumber(tron.two_values_differ)} 条存在差异，已分别保留在逐笔 CSV 中，不用于推算全链存量。
              Base/Arbitrum 的 2026-10-01 截止余额与第二来源复核见「数据与验证」页；TRON 历史余额不可得属结构性边界。
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}
