import { ArrowDownToLine, ExternalLink } from "lucide-react"
import { chains, chainNames, formatNumber, type Overview } from "@/data"
import { GlassStage, LiquidSegment } from "../components/LiquidControls"

export type DeepDiveTab = "issuers" | "clusters" | "court" | "trackers" | "outflows" | "contracts" | "binance"

const MATCH_TIER_LABEL: Record<string, string> = {
  exact_address_set: "精确地址集重合",
  amount_and_exact_date_lifecycle: "金额与精确日期生命周期",
  pre_existing_sdn_plus_cross_chain: "既有 SDN + 跨链线索",
  unlisted_address_ambiguous: "未列地址 · 多候选歧义",
  cross_chain_unverifiable: "跨链历史余额不可验",
}

const CLUSTER_ROWS: {
  key: keyof NonNullable<Overview["cluster_tracker_audit"]>["batch_clustering"]
  label: string
  scope: string
}[] = [
  { key: "eth_usdt_freeze_starts_6_4y", label: "Eth USDT 冻结起点", scope: "6.4 年全周期" },
  { key: "eth_usdc_freeze_starts_6_4y", label: "Eth USDC 冻结起点", scope: "6.4 年全周期" },
  { key: "tron_usdt_additions_33m_aligned", label: "TRON USDT 加黑日志", scope: "33 月同窗" },
  { key: "eth_usdt_unfreezes_6_4y", label: "Eth USDT 解冻事件", scope: "6.4 年全周期" },
  { key: "eth_usdc_unfreezes_6_4y", label: "Eth USDC 解冻事件", scope: "6.4 年全周期" },
]

