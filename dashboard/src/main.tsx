import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import {
  Activity, ArrowDownToLine, BarChart3, CircleAlert, Database, FileText, GitCompareArrows, Layers3, Menu, Moon, Network,
  RefreshCw, Scale, Search, Sun, X,
} from "lucide-react"
import { chains, type Overview } from "@/data"
import { GlassStage } from "./components/LiquidControls"
import { OverviewView, type ViewId } from "./views/OverviewView"
import { CrossChainView } from "./views/CrossChainView"
import { ExpansionView } from "./views/ExpansionView"
import { DeepDivesView, type DeepDiveTab } from "./views/DeepDivesView"
import { ExplorerView } from "./views/ExplorerView"
import { LiveAuditView } from "./views/LiveAuditView"
import { DataView } from "./views/DataView"
import { PolicyView } from "./views/PolicyView"
import "./observatory.css"

const NAV_ITEMS: { id: ViewId; label: string; icon: typeof BarChart3 }[] = [
  { id: "overview", label: "项目总貌", icon: BarChart3 },
  { id: "data", label: "数据与验证", icon: Database },
  { id: "cross-chain", label: "冻结规模与分布", icon: GitCompareArrows },
  { id: "deep-dives", label: "冻结-解冻模式", icon: Layers3 },
  { id: "expansion", label: "资金流向与外部对照", icon: Network },
  { id: "live-audit", label: "实时监测", icon: Activity },
  { id: "policy", label: "边界与政策", icon: Scale },
  { id: "explorer", label: "地址检索", icon: Search },
]

function parseHash(): ViewId {
  const raw = location.hash.replace(/^#/, "") as ViewId
  return NAV_ITEMS.some((n) => n.id === raw) ? raw : "overview"
}

function useOverview() {
  const [data, setData] = useState<Overview>()
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)
  const pending = useRef<AbortController | null>(null)

  const refresh = useCallback(async () => {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setLoading(true)
    try {
      const resp = await fetch("/api/overview", { cache: "no-store", signal: controller.signal })
      if (!resp.ok) throw new Error(String(resp.status))
      setData((await resp.json()) as Overview)
      setError(false)
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) setError(true)
    } finally {
      pending.current = null
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const timer = setInterval(() => void refresh(), 10_000)
    return () => {
      clearInterval(timer)
      pending.current?.abort()
    }
  }, [refresh])

  return { data, error, loading, refresh }
}

