const STAGES = ['Detected', 'Investigating', 'Awaiting approval', 'Recovering', 'Verifying', 'Resolved']
const INDEX = { Open: 0, Investigating: 1, 'Awaiting approval': 2, Recovering: 3, Monitoring: 4, Resolved: 5 }

/** Where an incident is in the detect -> investigate -> approve -> recover -> verify loop. */
export default function Lifecycle({ status, autoApproved = false }) {
  const escalated = status === 'Escalated'
  const current = escalated ? 4 : INDEX[status] ?? 0
  return <ol className={`lifecycle ${escalated ? 'lifecycle-escalated' : ''}`} aria-label={`Incident stage: ${escalated ? 'Escalated to a human' : STAGES[current]}`}>
    {STAGES.map((stage, i) => {
      const skipped = i === 2 && autoApproved && i < current
      const state = i < current || status === 'Resolved' ? 'done' : i === current ? 'current' : 'todo'
      return <li key={stage} className={`life-step life-${state} ${skipped ? 'life-skipped' : ''}`} aria-current={state === 'current' ? 'step' : undefined}>
        <span className="life-dot" /><span className="life-label">{skipped ? 'Auto-approved' : stage}</span>
      </li>
    })}
    {escalated && <li className="life-step life-escalated"><span className="life-dot" /><span className="life-label">Escalated to a human</span></li>}
  </ol>
}