function fmtNum(raw: string | number | undefined, decimals = 2) {
  if (raw === undefined || raw === "") return "—"
  const n = Number(raw)
  if (!Number.isFinite(n)) return String(raw)
  return new Intl.NumberFormat("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(n)
}

function fmtPct(v: string | number | undefined) {
  if (v === undefined || v === "") return "—"
  const n = Number(v)
  return Number.isFinite(n) ? (n * 100).toFixed(2) + "%" : String(v)
}

export function DeepDivesView({
  data,
  activeTab,
  onTabChange,
  onSearchAddress,
}: {
  data: Overview
  activeTab: DeepDiveTab
  onTabChange: (tab: DeepDiveTab) => void
  onSearchAddress: (addr: string) => void
}) {
  const archive = data.archive_baseline
  const outflows = data.ofac_outflows
  const highImpact = data.high_impact_outflows
  const contracts = data.contract_targets
  const clusterAudit = data.cluster_tracker_audit
  const courtFilings = data.court_filings ?? []
  const study = data.study

  const tabs: { id: DeepDiveTab; label: string }[] = [
    { id: "issuers", label: "发行人与OFAC" },
    { id: "clusters", label: "批量聚类" },
    { id: "court", label: "法院与DOJ" },
    { id: "trackers", label: "追踪器对照" },
    { id: "outflows", label: "前序流出" },
    { id: "contracts", label: "合约边界" },
    { id: "binance", label: "币安个案" },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>深度实证专题</h1>
          <p>
            基于 Ethereum 6 年全周期归档基线（2020-06 至 2026-11，区块 10,274,701–26,404,630），按专题独立检验发行人机制、制裁响应、前序流出与合约绕过边界。
          </p>
        </div>
        <LiquidSegment
          size="md"
          ariaLabel="实证专题切换"
          value={activeTab}
          onChange={onTabChange}
          options={tabs}
        />
      </header>

      <GlassStage viewKey={activeTab}>

      {activeTab === "issuers" && archive && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Ethereum USDT vs USDC 同口径发行人对比与 OFAC 受限子集</h2>
              <p>直接读取自 33 个 SHA-256 核验归档底表；与英文论文第 3.3–3.4 节逐项对应。</p>
            </div>
            <div className="view-actions">
              {archive.audit && <span className="pill-tag ok">契约审计 {archive.audit.passed}/{archive.audit.total} 通过</span>}
              <span className="pill-tag ok">人工抽样签署 {archive.signoff_matched}/{archive.signoff_total} 一致</span>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th className="num">Ethereum USDT</th>
                    <th className="num">Ethereum USDC</th>
                    <th>口径与研究含义</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><strong>核心事件总数 / 加黑事件</strong></td>
                    <td className="num">{formatNumber(Number(archive.metrics.events_total?.USDT?.value))} / {formatNumber(Number(archive.metrics.freezing_events?.USDT?.value))}</td>
                    <td className="num">{formatNumber(Number(archive.metrics.events_total?.USDC?.value))} / {formatNumber(Number(archive.metrics.freezing_events?.USDC?.value))}</td>
                    <td className="muted">同一起止区块与事件分类口径</td>
                  </tr>
                  <tr>
                    <td><strong>合约销毁日志</strong></td>
                    <td className="num">{formatNumber(Number(archive.metrics.destruction_events?.USDT?.value))}</td>
                    <td className="num">0（结构性零）</td>
                    <td className="muted">USDC 合约不存在发行人销毁入口，不可相减</td>
                  </tr>
                  <tr>
                    <td><strong>已闭合冻结时长中位数 / P90（天）</strong></td>
                    <td className="num">{fmtNum(archive.metrics.episode_duration_days_median?.USDT?.value)} / {fmtNum(archive.metrics.episode_duration_days_p90?.USDT?.value)}</td>
                    <td className="num">{fmtNum(archive.metrics.episode_duration_days_median?.USDC?.value)} / {fmtNum(archive.metrics.episode_duration_days_p90?.USDC?.value)}</td>
                    <td className="muted">右删失：89.3% USDT 与 78.2% USDC 至今未解冻</td>
                  </tr>
                  <tr>
                    <td><strong>D1 冻结瞬间余额合计（token）</strong></td>
                    <td className="num"><strong>{fmtNum(archive.metrics.frozen_balance_at_freeze_total?.USDT?.value)}</strong></td>
                    <td className="num"><strong>{fmtNum(archive.metrics.frozen_balance_at_freeze_total?.USDC?.value)}</strong></td>
                    <td className="muted">真实转入黑名单瞬间的归档余额（含同块前置转账）</td>
                  </tr>
                  <tr>
                    <td><strong>D1 冻结瞬间余额中位数（token）</strong></td>
                    <td className="num">{fmtNum(archive.metrics.frozen_balance_at_freeze_median?.USDT?.value)}</td>
                    <td className="num"><strong>{fmtNum(archive.metrics.frozen_balance_at_freeze_median?.USDC?.value)}</strong></td>
                    <td className="muted">超过半数 Circle 冻结针对余额为 0 的空钱包</td>
                  </tr>
                  <tr>
                    <td><strong>D2 截止日仍冻结余额合计（token）</strong></td>
                    <td className="num"><strong>{fmtNum(archive.metrics.frozen_balance_at_cutoff_total?.USDT?.value)}</strong></td>
                    <td className="num"><strong>{fmtNum(archive.metrics.frozen_balance_at_cutoff_total?.USDC?.value)}</strong></td>
                    <td className="muted">与 D1 总体与参考时点不同，不得相加</td>
                  </tr>
                  <tr>
                    <td><strong>OFAC 事件地址匹配率</strong></td>
                    <td className="num">{fmtPct(archive.metrics.ofac_match_rate_events?.USDT?.value)}</td>
                    <td className="num">{fmtPct(archive.metrics.ofac_match_rate_events?.USDC?.value)}</td>
                    <td className="muted">96.77% 未匹配不等于未受制裁，属非公开执法或应急</td>
                  </tr>
                  <tr>
                    <td><strong>OFAC 0–365 天同日冻结占比</strong></td>
                    <td className="num">{fmtPct(archive.timing.USDT?.timing_gap_same_day_share?.value)} ({archive.timing.USDT?.timing_gap_same_day_share?.numerator}/{archive.timing.USDT?.timing_gap_same_day_share?.denominator})</td>
                    <td className="num">{fmtPct(archive.timing.USDC?.timing_gap_same_day_share?.value)} ({archive.timing.USDC?.timing_gap_same_day_share?.numerator}/{archive.timing.USDC?.timing_gap_same_day_share?.denominator})</td>
                    <td className="muted">实体级指定日（天级精度），两家发行人中位数均为 0 天</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="view-actions" style={{ marginTop: 16 }}>
              <a className="btn-outline" href="/archive-comparison.csv" download><ArrowDownToLine size={14} aria-hidden />发行人对比 CSV</a>
              <a className="btn-outline" href="/archive-sensitivity.csv" download><ArrowDownToLine size={14} aria-hidden />敏感性分析 CSV</a>
              <a className="btn-outline" href="/archive-timing-gaps.csv" download><ArrowDownToLine size={14} aria-hidden />OFAC 时间差 CSV</a>
              <a className="btn-outline" href="/archive-manual-signoff.csv" download><ArrowDownToLine size={14} aria-hidden />26 行人工签字 CSV</a>
              <a className="btn-outline" href="/archive-dataset-audit.json" download><ArrowDownToLine size={14} aria-hidden />67 项审计 JSON</a>
            </div>
          </div>
        </section>
      )}

      {activeTab === "clusters" && clusterAudit && (
        <div className="stack-lg">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>时间聚类与批量冻结 / 解冻模式统计</h2>
                <p>离线读取自 wallet_cluster_and_tracker_audit.json；覆盖同 UTC 日、1 小时突发簇与同区块并发粒度。</p>
              </div>
              <div className="view-actions">
                <a className="btn-outline" href="/extensions-cluster-tracker-audit.json" download>
                  <ArrowDownToLine size={14} aria-hidden />聚类与追踪器审计 JSON
                </a>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>序列与口径</th>
                      <th className="num">事件数</th>
                      <th className="num">同日多址 (≥2)</th>
                      <th className="num">同日大批量 (≥10)</th>
                      <th className="num">1h 突发簇 (≥2)</th>
                      <th className="num">同区块多址</th>
                      <th className="num">峰值日 (笔数)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {CLUSTER_ROWS.map(({ key, label, scope }) => {
                      const b = clusterAudit.batch_clustering[key]
                      const peak = b.top_5_utc_days[0]
                      return (
                        <tr key={key}>
                          <td>
                            <strong>{label}</strong>
                            <div className="muted">{scope} · {formatNumber(b.unique_utc_days)} 个活跃 UTC 日</div>
                          </td>
                          <td className="num">{formatNumber(b.n_events)}</td>
                          <td className="num"><strong>{b.same_day.multi_addr_ge2_pct.toFixed(1)}%</strong></td>
                          <td className="num">{b.same_day.large_batch_ge10_pct.toFixed(1)}%</td>
                          <td className="num">{b.one_hour_burst.multi_addr_ge2_pct.toFixed(1)}%</td>
                          <td className="num">{b.same_block_multi_pct.toFixed(1)}%</td>
                          <td className="num mono">{peak ? `${peak.utc_date} (${peak.count})` : "—"}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <p className="footnote">
                资金维度同样高度集中于批量执行：Ethereum USDT 93.6% 的 D1 冻结资金（31.12 亿美元）与 USDC 95.8% 的 D1 冻结资金（9.47 亿美元）落在同日多址批次；解冻集中度极高，仅 2025-03-22（Circle 90 笔）与 2025-03-24（Tether 95 笔）即占各自全周期解冻的 45.7% 与 27.6%。
              </p>
            </div>
          </section>

          <div className="grid-2">
            <section className="panel">
              <div className="panel-head">
                <div>
                  <h2>跨发行人双冻地址协同分析（{formatNumber(clusterAudit.cross_issuer_dual_blacklist.dual_address_count)} 个地址）</h2>
                  <p>同时在 Ethereum 上被 Tether 与 Circle 拉黑的地址先后顺序与滞后分布</p>
                </div>
              </div>
              <div className="panel-body">
                <div className="kv-list">
                  <div className="kv-row">
                    <span>Circle 先行冻结</span>
                    <strong className="tabular">
                      {clusterAudit.cross_issuer_dual_blacklist.circle_first_count} / {clusterAudit.cross_issuer_dual_blacklist.dual_address_count}（{clusterAudit.cross_issuer_dual_blacklist.circle_first_pct.toFixed(1)}%）
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>Tether 先行冻结</span>
                    <strong className="tabular">
                      {clusterAudit.cross_issuer_dual_blacklist.tether_first_count} / {clusterAudit.cross_issuer_dual_blacklist.dual_address_count}（{clusterAudit.cross_issuer_dual_blacklist.tether_first_pct.toFixed(1)}%）
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>24 小时内双边同步 / 7 天内同步</span>
                    <strong className="tabular">
                      {clusterAudit.cross_issuer_dual_blacklist.within_24h_count}（{clusterAudit.cross_issuer_dual_blacklist.within_24h_pct.toFixed(1)}%） / {clusterAudit.cross_issuer_dual_blacklist.within_7d_count}（{clusterAudit.cross_issuer_dual_blacklist.within_7d_pct.toFixed(1)}%）
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>绝对时间差中位数</span>
                    <strong className="tabular">{clusterAudit.cross_issuer_dual_blacklist.median_abs_lag_days.toFixed(2)} 天</strong>
                  </div>
                  <div className="kv-row">
                    <span>双冻地址占各自 D1 总额比</span>
                    <strong className="tabular">
                      USDT {clusterAudit.cross_issuer_dual_blacklist.dual_d1_usdt_share_pct.toFixed(1)}%（${clusterAudit.cross_issuer_dual_blacklist.dual_d1_usdt_millions.toFixed(2)}M） · USDC {clusterAudit.cross_issuer_dual_blacklist.dual_d1_usdc_share_pct.toFixed(1)}%（${clusterAudit.cross_issuer_dual_blacklist.dual_d1_usdc_millions.toFixed(2)}M）
                    </strong>
                  </div>
                </div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-head">
                <div>
                  <h2>跨发行人解冻浪潮对照</h2>
                  <p>两大成批协同解冻事件的地址级精确重合</p>
                </div>
              </div>
              <div className="panel-body">
                <div className="kv-list">
                  <div className="kv-row">
                    <span>2025-03 Tornado Cash 除名解冻</span>
                    <strong className="tabular">
                      Circle 90 笔（03-22）∩ Tether 95 笔（03-24）= {clusterAudit.judicial_and_public_linkage.van_loon_tornado_cash_delisting.exact_dual_issuer_overlap}/90 精确重合
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>含 8/8 核心 Tornado 合约锚点</span>
                    <strong className="tabular">
                      {clusterAudit.judicial_and_public_linkage.van_loon_tornado_cash_delisting.known_tornado_anchors_in_overlap}/{clusterAudit.judicial_and_public_linkage.van_loon_tornado_cash_delisting.known_tornado_anchors_total}（Tether 曾滞后 Circle 约 13–16 个月才冻）
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>2026-05 协同解冻波次</span>
                    <strong className="tabular">
                      Circle {clusterAudit.judicial_and_public_linkage.may_2026_coordinated_unfreeze_wave.usdc_unfrozen_2026_05_12} 笔（05-12）∩ Tether {clusterAudit.judicial_and_public_linkage.may_2026_coordinated_unfreeze_wave.usdt_unfrozen_2026_05_14} 笔（05-14）= {clusterAudit.judicial_and_public_linkage.may_2026_coordinated_unfreeze_wave.exact_dual_issuer_overlap} 重合
                    </strong>
                  </div>
                  <div className="kv-row">
                    <span>跨发行人协同治理启示</span>
                    <strong>76% 双冻地址存在超 24h 异步窗口，缺乏标准化跨发行人公告机制</strong>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {activeTab === "court" && clusterAudit && (
        <div className="stack-lg">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>联邦法院文书、DOJ 没收诉状与发行人公告五级分层匹配（{courtFilings.length} 宗登记案例）</h2>
                <p>严格区分精确地址集、精确日期/金额生命周期与未列地址歧义案例，不臆测无地址表的司法文书归因。</p>
              </div>
              <div className="view-actions">
                <a className="btn-outline" href="/extensions-court-filings.csv" download>
                  <ArrowDownToLine size={14} aria-hidden />法院与 DOJ 案件 CSV
                </a>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>公开案例与来源</th>
                      <th>公开日期</th>
                      <th>匹配层级</th>
                      <th className="num">核验事件数</th>
                      <th>链上核验结论与审计边界</th>
                    </tr>
                  </thead>
                  <tbody>
                    {courtFilings.map((row) => (
                      <tr key={row.case_id}>
                        <td>
                          <strong>{row.case_title}</strong>
                          <div className="muted">{row.forum_or_source}</div>
                        </td>
                        <td className="mono">{row.public_date_utc}</td>
                        <td>
                          <span className={`pill-tag ${row.match_tier === "exact_address_set" || row.match_tier === "amount_and_exact_date_lifecycle" ? "ok" : ""}`}>
                            {MATCH_TIER_LABEL[row.match_tier] ?? row.match_tier}
                          </span>
                        </td>
                        <td className="num"><strong>{row.matched_onchain_events}</strong></td>
                        <td>
                          <div>{row.onchain_verified_summary}</div>
                          <div className="muted" style={{ marginTop: 4 }}>{row.audit_caveat}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <div className="grid-2">
            <section className="panel">
              <div className="panel-head">
                <div>
                  <h2>核心发现 A：SDN 移出幸存者偏差（Van Loon 90/90）</h2>
                  <p>静态制裁名单快照无法还原已被司法推翻的历史制裁事件</p>
                </div>
              </div>
              <div className="panel-body">
                <p className="footnote" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                  美国第五巡回上诉法院裁决后，OFAC 于 2025-03-21 将 Tornado Cash 移出 SDN 名单。Circle 次日（03-22）解冻 90 个地址，Tether 于 03-24 解冻 95 个地址，双方交集恰好为 <strong>90/90</strong>（含全部 8/8 核心 Tornado 合约）。但在 2026 年 SDN.CSV 静态快照中，这 90 个地址命中率为 <strong>0/90</strong>——揭示只比对当前静态 SDN 快照会系统性低估历史制裁冻结占比。
                </p>
              </div>
            </section>

            <section className="panel">
              <div className="panel-head">
                <div>
                  <h2>核心发现 B：DOJ 2.2536 亿美元案 576 天全生命周期</h2>
                  <p>首冻结 → 576 天静默冻结 → 起诉当日 7 笔销毁 + 30 笔解冻</p>
                </div>
              </div>
              <div className="panel-body">
                <p className="footnote" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                  2023-11-20（2 分钟内），Tether 集中冻结 <strong>{clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.frozen_address_count}</strong> 个 Ethereum 地址（D1 合计 <strong>${clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.frozen_d1_usd_millions.toFixed(2)}M</strong>）；满 <strong>{clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.days_between_freeze_and_disposition} 天</strong>后的 <strong>{clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.disposition_date_utc}</strong>（DOJ D.D.C. 提起 2.2536 亿美元民事没收起诉书当日），其中 <strong>{clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.burned_address_count}</strong> 个地址被精确销毁 <strong>$225,364,963.88</strong>，其余 <strong>{clusterAudit.judicial_and_public_linkage.doj_ddc_225m_civil_forfeiture.unfrozen_address_count}</strong> 个空钱包同日解冻。
                </p>
              </div>
            </section>
          </div>
        </div>
      )}

      {activeTab === "trackers" && clusterAudit && (
        <div className="stack-lg">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>主流公开追踪器与本审计基线差异对比（33 月同窗 & 6.4 年归档）</h2>
                <p>量化第三方追踪器（usdt.lawyer、TronScan）的覆盖缺口、余额分歧与朴素原始日志统计的四大结构性失真。</p>
              </div>
              <div className="view-actions">
                <a className="btn-outline" href="/extensions-cluster-tracker-audit.json" download>
                  <ArrowDownToLine size={14} aria-hidden />下载追踪器审计 JSON
                </a>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>对照维度</th>
                      <th className="num">本审计基线</th>
                      <th className="num">外部追踪器 / 朴素口径</th>
                      <th className="num">量化偏差</th>
                      <th>失真根因与治理含义</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td><strong>Eth USDT 覆盖度（33 月同窗）</strong></td>
                      <td className="num">{formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_primary_additions)}</td>
                      <td className="num">usdt.lawyer: {formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_usdt_lawyer_observations)}</td>
                      <td className="num"><strong>{clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_usdt_lawyer_shortfall_pct.toFixed(1)}%</strong></td>
                      <td className="muted">第三方追踪器漏录 189 笔同窗加黑事件</td>
                    </tr>
                    <tr>
                      <td><strong>Eth USDT 余额一致性（usdt.lawyer）</strong></td>
                      <td className="num">1,702 笔重叠</td>
                      <td className="num">一致 {formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_usdt_lawyer_balance_agree)} / 分歧 {formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_usdt_lawyer_balance_differ)}</td>
                      <td className="num"><strong>{clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.eth_usdt_lawyer_balance_differ_pct.toFixed(1)}% 分歧</strong></td>
                      <td className="muted">未锚定冻结区块高度的快照余额易与 D1 真实瞬间余额偏离</td>
                    </tr>
                    <tr>
                      <td><strong>TRON USDT 覆盖度（33 月同窗）</strong></td>
                      <td className="num">{formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_primary_additions)}</td>
                      <td className="num">TronScan: {formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_tronscan_observations)} · usdt.lawyer: {formatNumber(clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_usdt_lawyer_observations)}</td>
                      <td className="num"><strong>{clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_tronscan_shortfall_pct.toFixed(1)}% / {clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_usdt_lawyer_shortfall_pct.toFixed(1)}%</strong></td>
                      <td className="muted">两大主流公开追踪器均漏计 7%–12% TRON 冻结，且 6,555 笔重叠中 {clusterAudit.tracker_discrepancies.aligned_33m_external_trackers.tron_overlap_differ_pct.toFixed(1)}% 余额互不一致</td>
                    </tr>
                    <tr>
                      <td><strong>R9 重复非状态转移（6.4 年 Eth）</strong></td>
                      <td className="num">{formatNumber(clusterAudit.tracker_discrepancies.audit_verified_baseline_eth_6_4y.genuine_starts_total)} 真起点</td>
                      <td className="num">原始日志多计 +{clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.r9_duplicate_non_transitions_total} 笔</td>
                      <td className="num"><strong>+{clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.r9_duplicate_non_transitions_total} 虚增</strong></td>
                      <td className="muted">USDT +{clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.r9_usdt}、USDC +{clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.r9_usdc} 笔对已黑名单地址重复 emit 日志</td>
                    </tr>
                    <tr>
                      <td><strong>销毁后仍冻结 USDT 地址漏计</strong></td>
                      <td className="num">{formatNumber(clusterAudit.tracker_discrepancies.audit_verified_baseline_eth_6_4y.active_d2_usdt_count)} 活跃地址</td>
                      <td className="num">误把 DestroyedBlackFunds 当解冻</td>
                      <td className="num"><strong>-{formatNumber(clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.burned_still_frozen_usdt_omitted_count)} 地址（$2.80M）</strong></td>
                      <td className="muted">Tether 销毁余额并不移出黑名单，后续转入仍永久锁定</td>
                    </tr>
                    <tr>
                      <td><strong>D1 + D2 跨口径误加</strong></td>
                      <td className="num">D1 $4,314.58M · D2 $3,314.24M</td>
                      <td className="num">朴素相加 ${clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.naive_d1_plus_d2_double_count_millions.toFixed(2)}M</td>
                      <td className="num"><strong>{clusterAudit.tracker_discrepancies.naive_raw_log_tracker_errors.naive_d1_plus_d2_ratio_vs_d2.toFixed(2)}× 虚增</strong></td>
                      <td className="muted">D1（冻结瞬间流量）与 D2（截止日存量）绝对不可相加</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p className="footnote">
                基于上述实证偏差，论文第 7 节提出四项低成本政策—技术改革方案：① 链上最小化元数据提交（reason_code、jurisdiction、filing_hash）；② 跨发行人冻结状态共享注册表（收窄 34.8 天中位异步窗口）；③ 强制区分 D1/D2 与销毁后仍冻结状态的标准化披露；④ 面向无辜波及方的时限申诉与链上可验证解冻通道。
              </p>
            </div>
          </section>
        </div>
      )}

      {activeTab === "outflows" && outflows && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>冻结前资金流出对照：OFAC 制裁 vs 2026-10-29 多地址集群及大额冻结</h2>
              <p>直接查询以太坊主网原生 Transfer(from=target) 日志；2026-10-29 多地址集群为事后识别（公开诱因未知），仅 0x28c6…1d60 经官方证明归属 Binance。</p>
            </div>
            <div className="view-actions">
              {highImpact && <a className="btn-outline" href="/extensions-high-impact-outflows.csv" download><ArrowDownToLine size={14} aria-hidden />10-29 多地址集群 & 大额 CSV</a>}
              <a className="btn-outline" href="/extensions-ofac-outflows.csv" download><ArrowDownToLine size={14} aria-hidden />OFAC 189 笔明细 CSV</a>
            </div>
          </div>
          <div className="panel-body">
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>对照组</th>
                    <th className="num">样本冻结事件数</th>
                    <th className="num">冻结前 1 天 (24h) 转出</th>
                    <th className="num">冻结前 7 天转出</th>
                    <th className="num">冻结瞬间余额 (D1)</th>
                  </tr>
                </thead>
                <tbody>
                  {highImpact && (
                    <tr>
                      <td><strong>2026-10-29 多地址集群（公开诱因未知）</strong></td>
                      <td className="num">{highImpact.cohorts.oct29_2026_cluster.events}</td>
                      <td className="num">
                        <strong>{fmtNum(highImpact.cohorts.oct29_2026_cluster.outflow_1d_total_token)}</strong>
                        <div className="muted">{highImpact.cohorts.oct29_2026_cluster.events_with_1d_outflow} 笔 ({fmtPct(highImpact.cohorts.oct29_2026_cluster.outflow_1d_share)})</div>
                      </td>
                      <td className="num">
                        <strong>{fmtNum(highImpact.cohorts.oct29_2026_cluster.outflow_7d_total_token)}</strong>
                        <div className="muted">{highImpact.cohorts.oct29_2026_cluster.events_with_7d_outflow} 笔 ({fmtPct(highImpact.cohorts.oct29_2026_cluster.outflow_7d_share)})</div>
                      </td>
                      <td className="num"><strong>{fmtNum(highImpact.cohorts.oct29_2026_cluster.balance_at_freeze_total_token)}</strong></td>
                    </tr>
                  )}
                  {highImpact && (
                    <tr>
                      <td><strong>其余 Top 12 非 OFAC 大额冻结</strong></td>
                      <td className="num">{highImpact.cohorts.top_non_ofac_high_value.events}</td>
                      <td className="num">
                        {fmtNum(highImpact.cohorts.top_non_ofac_high_value.outflow_1d_total_token)}
                        <div className="muted">{highImpact.cohorts.top_non_ofac_high_value.events_with_1d_outflow} 笔 ({fmtPct(highImpact.cohorts.top_non_ofac_high_value.outflow_1d_share)})</div>
                      </td>
                      <td className="num">
                        {fmtNum(highImpact.cohorts.top_non_ofac_high_value.outflow_7d_total_token)}
                        <div className="muted">{highImpact.cohorts.top_non_ofac_high_value.events_with_7d_outflow} 笔 ({fmtPct(highImpact.cohorts.top_non_ofac_high_value.outflow_7d_share)})</div>
                      </td>
                      <td className="num">{fmtNum(highImpact.cohorts.top_non_ofac_high_value.balance_at_freeze_total_token)}</td>
                    </tr>
                  )}
                  {(["USDT", "USDC"] as const).map((tok) => {
                    const d = outflows.by_token[tok]
                    return (
                      <tr key={tok}>
                        <td>
                          <strong>OFAC 制裁子集 · {tok}</strong>
                          <div className="muted">30 天累计转出 {fmtNum(d.windows["30d"].gross_outflow_total_token)}</div>
                        </td>
                        <td className="num">{d.ofac_episode_starts}</td>
                        <td className="num">
                          {fmtNum(d.windows["1d"].gross_outflow_total_token)}
                          <div className="muted">{d.windows["1d"].events_with_outflow} 笔 ({fmtPct(d.windows["1d"].outflow_event_share)})</div>
                        </td>
                        <td className="num">
                          {fmtNum(d.windows["7d"].gross_outflow_total_token)}
                          <div className="muted">{d.windows["7d"].events_with_outflow} 笔 ({fmtPct(d.windows["7d"].outflow_event_share)})</div>
                        </td>
                        <td className="num">{fmtNum(d.balance_at_freeze_total_token)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <p className="footnote">
              核心机制对比：在排除 161 个零余额样本后，有余额（D1 &gt; 0）OFAC 地址冻结前 24h 转出仍为 0/28（95% CI 0.0%–12.1%，仅 Lazarus Group 提前 8–30 天转出 2,550 万 USDC）；反观事后识别的 2026-10-29 多地址集群（公开诱因未知），13 笔冻结中有 9 笔（69.2%）在前 24h 合计流转 59.02 亿美元，其中 5 个冻结时余额为零的地址在前 24h 均有转出（合计 10.00 亿美元）且冻结时余额为零。注：交易所运营热钱包的转出包含日常提现与归集，不能自动等同于规避行为。
            </p>
          </div>
        </section>
      )}

      {activeTab === "contracts" && contracts && (
        <div className="grid-asymmetric">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>全量 {formatNumber(contracts.unique_addresses_scanned)} 个被冻 Ethereum 地址：EOA vs 智能合约</h2>
                <p>在截止块 {formatNumber(contracts.cutoff_block)} 批量查询 eth_getCode 字节码长度</p>
              </div>
              <a className="btn-outline" href="/extensions-contract-targets.csv" download><ArrowDownToLine size={14} aria-hidden />下载分类 CSV</a>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>币种</th>
                      <th className="num">个人钱包 (EOA)</th>
                      <th className="num">智能合约 (占比)</th>
                      <th className="num">合约占 D1 资金比</th>
                      <th className="num">合约占 D2 资金比</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(["USDT", "USDC"] as const).map((tok) => {
                      const d = contracts.by_token[tok]
                      return (
                        <tr key={tok}>
                          <td><strong>{tok}</strong></td>
                          <td className="num">{formatNumber(d.eoa_count)}</td>
                          <td className="num"><strong>{formatNumber(d.smart_contract_count)}</strong> ({fmtPct(d.smart_contract_share)})</td>
                          <td className="num">{fmtPct(d.contract_d1_share)}</td>
                          <td className="num">{fmtPct(d.contract_d2_share)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>

              <div className="bar-group" aria-label="合约数量占比与期末资金占比反差">
                {(["USDT", "USDC"] as const).map((tok) => {
                  const d = contracts.by_token[tok]
                  return (
                    <div key={tok}>
                      <div className="bar-row-head">
                        <span><strong>{tok}</strong> 智能合约地址占比 vs 占 D2 余额比</span>
                        <span className="tabular"><strong>{fmtPct(d.smart_contract_share)}</strong> 对比 <strong>{fmtPct(d.contract_d2_share)}</strong></span>
                      </div>
                      <div className="bar-rails">
                        <div className="bar-rail"><div className="bar-fill-a" style={{ width: `${Math.min(100, d.smart_contract_share * 100 * 3.5)}%` }} /></div>
                        <div className="bar-rail"><div className="bar-fill-b" style={{ width: `${Math.max(1.8, d.contract_d2_share * 100 * 3.5)}%` }} /></div>
                      </div>
                    </div>
                  )
                })}
                <div className="bar-legend">
                  <span><i style={{ background: "var(--eth)" }} />智能合约地址数量占比</span>
                  <span><i style={{ background: "var(--ok)" }} />智能合约占 D2 期末余额比</span>
                </div>
              </div>
              <p className="footnote">
                虽然 {fmtPct(contracts.unique_smart_contract_share)}（{formatNumber(contracts.unique_smart_contracts)} 个）的被冻地址是智能合约，但它们仅占 D1 冻结资金约 2%、D2 期末余额约 0.6%——印证发行人忌惮连坐池中无辜持币人，极少直接冻结大型 DeFi 池或跨链桥合约。
              </p>
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>合约级黑名单 vs 链级门禁绕过结构</h2>
                <p>回答 Topic 8 问题 3：Wrapped Token、跨链桥与流动性池对比</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="kv-list">
                <div className="kv-row">
                  <span>跨链桥与封装代币</span>
                  <strong>合约级高绕过风险：资金进桥托管后拉黑用户 EOA 无效</strong>
                </div>
                <div className="kv-row">
                  <span>DeFi 流动性池 (LP)</span>
                  <strong>拉黑共享池会误伤全部诚实 LP，导致仅 0.6% 资金在合约内被冻</strong>
                </div>
                <div className="kv-row">
                  <span>托管热钱包溢出</span>
                  <strong>拉黑交易所归集热钱包波及全池，区别于交易所账户级冻结</strong>
                </div>
                <div className="kv-row">
                  <span>实名链级门禁变化</span>
                  <strong>按 KYC/DID 身份在共识层拦截，链内绕过难度大增，边界仅剩外部非实名桥</strong>
                </div>
              </div>
            </div>
          </section>
        </div>
      )}

      {activeTab === "binance" && (
        <div className="grid-asymmetric">
          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>Binance 官方披露热钱包双重冻结时间轴</h2>
                <p>地址 <code className="mono">0x28c6c06298d514db089934071355e5743bf21d60</code> · 披露日严格早于冻结日近 4 年，排除前视偏差</p>
              </div>
              <button
                type="button"
                className="finding-jump"
                onClick={() => onSearchAddress("0x28c6c06298d514db089934071355e5743bf21d60")}
              >
                在地址检索中查看
              </button>
            </div>
            <div className="panel-body">
              <div className="timeline">
                <div className="timeline-step">
                  <div className="timeline-time">2022-11-10 UTC</div>
                  <div>
                    <strong>Binance 官方储备证明博客公开钱包清单</strong>
                    <p className="muted" style={{ margin: "4px 0 0" }}>
                      去重后包含 11 个 Ethereum 地址与 8 个 TRON 地址，<code className="mono">0x28c6…1d60</code> 位列官方披露热钱包之中。
                    </p>
                  </div>
                </div>
                <div className="timeline-step">
                  <div className="timeline-time">2026-10-29 22:06:23</div>
                  <div>
                    <strong>Tether 在 Ethereum 区块 26,301,278 将该地址加入 USDT 黑名单</strong>
                    <p className="muted" style={{ margin: "4px 0 0" }}>
                      日志位置 44，冻结瞬间余额 1,351,530.01 USDT；双独立 RPC（Tenderly & MEV Blocker）核验回执、区块哈希与时间戳一致。
                    </p>
                  </div>
                </div>
                <div className="timeline-step">
                  <div className="timeline-time">2026-10-29 23:53:35</div>
                  <div>
                    <strong>Circle 在 107 分钟后于区块 26,301,812 将同一地址加入 USDC 黑名单</strong>
                    <p className="muted" style={{ margin: "4px 0 0" }}>
                      日志位置 119，冻结瞬间余额 52,363.12 USDC；两笔交易合计 4/4 双源核验通过。
                    </p>
                  </div>
                </div>
              </div>
              <p className="footnote">
                该事件发生在 2026-10-29，属于截至 2026-11-13 的扩展历史快照个案，不计入 2024-01 至 2026-09 的同窗统计表。合约日志无法识别具体触发子账户或私有请求时间。
              </p>
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <h2>披露样本跨链扫描覆盖</h2>
                <p>同一官方名单分别扫描两条链的固定历史日志</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>链</th>
                      <th className="num">披露钱包</th>
                      <th className="num">扫描日志</th>
                      <th className="num">命中日志</th>
                    </tr>
                  </thead>
                  <tbody>
                    {chains.map((ch) => {
                      const row = study.binance_coverage[ch]
                      return (
                        <tr key={ch}>
                          <td><span className="chain-tag"><i className={`chain-dot ${ch}`} />{chainNames[ch]}</span></td>
                          <td className="num">{row.wallets}</td>
                          <td className="num muted">{formatNumber(row.logs_scanned)}</td>
                          <td className="num"><strong>{row.matched_logs}</strong></td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <div className="view-actions" style={{ marginTop: 16 }}>
                <a className="btn-outline" href="/binance_matches.csv" download><ArrowDownToLine size={14} aria-hidden />匹配记录 CSV</a>
                <a className="btn-outline" href="/data/observations/comparison/binance_verification.json" target="_blank" rel="noreferrer"><ExternalLink size={14} aria-hidden />双 RPC 验真 JSON</a>
              </div>
            </div>
          </section>
        </div>
      )}
      </GlassStage>
    </div>
  )
}
