import { formatNumber, utc, type ExpansionChain } from "@/data"

export const amountFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 })
export const tokenFmt = (value?: string | null) => (value == null || value === "" ? "—" : amountFmt.format(Number(value)))
export const pctFmt = (value?: string | null) => {
  if (value == null || value === "") return "—"
  const pct = Number(value) * 100
  return `${pct.toFixed(pct !== 0 && Math.abs(pct) < 0.1 ? 3 : 2)}%`
}
export const shortAddr = (addr: string) => (addr.length > 12 ? `${addr.slice(0, 6)}…${addr.slice(-4)}` : addr)

export const provenanceLine = (block?: {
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

export const CHAIN_META: Record<"base" | "arbitrum", { label: string; color: string; hex: string }> = {
  base: { label: "Base", color: "var(--eth)", hex: "#2449c8" },
  arbitrum: { label: "Arbitrum", color: "var(--usdc)", hex: "#0a6782" },
}

export const tooltipStyle = {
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

export function IntegrityPill({ chain }: { chain: ExpansionChain }) {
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

export function ChainFacts({ chain }: { chain: ExpansionChain }) {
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
