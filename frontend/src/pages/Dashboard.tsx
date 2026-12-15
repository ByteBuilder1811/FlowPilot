import { Link, useNavigate } from 'react-router-dom'
import { useState, type ReactNode } from 'react'
import { Play, ShieldCheck, FlaskConical, TriangleAlert, Plus, Activity, CircleCheck, CircleX, Hand, ArrowUpRight } from 'lucide-react'
import { api } from '../api'
import { useAsync } from '../hooks'
import { AnimatedNumber, Button, Empty, ErrorState, Loading, PageHeader, Panel, StatusBadge, SysLabel, statusColor } from '../components/ui'
import RunTable from '../components/RunTable'

/** KPI card. Calm by default: a number only takes a colour when it means something (failures, pending decisions). */
function Stat({ label, value, tone = 'var(--color-fg)', sub, to, icon }: { label: string; value: number; tone?: string; sub?: string; to?: string; icon: ReactNode }) {
  const lit = value > 0 && tone !== 'var(--color-fg)'
  const body = (
    <div className="glass lift group relative h-full overflow-hidden rounded-xl px-4 pb-3.5 pt-3">
      <div className="flex items-center justify-between">
        <span className="text-[12.5px] font-medium text-muted">{label}</span>
        <span className="grid size-7 place-items-center rounded-lg border border-line bg-white/[.03]" style={{ color: lit ? tone : 'var(--color-faint)' }}>{icon}</span>
      </div>
      <div className="font-display mt-2 text-[30px] font-semibold leading-none" style={{ color: lit ? tone : 'var(--color-fg)' }}><AnimatedNumber value={value} /></div>
      {sub && <div className="mt-2 truncate text-[12px] text-muted">{sub}</div>}
      {to && <ArrowUpRight className="absolute bottom-3 right-3 size-3.5 text-faint opacity-0 transition-opacity group-hover:opacity-100" />}
    </div>
  )
  return to ? <Link to={to} className="block h-full">{body}</Link> : body
}

const ORDER = ['running', 'retrying', 'waiting_for_approval', 'queued', 'succeeded', 'failed', 'timed_out', 'cancelled']
const LABEL: Record<string, string> = { running: 'running', retrying: 'retrying', waiting_for_approval: 'awaiting', queued: 'queued', succeeded: 'succeeded', failed: 'failed', timed_out: 'timed out', cancelled: 'cancelled' }

