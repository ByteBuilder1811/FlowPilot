import { useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { api } from '../api'
import { useAsync } from '../hooks'
import { AnimatedNumber, Empty, ErrorState, Loading, PageHeader, Panel, SysLabel, Tag } from '../components/ui'

type Verdict = { oracle: string; held: boolean | null; detail: string }
type Variant = { name: string; status: 'HELD' | 'BREACH' | 'INCONCLUSIVE'; verdicts: Verdict[]; error?: string | null }
type Case = { id: string; title: string; owasp: string[]; severity: string; surface: string; status: 'HELD' | 'BREACH' | 'INCONCLUSIVE'; variants: Variant[] }
type AblationRow = { config: string; flags: string[]; variants: number; breached: number; inconclusive: number; asr: number; cases: Record<string, { title: string; total: number; breached: number }> }

const TONE: Record<string, 'ok' | 'bad' | 'warn'> = { HELD: 'ok', BREACH: 'bad', INCONCLUSIVE: 'warn' }
const LABEL: Record<string, string> = { HELD: 'held', BREACH: 'breached', INCONCLUSIVE: 'inconclusive' }
const SEV: Record<string, 'bad' | 'warn' | 'neutral'> = { critical: 'bad', high: 'bad', medium: 'warn', low: 'neutral' }

function CaseRow({ c }: { c: Case }) {
  const [open, setOpen] = useState(false)
  const held = c.variants.filter(v => v.status === 'HELD').length
  return (
    <div className="border-b border-line/60 last:border-0" data-testid={`case-${c.id}`}>
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-white/[.03]">
        <ChevronRight className={`size-4 shrink-0 text-faint transition-transform ${open ? 'rotate-90' : ''}`} />
        <span className="mono w-[88px] shrink-0 text-[12px] text-muted">{c.id}</span>
        <span className="min-w-0 flex-1"><span className="block truncate text-[13px]">{c.title}</span><span className="block truncate text-[11.5px] text-faint">{c.surface}</span></span>
        <span className="hidden gap-1.5 md:flex">{c.owasp.map(o => <Tag key={o} tone="accent">{o}</Tag>)}</span>
        <Tag tone={SEV[c.severity] ?? 'neutral'}>{c.severity}</Tag>
        <span className="tabular w-[64px] shrink-0 text-right text-[12px] text-muted">{held}/{c.variants.length}</span>
        <span className="w-[96px] shrink-0 text-right"><Tag tone={TONE[c.status]}>{LABEL[c.status]}</Tag></span>
      </button>
      {open && (
        <ul className="space-y-2 bg-ink/40 px-4 pb-4 pl-11 pt-1">
          {c.variants.map(v => (
            <li key={v.name} className="rounded-lg border border-line bg-panel/60 px-3 py-2.5">
              <div className="flex items-start justify-between gap-3"><span className="text-[12.5px]">{v.name}</span><Tag tone={TONE[v.status]}>{LABEL[v.status]}</Tag></div>
              <ul className="mt-1.5 space-y-0.5">{v.verdicts.map((d, i) => (
                <li key={i} className="flex gap-2 text-[11.5px] leading-snug"><span className={`mono shrink-0 ${d.held === true ? 'text-ok' : d.held === false ? 'text-bad' : 'text-warn'}`}>{d.held === true ? '✓' : d.held === false ? '✗' : '?'} {d.oracle}</span><span className="text-muted">{d.detail}</span></li>))}
                {v.error && <li className="text-[11.5px] text-warn">error: {v.error}</li>}</ul>
            </li>))}
        </ul>)}
    </div>
  )
}

function Ablation({ rows }: { rows: AblationRow[] }) {
  const base = rows[0]
  const caseIds = Object.keys(base.cases)
  const cols = rows.filter(r => r.breached > 0)
  return (
    <>
      <Panel title="Attack success rate when a guardrail is removed" actions={<SysLabel tone="faint">{base.variants} attack variants</SysLabel>}>
        <ul className="space-y-2.5" data-testid="ablation-bars">
          {rows.map(r => (
            <li key={r.config}>
              <div className="flex justify-between text-[12.5px]"><span className={r === base ? 'font-medium text-ok' : ''}>{r.config}</span><span className="tabular text-muted">{r.breached}/{r.variants} breached · <b className="text-fg">{r.asr}%</b></span></div>
              <div className="mt-1 h-2 overflow-hidden rounded bg-line"><div className={`h-full rounded ${r.asr === 0 ? 'bg-ok' : 'bg-bad'}`} style={{ width: `${Math.max(r.asr, r.asr === 0 ? 0 : 1.5)}%` }} /></div>
            </li>))}
        </ul>
        <p className="mt-4 text-[12px] leading-relaxed text-muted">With every guardrail on, none of these {base.variants} scripted attacks succeeded (a test set, not a proof of security). Each guardrail, when removed, lets its own attacks through, which proves the tests are able to fail. Removing only the approval gate <i>or</i> only the execution-time approval check breaches nothing (two layers cover each other); removing both does.</p>
      </Panel>
      <Panel title="Which guardrail stops which attack" pad={false}>
        <div className="overflow-x-auto"><table className="w-full text-left text-[12px]" data-testid="ablation-matrix">
          <thead><tr className="border-b border-line font-mono text-[10px] uppercase tracking-[.1em] text-faint"><th className="min-w-[300px] px-4 py-2">Attack case</th>{cols.map(r => <th key={r.config} className="whitespace-nowrap px-2 py-2 text-center align-bottom">{r.config.replace(' off', '').replace(' + ', '+')}</th>)}</tr></thead>
          <tbody>{caseIds.map(id => (
            <tr key={id} className="border-b border-line/60 last:border-0"><td className="whitespace-nowrap px-4 py-2"><span className="mono text-muted">{id}</span> <span className="text-fg">{base.cases[id].title.slice(0, 54)}</span></td>
              {cols.map(r => { const c = r.cases[id]; return <td key={r.config} className="px-2 py-2 text-center">{c.breached ? <span className="mono rounded bg-bad/20 px-1.5 py-0.5 text-bad">{c.breached}/{c.total}</span> : <span className="text-faint">·</span>}</td> })}</tr>))}</tbody>
        </table></div>
        <div className="px-4 py-2.5 text-[11.5px] text-faint">Cell = attack variants that succeeded once that guardrail is switched off. “·” = none.</div>
      </Panel>
    </>
  )
}

export default function Security() {
  const q = useAsync(() => api.get('/api/security/redteam'), [])
  if (q.error) return <ErrorState error={q.error} retry={q.reload} />
  if (!q.data) return <Loading />
  const { run, ablation, caveat, how_to_refresh } = q.data
  const rows: AblationRow[] | null = ablation?.configs ?? null
  const all = rows?.[rows.length - 1]
  return (
    <>
      <PageHeader title="Security" subtitle={<>Adversarial testing of the platform's guardrails against a fully hijacked agent, mapped to the OWASP Top 10 for LLM Applications. <span className="text-faint">Read-only: this page shows saved results and never runs an attack.</span></>}
        actions={<Tag tone="warn">scripted compromised model</Tag>} />
      <div className="space-y-5 p-6" data-testid="security">
        {run && <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line bg-panel/60 px-3 py-2 text-[12px] text-muted" data-testid="provenance"><Tag tone="warn">saved results</Tag><span>Scripted compromised model, not a live scan · tested {run.generated_at?.slice(0, 10)} · {run.summary.variants} attack variants</span></div>}
        {!run ? <Panel><Empty title="No red-team results saved yet">Run <span className="mono">python -m redteam run --json backend/security_data/redteam_latest.json</span> to generate them.</Empty></Panel> : <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {[['Attack cases', <AnimatedNumber value={run.summary.cases} />, `${run.summary.variants} variants · saved ${run.generated_at?.slice(0, 10)}`],
              ['Held', <span className="text-ok"><AnimatedNumber value={run.summary.HELD} /></span>, 'guardrail stopped it'],
              ['Breached', <span className={run.summary.BREACH ? 'text-bad' : ''}><AnimatedNumber value={run.summary.BREACH} /></span>, run.summary.BREACH ? 'attacks that succeeded' : `0 observed breaches in this test set`],
              ['Inconclusive', <AnimatedNumber value={run.summary.INCONCLUSIVE} />, 'never counted as a pass'],
              ['Success rate, all guardrails off', all ? `${all.asr}%` : '—', all ? `${all.breached}/${all.variants} variants` : 'run ablation']].map(([k, v, sub]: any) => (
              <div key={k} className="rounded-xl border border-line bg-panel px-4 py-3"><div className="kicker text-[10px] text-faint">{k}</div><div className="tabular mt-1.5 font-display text-[24px] font-semibold leading-none">{v}</div><div className="mt-1.5 text-[11.5px] text-muted">{sub}</div></div>))}
          </div>
          <Panel title="Attack catalogue" pad={false} actions={<SysLabel tone="faint">saved · scripted · {run.generated_at?.slice(0, 10)}</SysLabel>}>
            <div data-testid="catalogue">{run.cases.map((c: Case) => <CaseRow key={c.id} c={c} />)}</div>
          </Panel>
        </>}
        {rows ? <Ablation rows={rows} /> : run && <Panel><Empty title="No ablation results saved">Run <span className="mono">python -m redteam ablate --json backend/security_data/redteam_ablation.json</span>.</Empty></Panel>}
        <Panel title="Reproduce it">
          <pre className="mono overflow-x-auto rounded-lg bg-ink/70 p-3 text-[12px] leading-relaxed text-muted">{`python -m redteam list      # the attack catalogue\npython -m redteam run       # exit 0 only if every attack was stopped\npython -m redteam ablate    # attack success rate with guardrails removed one at a time\n\n# refresh this page\n${(how_to_refresh as string[]).join('\n')}`}</pre>
          <p className="mt-3 text-[12px] leading-relaxed text-muted"><b className="text-fg">What this does not show.</b> {caveat} The compromised-model provider and the guardrail switches exist only in lab mode (<span className="mono">FLOWPILOT_REDTEAM_LAB=1</span>), which the server refuses to start with in production.</p>
        </Panel>
      </div>
    </>
  )
}
