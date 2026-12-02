import type { Pipeline, PipelineStep } from '../api/types'
import { usd } from '../components/format'
import { STEPS } from './steps'
import styles from './PipelineProgress.module.css'

function Marker({ step, index }: { step: PipelineStep; index: number }) {
  if (step.status === 'completed') {
    return (
      <span className={[styles.marker, styles.done].join(' ')} aria-hidden>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4">
          <path d="m5 13 4 4L19 7" />
        </svg>
      </span>
    )
  }
  if (step.status === 'running') {
    return (
      <span className={[styles.marker, styles.running].join(' ')} aria-hidden>
        <span className={styles.spinner} />
      </span>
    )
  }
  if (step.status === 'failed') {
    return (
      <span className={[styles.marker, styles.failed].join(' ')} aria-hidden>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
          <path d="M18 6 6 18M6 6l12 12" />
        </svg>
      </span>
    )
  }
  if (step.status === 'skipped') {
    return <span className={[styles.marker, styles.skipped].join(' ')} aria-hidden>–</span>
  }
  return <span className={styles.marker} aria-hidden>{index + 1}</span>
}

/**
 * As nove etapas, do começo ao fim, desde antes de a primeira rodar.
 *
 * Mostrar o caminho inteiro em vez de revelá-lo aos poucos é deliberado: a
 * criação leva minutos, e quem espera precisa saber quanto falta, não só o
 * que está acontecendo agora.
 */
export function PipelineProgress({ pipeline }: { pipeline: Pipeline }) {
  const porNome = new Map(pipeline.steps.map((s) => [s.name, s]))
  const gasto = pipeline.cost_usd ?? 0
  const estourou = gasto >= pipeline.max_cost_usd

  return (
    <div>
      <ol className={styles.list}>
        {STEPS.map((spec, index) => {
          const step = porNome.get(spec.name)
          if (!step) return null
          const pendente = step.status === 'pending'
          return (
            <li className={styles.step} key={spec.name}>
              <Marker step={step} index={index} />
              <div className={styles.body}>
                <div className={styles.label}>
                  <span className={pendente ? styles.pendingLabel : undefined}>
                    {spec.label}
                  </span>
                  {step.duration_ms !== null ? (
                    <span className={styles.meta}>
                      {(step.duration_ms / 1000).toFixed(1)}s
                      {step.cost_usd ? ` · ${usd(step.cost_usd, 4)}` : ''}
                    </span>
                  ) : null}
                </div>
                {step.status === 'running' || step.status === 'failed' ? (
                  <div className={styles.explains}>{spec.explains}</div>
                ) : null}
                {step.error ? (
                  <div className={styles.error}>{String(step.error.message ?? '')}</div>
                ) : null}
                {step.attempts > 1 && step.status !== 'failed' ? (
                  <div className={styles.explains}>
                    Repetida {step.attempts}× — a primeira tentativa falhou.
                  </div>
                ) : null}
              </div>
            </li>
          )
        })}
      </ol>

      <div className={styles.footer}>
        <span>
          {pipeline.tokens_in.toLocaleString('pt-BR')} /{' '}
          {pipeline.tokens_out.toLocaleString('pt-BR')} tokens
        </span>
        <span className={[styles.budget, estourou ? styles.over : ''].join(' ')}>
          {usd(gasto, 4)} de {usd(pipeline.max_cost_usd)}
        </span>
      </div>
    </div>
  )
}