function App() {
  const { data, error, loading, refresh } = useOverview()
  const [view, setView] = useState<ViewId>(parseHash)
  const [deepTab, setDeepTab] = useState<DeepDiveTab>("issuers")
  const [explorerQuery, setExplorerQuery] = useState("")
  const [globalSearch, setGlobalSearch] = useState("")
  const [dark, setDark] = useState(() => localStorage.getItem("blacklist-theme") === "dark")
  const [menuOpen, setMenuOpen] = useState(false)
  const searchInputRef = useRef<HTMLInputElement | null>(null)

  // Sliding Liquid Glass capsule measurement for sidebar navigation
  const navBtnRefs = useRef<Map<ViewId, HTMLButtonElement>>(new Map())
  const hasNavMeasured = useRef(false)
  const [navLens, setNavLens] = useState<{ y: number; h: number; animate: boolean }>({ y: 0, h: 0, animate: false })

  const measureNav = useCallback(() => {
    const el = navBtnRefs.current.get(view)
    if (!el) return
    setNavLens({ y: el.offsetTop, h: el.offsetHeight, animate: hasNavMeasured.current })
    hasNavMeasured.current = true
  }, [view])

  useLayoutEffect(() => {
    measureNav()
  }, [measureNav])

  useEffect(() => {
    const onResize = () => measureNav()
    window.addEventListener("resize", onResize)
    return () => window.removeEventListener("resize", onResize)
  }, [measureNav])

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
    localStorage.setItem("blacklist-theme", dark ? "dark" : "light")
  }, [dark])

  useEffect(() => {
    const onHash = () => setView(parseHash())
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        searchInputRef.current?.focus()
      } else if (
        e.key === "/" &&
        document.activeElement?.tagName !== "INPUT" &&
        document.activeElement?.tagName !== "TEXTAREA"
      ) {
        e.preventDefault()
        searchInputRef.current?.focus()
      }
    }
    window.addEventListener("hashchange", onHash)
    window.addEventListener("keydown", onKeyDown)
    return () => {
      window.removeEventListener("hashchange", onHash)
      window.removeEventListener("keydown", onKeyDown)
    }
  }, [])

  const navigate = useCallback((nextView: ViewId, subTab?: string) => {
    setView(nextView)
    if (nextView === "deep-dives" && subTab) {
      setDeepTab(subTab as DeepDiveTab)
    }
    if (location.hash !== `#${nextView}`) {
      history.pushState(null, "", `#${nextView}`)
    }
    setMenuOpen(false)
    window.scrollTo({ top: 0, behavior: "smooth" })
  }, [])

  const openExplorerWith = useCallback((addr: string) => {
    setExplorerQuery(addr)
    navigate("explorer")
  }, [navigate])

  function onGlobalSearchSubmit(e: FormEvent) {
    e.preventDefault()
    const q = globalSearch.trim()
    if (!q) return
    openExplorerWith(q)
  }

  const liveActive = data ? chains.some((c) => data.live[c].worker_active) : false
  const anyError = data ? chains.some((c) => Boolean(data.live[c].summary?.last_error)) : false
  const statusClass = anyError ? "warn" : liveActive ? "live" : ""
  const statusLabel = anyError ? "同步需关注" : liveActive ? "实时采集中" : "快照模式"

  return (
    <div className="obs-shell">
      <div className="liquid-atmosphere" aria-hidden="true" />
      {menuOpen && <button type="button" className="obs-scrim" aria-label="关闭侧栏" onClick={() => setMenuOpen(false)} />}

      <aside className={`obs-sidebar ${menuOpen ? "open" : ""}`} aria-label="主导航">
        <div className="obs-sidebar-top">
          <a
            href="#overview"
            className="obs-brand"
            onClick={(e) => {
              e.preventDefault()
              navigate("overview")
            }}
          >
            <div className="obs-brand-mark" aria-hidden="true">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <path
                  d="M12 2.75L19.75 7.25v9.5L12 21.25L4.25 16.75v-9.5L12 2.75Z"
                  stroke="currentColor"
                  strokeWidth="1.75"
                  strokeLinejoin="round"
                />
                <path
                  d="M12 2.75V9.15M12 14.85v6.4M4.25 7.25l5.25 3.05M19.75 7.25l-5.25 3.05"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                  opacity="0.46"
                />
                <circle cx="12" cy="12" r="2.7" fill="#60A5FA" />
              </svg>
            </div>
            <div className="obs-brand-text">
              <strong>BlackList</strong>
              <span className="obs-brand-sub">MSBD5017 实证工作台</span>
            </div>
          </a>

          <div className="obs-sidebar-scroll">
            <div className="obs-nav-label">工作台</div>
            <nav className="obs-nav">
              <span
                className={`obs-nav-lens ${navLens.animate ? "animate" : ""}`}
                aria-hidden="true"
                style={{
                  height: navLens.h,
                  transform: `translate3d(0, ${navLens.y}px, 0)`,
                  opacity: navLens.h > 0 ? 1 : 0,
                }}
              />
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  ref={(el) => {
                    if (el) navBtnRefs.current.set(id, el)
                    else navBtnRefs.current.delete(id)
                  }}
                  type="button"
                  className="obs-nav-btn"
                  aria-current={view === id ? "page" : undefined}
                  onClick={() => navigate(id)}
                >
                  <Icon size={15} aria-hidden />
                  <span>{label}</span>
                  {id === "live-audit" && liveActive && <span className="obs-nav-dot" aria-hidden />}
                </button>
              ))}
            </nav>
          </div>
        </div>

        <div className="obs-sidebar-foot">
          <div className="obs-nav-label">研究交付</div>
          <a className="obs-foot-link" href="/docs/final-report.html" target="_blank" rel="noreferrer">
            <FileText size={14} aria-hidden />
            英文最终论文
          </a>
          <a className="obs-foot-link" href="/merged-live-events.csv" download>
            <ArrowDownToLine size={14} aria-hidden />
            滚动全量归档 CSV
          </a>
          <a className="obs-foot-link" href="/study_counts.csv" download>
            <ArrowDownToLine size={14} aria-hidden />
            跨链统计汇总 CSV
          </a>
        </div>
      </aside>

      <div className="obs-main">
        <div className="obs-topbar-wrap">
          <header className="obs-topbar">
            <div className="obs-topbar-left">
              <button
                type="button"
                className="obs-icon-btn square obs-mobile-menu"
                aria-label={menuOpen ? "关闭导航" : "打开导航"}
                onClick={() => setMenuOpen(!menuOpen)}
              >
                {menuOpen ? <X size={16} aria-hidden /> : <Menu size={16} aria-hidden />}
              </button>
              <form className="obs-search-form" onSubmit={onGlobalSearchSubmit}>
                <Search size={14} className="obs-search-icon" aria-hidden />
                <input
                  ref={searchInputRef}
                  type="search"
                  className="obs-search-input"
                  placeholder="检索 Ethereum (0x…) / TRON (T…) 地址或交易哈希…"
                  value={globalSearch}
                  onChange={(e) => setGlobalSearch(e.target.value)}
                />
                {!globalSearch && <kbd className="obs-kbd" aria-hidden="true">⌘K</kbd>}
              </form>
            </div>

            <div className="obs-topbar-right">
              {data && (
                <button
                  type="button"
                  className={`obs-status-pill ${statusClass}`}
                  onClick={() => navigate("live-audit")}
                >
                  <span className="obs-pulse" aria-hidden />
                  {statusLabel}
                </button>
              )}
              <button
                type="button"
                className="obs-icon-btn"
                onClick={() => void refresh()}
                disabled={loading}
              >
                <RefreshCw size={14} className={loading ? "spinning" : ""} aria-hidden />
                刷新
              </button>
              <button
                type="button"
                className="obs-icon-btn square"
                aria-label={dark ? "切换浅色主题" : "切换深色主题"}
                onClick={() => setDark(!dark)}
              >
                {dark ? <Sun size={15} aria-hidden /> : <Moon size={15} aria-hidden />}
              </button>
            </div>
          </header>
        </div>

        <main className="obs-workspace">
          {error && (
            <div className="error-banner" role="alert">
              <CircleAlert size={16} aria-hidden />
              无法读取本地数据接口（/api/overview）。请确认本机看板服务正在运行，然后点击右上角刷新。
            </div>
          )}

          {data && (data.study?.history?.length ?? 0) === 0 && (
            <div className="error-banner" role="status">
              <CircleAlert size={16} aria-hidden />
              固定研究快照未加载（{`data/observations/comparison/study.json`} 缺失）：跨链对比与深度实证区块将为空。
              扩展层（Base / Arbitrum、标签、定向流出、截止余额）与实时采集不受影响，快照获取方式见
              <a href="/docs/delivery.md" target="_blank" rel="noreferrer">交付指南</a>。
            </div>
          )}

          {!data && !error && (
            <div className="stack-lg">
              <div className="skeleton" style={{ height: 102 }} />
              <div className="skeleton" style={{ height: 340 }} />
            </div>
          )}

          {data && (
            <GlassStage viewKey={view}>
              {view === "overview" && (
                <OverviewView data={data} onNavigate={navigate} onSearchAddress={openExplorerWith} />
              )}
              {view === "data" && <DataView data={data} onSearchAddress={openExplorerWith} />}
              {view === "cross-chain" && <CrossChainView data={data} />}
              {view === "expansion" && <ExpansionView data={data} onSearchAddress={openExplorerWith} />}
              {view === "deep-dives" && (
                <DeepDivesView
                  data={data}
                  activeTab={deepTab}
                  onTabChange={setDeepTab}
                  onSearchAddress={openExplorerWith}
                />
              )}
              {view === "explorer" && (
                <ExplorerView
                  featured={data.featured_addresses ?? []}
                  initialQuery={explorerQuery}
                />
              )}
              {view === "live-audit" && <LiveAuditView data={data} />}
              {view === "policy" && <PolicyView data={data} />}
            </GlassStage>
          )}
        </main>
      </div>
    </div>
  )
}

createRoot(document.getElementById("root")!).render(<App />)
