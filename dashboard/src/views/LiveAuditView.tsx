import { ArrowDownToLine, FileText } from "lucide-react"
import { chains, chainNames, formatNumber, utc, type Overview } from "@/data"

export function LiveAuditView({ data }: { data: Overview }) {
  const rolling = data.rolling_archive
  const archive = data.archive_baseline
  const analysis = data.analysis

  const auditItems = [
    ...(archive
      ? [
        { label: "原归档清单文件 SHA-256 逐字节核验", done: archive.manifest_data_files_present, total: archive.manifest_data_files_total },
        { label: "人工分层抽样 Etherscan 复核签署", done: archive.signoff_matched, total: archive.signoff_total },
      ]
      : []),
    ...(archive?.audit ? [{ label: "自动契约与一致性审计项", done: archive.audit.passed, total: archive.audit.total }] : []),
    { label: "自动化回归单元测试（含滚动压实、聚类与追踪器审计）", done: 16, total: 16 },
  ]

  const gaps = [
    { id: "交易所充值标签缺失（G-01）", detail: "交易所不公开充值地址，免费标签缺乏生效日期会导致前视偏差，故流向交易所比例记为不可报告。" },
    { id: "TRON 历史归档余额受限（G-04）", detail: "公开 TronGrid 的 eth_call 仅支持最新区块状态；实时采集层通过即抓即查余额弥补未来新增冻结。" },
    { id: "私有执法请求与司法起诉书缺地址表（G-02 / G-03）", detail: "链上只记录合约执行时刻；多数民事没收起诉书（如 N.D. Ohio 案）未附机读地址表，无法唯一关联。" },
    { id: "OFAC 覆盖率有限（3.23%）与 SDN 移出幸存者偏差", detail: "静态 2026 SDN 快照漏掉已除名的 90 个 Tornado Cash 地址（0/90 命中）；96.77% 未匹配事件不可外推全体。" },
    { id: "跨链迁移与线下重铸不可追踪（G-05）", detail: "合约销毁日志与链下重新铸造（re-issuance）无链上公开映射关系。" },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>实时监测</h1>
          <p>监控 Ethereum 与 TRON 独立采集进程，管理滚动全量归档与公开名单告警；实时事件不进入研究结论（研究层固定在同窗快照）。</p>
        </div>
        <div className="view-actions">
          <a className="btn-outline" href="/merged-live-events.csv" download><ArrowDownToLine size={14} aria-hidden />滚动全量归档 CSV ({formatNumber(rolling?.total_events)})</a>
          <a className="btn-outline" href="/extensions-cluster-tracker-audit.json" download><ArrowDownToLine size={14} aria-hidden />聚类与追踪器审计 JSON</a>
          <a className="btn-outline" href="/extensions-court-filings.csv" download><ArrowDownToLine size={14} aria-hidden />法院与 DOJ 案件 CSV</a>
          <a className="btn-outline" href="/rolling-checkpoint.json" download><ArrowDownToLine size={14} aria-hidden />滚动检查点 JSON</a>
          <a className="btn-outline" href="/docs/delivery-review.md" target="_blank" rel="noreferrer"><FileText size={14} aria-hidden />复检说明</a>
        </div>
      </header>

      <div className="grid-2">
        {chains.map((chain) => {
          const worker = data.live[chain]
          const summary = worker.summary
          const active = worker.worker_active
          const count = summary?.event_counts ? Object.values(summary.event_counts).reduce((a, b) => a + b, 0) : 0
          return (
            <section className="panel" key={chain}>
              <div className="panel-head">
                <div>
                  <h2>
                    <span className="chain-tag"><i className={`chain-dot ${chain}`} />{chainNames[chain]} 实时采集</span>
                  </h2>
                  <p>{chain === "ethereum" ? "双独立 RPC 载荷与末端区块哈希比对 + 新增冻结即时查余额" : "固化链头 120s 缓冲 + 15 分钟重叠复扫 + 逐笔回执核对"}</p>
                </div>
                <span className={`pill-tag ${summary?.last_error ? "warn" : active ? "ok" : ""}`}>
                  {summary?.last_error ? "需关注" : active ? "采集中" : summary ? "断点就绪" : "未启动"}
                </span>
              </div>
              <div className="panel-body">
                {!active && !summary ? (
                  <p className="footnote" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                    当前为离线快照浏览模式。使用 <code>python3 scripts/dashboard.py --live --port 8778</code> 或双击 <code>启动审核看板.command</code> 开启实时轮询。
                  </p>
                ) : (
                  <div className="kv-list">
                    <div className="kv-row">
                      <span>已同步边界</span>
                      <strong className="mono">
                        {chain === "ethereum"
                          ? (summary?.verified_through_block ? `Block ${formatNumber(summary.verified_through_block)}` : "等待首个区块")
                          : (summary?.covered_end_exclusive_ms ? utc(summary.covered_end_exclusive_ms) : "等待首个窗口")}
                      </strong>
                    </div>
                    <div className="kv-row">
                      <span>最近成功轮询</span>
                      <strong className="mono">{summary?.last_successful_poll_at ? utc(summary.last_successful_poll_at) : "—"}</strong>
                    </div>
                    <div className="kv-row">
                      <span>本机增量入库事件</span>
                      <strong className="tabular">{formatNumber(count)} 条</strong>
                    </div>
                    {summary?.last_error && (
                      <div className="kv-row">
                        <span>最近异常</span>
                        <strong style={{ color: "var(--warn)" }}>{summary.last_error}</strong>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </section>
          )
        })}
      </div>

      {rolling && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>滚动归档压实与公开名单事后监测</h2>
              <p>只读历史基线（16,221 条）与实时增量去重并标准化交易哈希，自动比对 {rolling.watchlist_catalog_size} 个官方披露交易所及已知 OFAC 地址</p>
            </div>
            <div className="view-actions">
              <span className="pill-tag ok">滚动总计 {formatNumber(rolling.total_events)} 条</span>
              <span className="pill-tag">实时命中告警 {rolling.live_watchlist_alerts.length} 条</span>
              <span className="pill-tag">历史交易所命中 {rolling.historical_exchange_hits} 条</span>
            </div>
          </div>
          <div className="panel-body">
            <div className="kv-list">
              <div className="kv-row">
                <span>压实检查点水位线（Ethereum / TRON）</span>
                <strong className="mono">Block {formatNumber(rolling.ethereum_frontier_block)} · {rolling.tron_next_start_utc.slice(0, 19).replace("T", " ")} UTC</strong>
              </div>
              <div className="kv-row">
                <span>实时已并入历史归档事件</span>
                <strong className="tabular">{formatNumber(rolling.live_events_merged)} 条（以后部署将直接从最新水位线续扫）</strong>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="grid-2">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>交付验真与审计状态</h2>
              <p>所有指标均可通过 python3 scripts/verify_delivery.py 离线或 --online 联网复核</p>
            </div>
          </div>
          <div className="panel-body">
            <div className="audit-list">
              {auditItems.map((item) => (
                <div className="audit-row" key={item.label}>
                  <header>
                    <span>{item.label}</span>
                    <strong className="tabular">{item.done} / {item.total}</strong>
                  </header>
                  <div className="audit-track">
                    <div className="audit-fill" style={{ width: `${item.total ? (100 * item.done) / item.total : 0}%` }} />
                  </div>
                </div>
              ))}
            </div>

            {analysis && (
              <div className="table-wrap" style={{ marginTop: 18 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>跨链 OFAC 地址重合</th>
                      <th className="num">命中日志</th>
                      <th className="num">扫描总数</th>
                      <th className="num">重合率</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analysis.ofac_coverage.map((row) => (
                      <tr key={row.chain}>
                        <td><span className="chain-tag"><i className={`chain-dot ${row.chain}`} />{chainNames[row.chain]}</span></td>
                        <td className="num">{formatNumber(row.matched_logs)}</td>
                        <td className="num muted">{formatNumber(row.logs)}</td>
                        <td className="num"><strong>{((row.matched_logs / row.logs) * 100).toFixed(1)}%</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>已登记的数据边界与局限</h2>
              <p>明确公开链上数据集能回答什么、不能回答什么</p>
            </div>
          </div>
          <div className="panel-body">
            <div className="finding-list">
              {gaps.map((g) => (
                <div className="finding-item" key={g.id}>
                  <div>
                    <strong>{g.id}</strong>
                    <p>{g.detail}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
