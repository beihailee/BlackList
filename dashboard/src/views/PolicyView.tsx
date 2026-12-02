import { CircleAlert, FileText, Scale, ShieldCheck } from "lucide-react"
import { formatNumber, type Overview } from "@/data"

export function PolicyView({ data }: { data: Overview }) {
  const expansion = data.expansion
  const sanctions = expansion?.sanctions_multi_list?.chains.tron
  const courts = expansion?.court_dockets?.totals
  const tracker = expansion?.tracker_coverage?.coverage
  const entities = expansion?.exchange_entities?.cohorts.oct29_2026_cluster
  const vanLoon = expansion?.post_unfreeze?.cohorts.van_loon_2025
  const core = expansion?.core_relabeled
  const tornado = expansion?.dune_deep_dive?.tornado_usage.summary
  const d1Deposit = core?.d1.by_type.find((row) => row.type === "交易所充值地址")
  const d2Deposit = core?.d2.by_type.find((row) => row.type === "交易所充值地址")

  const boundaries: { title: string; detail: string }[] = [
    { title: "TRON 历史余额不可得", detail: "公开节点只执行最新合约状态；TRON 侧没有 D1/D2 余额，只有事件计数与推定状态。" },
    { title: "只统计直接转出", detail: "冻结前流出是 from=冻结地址 的直接转账；经合约/中间地址的间接路径不计入。" },
    { title: "热钱包语义未拆分", detail: "交易所热钱包转出可能包含内部归集；剔除 Binance 热钱包后份额从 47.03% 变为 15.62%。" },
    { title: "Base 第二来源为抽样", detail: "免费 RPC 的 eth_getLogs 区间限制；Base 66/66 抽样复核，Arbitrum 已 521/521 全量。" },
    { title: "链上无法识别身份", detail: "标签只说明“地址由交易所控制/托管”，不含 KYC、账户与冻结原因。" },
    { title: "法院文书只覆盖 RECAP", detail: "30 宗 docket 来自用户上传的 RECAP；不是全部法院文件，50 个地址命中是下限。" },
    { title: "混币器使用 ≠ 违法", detail: "Tornado 也有合法隐私用途；我们只报告“被冻结地址曾经使用过混币器”，不推断动机。" },
    { title: "研究窗口固定", detail: "结论锚定 2024-01 → 2026-10；实时事件只进监测层，不进入研究结论。" },
  ]

  const proposals: { audience: string; title: string; evidence: string }[] = [
    {
      audience: "监管 / 法院",
      title: "分 D1/D2 披露 + 批次聚合",
      evidence: `批量冻结覆盖 ${formatNumber((core?.batches.same_utc_day.multi_address_value_share ?? 0) * 100)}% 的 D1 金额；OFAC 匹配事件的冻结余额仅占 ${((core?.ofac.matched_value_share ?? 0) * 100).toFixed(3)}%，按事件数评估会误判执法强度。`,
    },
    {
      audience: "发行人（Tether / Circle）",
      title: "共享冻结状态登记表，且必须包含解冻",
      evidence: `TronScan 类追踪器只记录加黑、0 条解冻记录，2026 年覆盖降至 ${tracker?.by_year?.["2026"]?.coverage_pct ?? "—"}%；双冻地址的中位滞后 34.8 天（v2），需要跨发行人状态同步。`,
    },
    {
      audience: "发行人",
      title: "不要只依赖 OFAC 名单",
      evidence: `TRON 有 ${formatNumber(sanctions?.matched_any)} 个冻结地址命中任意名单，其中 ${formatNumber(sanctions?.matched_only_other_lists)} 个只出现在非 OFAC 名单（IL MOD 为主）。`,
    },
    {
      audience: "监管 / 交易所",
      title: "除名后监测（delisting ≠ 放行）",
      evidence: `Van Loon 批次 ${vanLoon?.events_with_activity ?? "—"} 个有记录地址全部转出，${((vanLoon?.labeled_share_after ?? 0) * 100).toFixed(1)}% 流向交易所、全部为热钱包，中位 ${vanLoon?.median_first_outflow_hours ?? "—"} 小时。`,
    },
    {
      audience: "法院 / 司法部",
      title: "法院文书提供机器可读地址清单",
      evidence: `${formatNumber(courts?.dockets)} 宗 docket 抽取 ${formatNumber(courts?.unique_addresses)} 个地址，${formatNumber(courts?.addresses_in_our_tables)} 个命中冻结表——PDF 抽取成本高、覆盖有限。`,
    },
    {
      audience: "审计 / DeFi",
      title: "冻结“基础设施地址”是象征性的",
      evidence: `交易所充值地址 D1 仅 ${formatNumber(Number(d1Deposit?.amount_token ?? 0) / 1e6)} 百万、D2 仅 ${formatNumber(Number(d2Deposit?.amount_token ?? 0) / 1e6)} 百万；Tornado 合约 D1 约 0.11 百万——要锁资金必须 targeting 用户钱包。`,
    },
    {
      audience: "审计 / 第三方",
      title: "不要依赖单一公开 tracker",
      evidence: `TronScan 覆盖 ${tracker?.freezing_coverage_pct ?? "—"}%、且没有任何反向行；BlockSec 每次只返回最近 100 条。用离线验证器（7/7、81 项测试）替代。`,
    },
    {
      audience: "监管",
      title: "混币器使用在制裁后仍在继续",
      evidence: `Tornado：${formatNumber(tornado?.with_activity_after_2022_sanction)} 个地址在 2022 制裁后仍有活动、${formatNumber(tornado?.with_activity_after_2025_delisting)} 个在 2025 除名后仍有活动；2026 年仍有 ${formatNumber(tornado?.eoa_events_by_year?.["2026"] ?? 0)} 次事件。`,
    },
  ]

  return (
    <div className="stack-lg">
      <header className="view-header">
        <div>
          <h1>边界与政策建议</h1>
          <p>公开链上数据能回答什么、不能回答什么；以及基于这些观察可以提出的技术与政策改进。</p>
        </div>
        <div className="view-actions">
          <span className="scope-tag">描述性结论 · 不推断因果</span>
        </div>
      </header>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>能力边界</h2>
            <p>把“能回答 / 不能回答”写在结论旁边，避免过度解读。</p>
          </div>
          <div className="view-actions">
            <ShieldCheck size={14} aria-hidden />
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            <div>
              <p className="boundary-title"><ShieldCheck size={14} aria-hidden /> 能回答</p>
              <ul className="plain-list">
                <li>冻结/解冻/销毁的时间、地址、金额（D1 冻结瞬间 / D2 期末）</li>
                <li>冻结前资金是否直接流向交易所、进入哪家（充值地址 vs 热钱包）</li>
                <li>地址是否本身是交易所托管地址、合约、混币器或法院文书中的地址</li>
                <li>与制裁多名单、法院文书、公开 tracker 的地址级匹配与差异</li>
              </ul>
            </div>
            <div>
              <p className="boundary-title"><CircleAlert size={14} aria-hidden /> 不能回答</p>
              <ul className="plain-list">
                <li>地址背后的用户身份、KYC、冻结原因（需执法或交易所数据）</li>
                <li>TRON 任意历史区块余额（公开节点只执行最新状态）</li>
                <li>经中间地址的间接资金路径（两跳金额不可用）</li>
                <li>“制裁是否有效”的因果结论（本报告只做描述统计）</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>结构性边界（不是待办）</h2>
            <p>以下 8 条是数据/方法的固有边界，报告与答辩应主动声明。</p>
          </div>
          <div className="view-actions">
            <span className="pill-tag warn">8 条</span>
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            {boundaries.map((row) => (
              <div key={row.title} className="kv-row">
                <strong>{row.title}</strong>
                <span className="muted small">{row.detail}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>政策-技术建议（每条挂数据）</h2>
            <p>v2 已给出三组建议；v3 用新数据强化，并新增除名后监测、法院文书机器可读、按金额评估三条。</p>
          </div>
          <div className="view-actions">
            <Scale size={14} aria-hidden />
          </div>
        </div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>对象</th>
                  <th>建议</th>
                  <th>数据依据</th>
                </tr>
              </thead>
              <tbody>
                {proposals.map((row) => (
                  <tr key={row.title}>
                    <td className="muted nowrap">{row.audience}</td>
                    <td><strong>{row.title}</strong></td>
                    <td className="muted">{row.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="footnote">
            以上为基于数据观察的技术/政策提案，不是法律意见；IL MOD 等政府限制名单不等同于 OFAC 制裁。
          </p>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>引用与可复现</h2>
            <p>报告引用数字时，请同时引用数据版本与验证状态。</p>
          </div>
          <div className="view-actions">
            <FileText size={14} aria-hidden />
          </div>
        </div>
        <div className="panel-body">
          <div className="grid-2">
            <div className="kv-list">
              <div className="kv-row"><span>数据窗口</span><strong>2024-01-01 → 2026-10-01（33 个月）</strong></div>
              <div className="kv-row"><span>核心地址</span><strong>{formatNumber(core?.addresses ?? 0)} 个（Ethereum）</strong></div>
              <div className="kv-row"><span>测试</span><strong>81 项离线测试 · verify_delivery 7/7</strong></div>
            </div>
            <div className="kv-list">
              <div className="kv-row"><span>制裁匹配</span><strong>{formatNumber(sanctions?.matched_any ?? 0)} 个 TRON 地址命中</strong></div>
              <div className="kv-row"><span>法院</span><strong>{formatNumber(courts?.dockets ?? 0)} 宗 docket</strong></div>
              <div className="kv-row"><span>交易所</span><strong>{formatNumber(expansion?.exchange_labels?.labels ?? 0)} 条标签</strong></div>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