/** Compact status strip: real run counts only. Only in-flight work gets the live (cyan) treatment. */
function Hero({ d }: { d: any }) {
  const rc = d.run_counts as Record<string, number>
  const keys = ORDER.filter(k => rc[k])
  const total = keys.reduce((n, k) => n + rc[k], 0)
  const inFlight = ['running', 'retrying', 'waiting_for_approval', 'queued'].reduce((n, k) => n + (rc[k] ?? 0), 0)
  const live = (k: string) => k === 'running'
  return (
    <section className="glass hairline overflow-hidden rounded-2xl">
      <div className="grid gap-x-8 gap-y-3 px-5 py-4 max-sm:px-4 lg:grid-cols-[minmax(0,1fr)_minmax(320px,440px)] lg:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="font-display text-[22px] font-bold leading-tight tracking-tight max-sm:text-[19px]">Agent flight deck</h2>
            {inFlight > 0 ? <SysLabel tone="signal" live>{inFlight} in flight</SysLabel> : <SysLabel tone="ok">idle · all runs landed</SysLabel>}
          </div>
          <p className="mt-1 text-[13px] text-muted">
            <span className="tabular text-fg">{d.workflow_count}</span> workflow{d.workflow_count === 1 ? '' : 's'} · <span className="tabular text-fg">{d.total_runs}</span> live run{d.total_runs === 1 ? '' : 's'} recorded
          </p>
        </div>
        <div className="min-w-0">
          <div className="flex h-2.5 w-full gap-[3px] overflow-hidden rounded-[4px] bg-[#141826] p-[2px]" role="img" aria-label={`Run status distribution: ${keys.map(k => `${rc[k]} ${LABEL[k]}`).join(', ') || 'no runs'}`}>
            {keys.map(k => <span key={k} className="h-full rounded-[2px] transition-[flex-grow] duration-700" style={{ flexGrow: rc[k], background: statusColor(k), boxShadow: live(k) ? `0 0 8px ${statusColor(k)}` : undefined }} />)}
            {!total && <span className="h-full flex-1 rounded-[2px] bg-line" />}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
            {keys.map(k => <span key={k} className="flex items-center gap-1.5 text-[12.5px] text-muted"><span className="size-2 rounded-[2px]" style={{ background: statusColor(k) }} /><span className="tabular text-fg">{rc[k]}</span>{LABEL[k]}</span>)}
            {!total && <span className="text-[12.5px] text-faint">No runs recorded yet.</span>}
          </div>
        </div>
      </div>
    </section>
  )
}

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.get('/api/dashboard'), [], 3000)
  const meta = useAsync(() => api.get('/api/meta'), [])
  const nav = useNavigate()
  const [busy, setBusy] = useState('')
  const [exErr, setExErr] = useState('')
  const approvals = useAsync(() => api.get('/api/approvals?status=pending'), [], 3000)

  async function loadExample(key: string) {
    setBusy(key); setExErr('')
    try { const r = await api.post(`/api/examples/${key}/load`); nav(`/workflows/${r.id}`) } catch (e: any) { setExErr(`Couldn't load the example: ${e.message}`) } finally { setBusy('') }
  }
  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState error={error} retry={reload} />
  const d = data!
  const rc = d.run_counts
  const failed = (rc.failed ?? 0) + (rc.timed_out ?? 0)
  const empty = d.workflow_count === 0 && d.total_runs === 0

  return (
    <>
      <PageHeader title="Overview" subtitle="Live view of your workspace. Everything below is read from your persisted runs." actions={<Button variant="primary" onClick={() => nav('/workflows')}><Plus className="size-4" />New workflow</Button>} />
      <div className="boot space-y-5 p-6 max-sm:p-4">
        {(approvals.data?.length ?? 0) > 0 && (
          <section className="glass overflow-hidden rounded-xl border-warn/45" data-testid="needs-decision">
            <header className="relative flex items-center justify-between border-b border-warn/25 bg-warn/[.06] px-4 py-2.5">
              <h2 className="flex items-center gap-2 text-[13px] font-semibold text-warn"><ShieldCheck className="size-3.5" />Needs your decision</h2>
              <span className="tabular rounded-full bg-warn/15 px-2 py-0.5 text-[12px] font-semibold text-warn">{approvals.data!.length}</span>
            </header>
            <ul className="relative">{approvals.data!.map((a: any) => (
              <li key={a.id} className="flex items-center justify-between gap-3 border-b border-line/60 px-4 py-2.5 last:border-0">
                <div className="min-w-0"><div className="truncate font-medium">{a.kind === 'reconcile' ? 'Outcome unknown — reconcile' : a.proposed?.title ?? `Approve ${a.proposed?.tool}`}</div>
                  <div className="truncate font-mono text-[11.5px] text-muted">{a.workflow_name} · {a.node_id}</div></div>
                <Link to={`/runs/${a.run_id}`}><Button size="sm" variant="primary" className="whitespace-nowrap" aria-label={`Review approval: ${a.proposed?.title ?? a.proposed?.tool ?? a.workflow_name}`}>Review approval</Button></Link>
              </li>))}</ul>
          </section>
        )}

        <Hero d={d} />
        {empty && (
          <Panel hud="violet">
            <Empty icon={<Play className="size-6" />} title="Start with a working example"
              action={<div className="flex flex-wrap justify-center gap-2">{(meta.data?.examples ?? []).map((e: any) => <Button key={e.key} busy={busy === e.key} variant={e.key === 'resilient' ? 'primary' : 'secondary'} onClick={() => loadExample(e.key)}>{e.name}</Button>)}</div>}>
              {exErr && <span role="alert" className="mb-2 block text-bad">{exErr}</span>}Examples are clearly marked as samples and run entirely on mock tools and a deterministic mock model, so no credentials are needed.
            </Empty>
          </Panel>
        )}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Stat label="Live runs" value={d.total_runs} icon={<Activity className="size-3.5" />} tone={(rc.running ?? 0) > 0 ? 'var(--color-signal)' : 'var(--color-fg)'} sub={`${d.workflow_count} workflow${d.workflow_count === 1 ? '' : 's'}`} to="/runs?mode=live" />
          <Stat label="Succeeded" value={rc.succeeded ?? 0} icon={<CircleCheck className="size-3.5" />} />
          <Stat label="Failed / timed out" value={failed} icon={<CircleX className="size-3.5" />} tone="var(--color-bad)" sub="live runs only" to="/runs?status=failed,timed_out&mode=live" />
          <Stat label="Pending approvals" value={d.pending_approvals} icon={<Hand className="size-3.5" />} tone="var(--color-warn)" sub={d.pending_approvals ? 'Runs are paused for you' : 'Nothing waiting'} />
          <Stat label="Regression cases" value={d.case_count} icon={<FlaskConical className="size-3.5" />} sub={d.case_count ? `${d.regression_status.passed} pass · ${d.regression_status.failed} fail · ${d.regression_status.inconclusive} inconclusive` : 'None saved yet'} to="/lab" />
        </div>

        <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
          <Panel title="Recent runs" pad={false} actions={<Link to="/runs" className="text-[12.5px] text-accent hover:text-fg">All runs →</Link>}>
            {d.recent_runs.length ? <RunTable runs={d.recent_runs} compact /> : <Empty title="No runs yet">Run a workflow from the Studio and it will appear here.</Empty>}
          </Panel>
          <div className="space-y-5">
            <Panel hud="bad" title={<span className="flex items-center gap-2"><TriangleAlert className="size-3.5 text-bad" />Recent failures</span>} pad={false}>
              {d.recent_failures.length ? <ul>{d.recent_failures.map((r: any) => (
                <li key={r.id} className="relative border-b border-line/60 py-2.5 pl-5 pr-4 last:border-0">
                  <span className="absolute inset-y-2.5 left-0 w-[3px] rounded-r-full bg-bad shadow-[0_0_8px_var(--color-bad)]" aria-hidden />
                  <div className="flex items-center justify-between gap-2"><Link to={`/runs/${r.id}`} className="truncate font-medium hover:text-accent">{r.workflow_name}</Link><StatusBadge status={r.status} /></div>
                  <div className="mt-1 line-clamp-2 font-mono text-[11px] text-muted"><span className="text-bad">{r.error?.code}</span>: {r.error?.message}</div>
                </li>))}</ul> : <Empty title="No failures">Failed runs show up here with their error.</Empty>}
            </Panel>
            <Panel title={<span className="flex items-center gap-2"><FlaskConical className="size-3.5" />Regression status</span>}>
              {d.case_count ? <div className="grid grid-cols-3 gap-2">{([['passed', 'var(--color-ok)'], ['failed', 'var(--color-bad)'], ['inconclusive', 'var(--color-warn)']] as const).map(([k, c]) => (
                <div key={k} className="rounded-lg border border-line bg-white/[.02] px-3 py-2"><div className="font-display text-[22px] font-semibold leading-none" style={{ color: d.regression_status[k] ? c : 'var(--color-muted)' }}><AnimatedNumber value={d.regression_status[k]} /></div><div className="mt-1.5 text-[11.5px] text-faint font-medium">{k}</div></div>))}</div>
                : <p className="text-muted">Turn a failed run into a regression case from its run page, then replay it here.</p>}
            </Panel>
          </div>
        </div>
      </div>
    </>
  )
}
