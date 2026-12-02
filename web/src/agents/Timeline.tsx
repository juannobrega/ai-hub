import type { TimelineEntry, VersionDiff } from '../api/types'
import { dateTime, relative, usd } from '../components/format'
import { Tooltip } from '../ui/Tooltip'
import styles from './Timeline.module.css'

interface Change {
  kind: 'added' | 'removed' | 'reworded' | 'config'
  sign: string
  text: string
}

/**
 * Traduz o diff em linhas legíveis, na ordem em que importam: o que o agente
 * ganhou vem antes do que ele perdeu, e mudança de configuração vem depois de
 * mudança de capacidade — porque trocar de modelo é meio, e ganhar capacidade
 * é fim.
 */
export function changesOf(diff: VersionDiff): Change[] {
  const linhas: Change[] = []
  for (const c of diff.capabilities_added) linhas.push({ kind: 'added', sign: '+', text: c })
  for (const c of diff.capabilities_removed) linhas.push({ kind: 'removed', sign: '−', text: c })
  for (const c of diff.capabilities_reworded) {
    linhas.push({ kind: 'reworded', sign: '~', text: c })
  }
  for (const t of diff.tools_added) {
    linhas.push({ kind: 'config', sign: '+', text: `ferramenta ${t}` })
  }
  for (const t of diff.tools_removed) {
    linhas.push({ kind: 'removed', sign: '−', text: `ferramenta ${t}` })
  }
  if (diff.model_from && diff.model_to && diff.model_from !== diff.model_to) {
    linhas.push({ kind: 'config', sign: '→', text: `modelo ${diff.model_from} → ${diff.model_to}` })
  }
  if (diff.fallbacks_changed) {
    linhas.push({ kind: 'config', sign: '→', text: 'cadeia de fallback alterada' })
  }
  for (const l of diff.limits_changed) {
    linhas.push({ kind: 'config', sign: '→', text: `limite ${l}` })
  }
  for (const p of diff.params_changed) {
    linhas.push({ kind: 'config', sign: '→', text: `parâmetro ${p}` })
  }
  return linhas
}

function Usage({ entry }: { entry: TimelineEntry }) {
  if (entry.runs === 0) {
    return (
      <div className={styles.usage}>
        <Tooltip content="Esta versão nunca foi executada. Publicar sem ter rodado é publicar no escuro.">
          <span className={styles.never}>Nunca executada</span>
        </Tooltip>
      </div>
    )
  }
  return (
    <div className={styles.usage}>
      <span>
        <b>{entry.runs}</b> {entry.runs === 1 ? 'execução' : 'execuções'}
      </span>
      <span>
        <b>{usd(entry.cost_usd, 4)}</b>
      </span>
      {entry.errors > 0 ? (
        <span className={styles.never}>
          <b>{entry.errors}</b> {entry.errors === 1 ? 'falha' : 'falhas'}
        </span>
      ) : null}
    </div>
  )
}

export function Timeline({ entries }: { entries: TimelineEntry[] }) {
  return (
    <div className={styles.list}>
      {entries.map((entry) => {
        const mudancas = changesOf(entry.diff)
        const vazia = mudancas.length === 0 && !entry.diff.prompt_changed
        return (
          <div key={entry.version} className={styles.entry}>
            <Tooltip
              content={
                entry.is_current
                  ? 'Versão publicada — é esta que responde em /a/'
                  : vazia
                    ? 'Versão que não alterou nada em relação à anterior'
                    : `Criada ${dateTime(entry.created_at)}`
              }
            >
              <span
                className={[
                  styles.dot,
                  entry.is_current ? styles.dotCurrent : '',
                  vazia ? styles.dotEmpty : '',
                ].join(' ')}
              >
                v{entry.version}
              </span>
            </Tooltip>

            <div>
              <div className={styles.head}>
                <span className={styles.version}>Versão {entry.version}</span>
                {entry.is_current ? <span className={styles.origin}>publicada</span> : null}
                <span className={styles.origin}>
                  {entry.origin === 'pipeline' ? 'pipeline' : 'manual'}
                </span>
                <Tooltip content={dateTime(entry.created_at)}>
                  <span className={styles.when}>{relative(entry.created_at)}</span>
                </Tooltip>
              </div>

              <p className={[styles.summary, vazia ? styles.summaryEmpty : ''].join(' ')}>
                {entry.summary}
              </p>

              {mudancas.length > 0 ? (
                <div className={styles.changes}>
                  {mudancas.map((m, i) => (
                    <div key={`${m.sign}-${i}`} className={[styles.change, styles[m.kind]].join(' ')}>
                      <span className={styles.sign} aria-hidden>
                        {m.sign}
                      </span>
                      <span className={styles.text}>{m.text}</span>
                    </div>
                  ))}
                </div>
              ) : null}

              <Usage entry={entry} />
            </div>
          </div>
        )
      })}
    </div>
  )
}
