/** Üstteki adım adım ilerleme çubuğu. Her adım her zaman tıklanabilir:
 *  ileri gidilebilir, tamamlanmış ya da önceki adımlara dönülebilir. */
export type WorkflowStep<K extends string> = {
  key: K
  label: string
  hint: string
  done: boolean
}

export default function StepProgress<K extends string>({
  steps,
  current,
  onGo,
}: {
  steps: WorkflowStep<K>[]
  current: K | null
  onGo: (key: K) => void
}) {
  const index = steps.findIndex((step) => step.key === current)
  const doneCount = steps.filter((step) => step.done).length
  const percent = Math.round((doneCount / steps.length) * 100)
  const prev = index > 0 ? steps[index - 1] : null
  const next = index >= 0 && index < steps.length - 1 ? steps[index + 1] : null
  // Akışa dışarıdan gelindiyse (ör. Genel Bakış) ilk tamamlanmamış adım önerilir.
  const suggested = index < 0 ? steps.find((step) => !step.done) ?? null : null

  return (
    <nav className="steps" aria-label="Başvuru adımları" style={{ ['--steps-progress' as string]: `${percent}%` }}>
      <div className="steps-track" aria-hidden="true">
        <div className="steps-fill" style={{ width: `${percent}%` }} />
      </div>
      <ol className="steps-list">
        {steps.map((step, i) => {
          const state = step.key === current ? 'current' : step.done ? 'done' : 'todo'
          return (
            <li key={step.key} className={`steps-item ${state}`} style={{ ['--i' as string]: i }}>
              <button
                type="button"
                className={`step ${state}`}
                aria-current={step.key === current ? 'step' : undefined}
                title={step.hint}
                onClick={() => onGo(step.key)}
              >
                <span className="step-num">{step.done && step.key !== current ? '✓' : i + 1}</span>
                <span className="step-text">
                  <span className="step-label">{step.label}</span>
                  <span className="step-hint">{step.hint}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ol>
      <div className="steps-nav">
        <span className="small muted">
          {doneCount}/{steps.length} adım tamam
        </span>
        <span className="spacer" />
        {prev && (
          <button className="btn btn-sm" type="button" onClick={() => onGo(prev.key)}>
            ← {prev.label}
          </button>
        )}
        {next && (
          <button className="btn btn-sm btn-primary" type="button" onClick={() => onGo(next.key)}>
            {next.label} →
          </button>
        )}
        {suggested && (
          <button className="btn btn-sm btn-primary" type="button" onClick={() => onGo(suggested.key)}>
            Sıradaki adım: {suggested.label} →
          </button>
        )}
      </div>
    </nav>
  )
}
