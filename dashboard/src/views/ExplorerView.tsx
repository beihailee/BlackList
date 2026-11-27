import { useEffect, useState, type FormEvent } from "react"
import { ExternalLink, Search } from "lucide-react"
import { chainNames, eventNames, formatNumber, type FeaturedAddress } from "@/data"

type LookupResult = {
  query: string
  matched: boolean
  error?: string
  chain?: "ethereum" | "tron"
  address?: string
  address_url?: string
  account_type?: string
  bytecode_bytes?: number | null
  watchlist?: { category: string; label: string } | null
  states?: Record<string, string>
  d2_cutoff_balance_token?: string
  event_count?: number
  events: {
    token: string
    event_type: "freezing" | "unfreezing" | "destruction"
    block_number: number
    block_time_utc: string
    transaction_hash: string
    log_index: number
    source_layer: string
    amount_token: string
    tx_url: string
  }[]
  ofac_outflows?: {
    token: string
    block_time_utc: string
    balance_at_freeze_token: string
    outflow_1d_token: string
    outflow_7d_token: string
    outflow_30d_token: string
  }[]
}

export function ExplorerView({
  featured,
  initialQuery,
}: {
  featured: FeaturedAddress[]
  initialQuery: string
}) {
  const defaultAddr = initialQuery || featured[0]?.address || "0x28c6c06298d514db089934071355e5743bf21d60"
  const [input, setInput] = useState(defaultAddr)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<LookupResult | null>(null)

  async function runLookup(target: string) {
    const q = target.trim()
    if (!q) return
    setInput(q)
    setLoading(true)
    try {
      const resp = await fetch("/api/lookup?q=" + encodeURIComponent(q), { cache: "no-store" })
      setResult((await resp.json()) as LookupResult)
    } catch {
      setResult({ query: q, matched: false, error: "无法连接本地检索服务，请检查看板进程状态。", events: [] })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void runLookup(defaultAddr)
  }, [defaultAddr])

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void runLookup(input)
  }

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>地址全生命周期检索</h1>
          <p>跨只读历史基线、33 个归档底表与实时增量 SQLite，查询任意 Ethereum 或 TRON 地址的完整冻结、销毁与解冻轨迹。</p>
        </div>
      </header>

      <section className="panel">
        <div className="panel-body">
          <form className="view-actions" onSubmit={onSubmit} style={{ width: "100%" }}>
            <input
              type="text"
              className="obs-search-input"
              style={{ flex: 1, height: 36, paddingLeft: 12 }}
              placeholder="输入 Ethereum (0x…) / TRON (T…) 地址或交易哈希前缀"
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" className="btn-primary" disabled={loading}>
              <Search size={14} aria-hidden />
              {loading ? "检索中…" : "查询地址"}
            </button>
          </form>

          {featured.length > 0 && (
            <div className="preset-row" role="group" aria-label="典型案例快速检索">
              <span className="metric-label">精选真实案例：</span>
              {featured.map((item) => (
                <button
                  key={item.address}
                  type="button"
                  className="preset-btn"
                  aria-pressed={result?.address?.toLowerCase() === item.address.toLowerCase()}
                  onClick={() => void runLookup(item.address)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </section>

      {loading && !result && <div className="skeleton" aria-label="正在加载检索结果" />}

      {result && !result.matched && (
        <section className="panel">
          <div className="panel-body">
            <strong>未找到与 <code className="mono">{result.query}</code> 匹配的记录</strong>
            <p className="footnote" style={{ borderTop: "none", paddingTop: 4, marginTop: 4 }}>
              {result.error || "请确认地址格式正确（Ethereum 以 0x 开头，TRON 以 T 开头），或点击上方精选案例查看完整生命周期。"}
            </p>
          </div>
        </section>
      )}

      {result && result.matched && result.chain && result.address && (
        <div className="grid-explorer">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>地址档案</h2>
                <p>
                  <a href={result.address_url} target="_blank" rel="noreferrer">
                    在区块浏览器中查验 <ExternalLink size={12} aria-hidden style={{ display: "inline", verticalAlign: "-1px" }} />
                  </a>
                </p>
              </div>
              <span className={`pill-tag ${result.chain === "ethereum" ? "eth" : "tron"}`}>
                {chainNames[result.chain]}
              </span>
            </div>
            <div className="panel-body">
              <div className="kv-list">
                <div className="kv-row">
                  <span>规范化地址</span>
                  <strong className="mono">{result.address}</strong>
                </div>
                <div className="kv-row">
                  <span>账户类型</span>
                  <strong>
                    {result.account_type === "smart_contract"
                      ? `智能合约 (${formatNumber(result.bytecode_bytes)} bytes)`
                      : result.account_type === "eoa"
                        ? "外部账户 (EOA)"
                        : "未分类"}
                  </strong>
                </div>
                <div className="kv-row">
                  <span>公开名单归属</span>
                  <strong>{result.watchlist ? result.watchlist.label : "无公开披露 / 未命中 OFAC"}</strong>
                </div>
                <div className="kv-row">
                  <span>截止日仍冻结余额 (D2)</span>
                  <strong className="tabular">{result.d2_cutoff_balance_token || "—"}</strong>
                </div>
                <div className="kv-row">
                  <span>累计链上事件</span>
                  <strong className="tabular">{result.event_count} 条</strong>
                </div>
              </div>

              {result.ofac_outflows && result.ofac_outflows.length > 0 && (
                <div className="footnote">
                  {result.ofac_outflows.map((o, idx) => (
                    <div key={idx}>
                      <strong>OFAC 冻结前资金转出（{o.token}）</strong>
                      <div>1 天：{o.outflow_1d_token} · 7 天：{o.outflow_7d_token} · 30 天：{o.outflow_30d_token}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>链上事件生命周期时间线</h2>
                <p>按区块高度与日志序号升序排列，含对应区块浏览器交易回执链接</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>时间 (UTC)</th>
                      <th>币种</th>
                      <th>动作</th>
                      <th className="num">区块</th>
                      <th className="num">关联余额 / 金额</th>
                      <th>数据来源</th>
                      <th>交易哈希</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.events.map((ev) => (
                      <tr key={`${ev.transaction_hash}:${ev.log_index}`}>
                        <td className="mono">{ev.block_time_utc ? ev.block_time_utc.replace("T", " ").slice(0, 19) : "—"}</td>
                        <td><strong>{ev.token}</strong></td>
                        <td><span className="pill-tag">{eventNames[ev.event_type] ?? ev.event_type}</span></td>
                        <td className="num">{formatNumber(ev.block_number)}</td>
                        <td className="num">{ev.amount_token || "—"}</td>
                        <td className="muted">{ev.source_layer === "live_incremental" ? "实时增量" : "固定基线"}</td>
                        <td>
                          <a href={ev.tx_url} target="_blank" rel="noreferrer" className="mono">
                            {ev.transaction_hash.slice(0, 14)}… <ExternalLink size={11} aria-hidden style={{ display: "inline" }} />
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
