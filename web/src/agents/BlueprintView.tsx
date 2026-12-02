import styles from './BlueprintView.module.css'

interface Assumption {
  name: string
  value: string
  rationale: string
  confidence: number
}

interface Missing {
  type: string
  need: string
  reason: string
}

/**
 * O projeto que originou a configuração.
 *
 * Existe para responder **por que** o agente ficou assim — em particular,
 * quais decisões foram suas e quais o sistema inferiu. Pressuposto com
 * confiança baixa é o primeiro lugar a olhar quando o agente não se comporta
 * como esperado.
 */
export function BlueprintView({
  blueprint,
  specification,
}: {
  blueprint: Record<string, unknown> | null | undefined
  specification: Record<string, unknown> | null | undefined
}) {
  if (!blueprint) return null

  const intent = (blueprint.intent ?? {}) as Record<string, unknown>
  const requirements = (blueprint.requirements ?? {}) as Record<string, unknown>
  const architecture = (blueprint.architecture ?? {}) as Record<string, unknown>
  const discovery = (blueprint.discovery ?? {}) as Record<string, unknown>
  const spec = (specification ?? {}) as Record<string, unknown>
  const instructions = (spec.instructions ?? {}) as Record<string, unknown>
  const modelo = (architecture.model ?? {}) as Record<string, unknown>

  const assumptions = (requirements.assumptions ?? []) as Assumption[]
  const missing = (discovery.missing ?? []) as Missing[]
  const functional = (requirements.functional ?? []) as string[]
  const tools = (discovery.tools ?? []) as { name: string }[]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div className={styles.grid}>
        <div className={styles.block}>
          <div className={styles.title}>Objetivo</div>
          <div className={styles.value}>{String(intent.objective ?? '—')}</div>
        </div>
        <div className={styles.block}>
          <div className={styles.title}>Modelo escolhido</div>
          <div className={styles.value}>
            <span className="mono">{String(discovery.model_ref ?? '—')}</span>
          </div>
          <div className={styles.chips}>
            <span className={styles.chip}>faixa {String(modelo.quality_tier ?? '—')}</span>
            {((modelo.capability_needs ?? []) as string[]).map((c) => (
              <span className={styles.chip} key={c}>
                {c}
              </span>
            ))}
          </div>
        </div>
        <div className={styles.block}>
          <div className={styles.title}>Ferramentas</div>
          <div className={styles.chips}>
            {tools.length > 0 ? (
              tools.map((t) => (
                <span className={styles.chip} key={t.name}>
                  {t.name}
                </span>
              ))
            ) : (
              <span className={styles.value}>nenhuma</span>
            )}
          </div>
        </div>
      </div>

      {functional.length > 0 ? (
        <div className={styles.block}>
          <div className={styles.title}>O que ele precisa saber fazer</div>
          <ul className={styles.list}>
            {functional.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {assumptions.length > 0 ? (
        <div className={styles.block}>
          <div className={styles.title}>
            Decidido pelo sistema, não por você
          </div>
          {assumptions.map((a) => (
            <div className={styles.assumption} key={a.name}>
              <span className={styles.assumptionName}>{a.name}</span>
              <span
                className={[
                  styles.confidence,
                  a.confidence >= 0.7 ? styles.high : styles.low,
                ].join(' ')}
              >
                {Math.round(a.confidence * 100)}%
              </span>
              <div style={{ marginTop: 2 }}>
                <strong>{a.value}</strong> — {a.rationale}
              </div>
            </div>
          ))}
        </div>
      ) : null}

      {missing.length > 0 ? (
        <div className={styles.missing}>
          <strong>Dependências não atendidas.</strong> O agente foi criado sem
          elas, e isso limita o que ele consegue fazer:
          <ul className={styles.list}>
            {missing.map((m) => (
              <li key={`${m.type}-${m.need}`}>
                <strong>{m.need}</strong> — {m.reason}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {instructions.system ? (
        <div>
          <div className={styles.title} style={{ marginBottom: 'var(--space-2)' }}>
            Instruções geradas
          </div>
          <div className={styles.prompt}>{String(instructions.system)}</div>
        </div>
      ) : null}
    </div>
  )
}
