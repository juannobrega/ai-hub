import type { SimilarAgent } from '../api/types'
import { Button } from '../components/Button'
import { Tooltip } from '../ui/Tooltip'
import { mark } from './mark'
import styles from './SimilarAgents.module.css'

/**
 * Aviso de que já existe agente parecido com o que está sendo pedido.
 *
 * Mostra, não decide. A pontuação é um sinal fraco nesta escala de catálogo —
 * uma coincidência de "valor total" pontua tão alto quanto uma sobreposição
 * real de domínio. Por isso os termos que casaram aparecem: ver
 * "cobol, mainframe" é diferente de ver "valor, total", e essa distinção o
 * número não faz.
 */
export function SimilarAgents({
  agents,
  onEvolve,
}: {
  agents: SimilarAgent[]
  onEvolve: (agent: SimilarAgent) => void
}) {
  if (agents.length === 0) return null
  return (
    <div className={styles.box}>
      <div className={styles.head}>
        <b>Já existe algo parecido.</b> Evoluir um agente existente mantém o conhecimento
        de domínio num lugar só e deixa a mudança registrada na linha do tempo. Criar
        outro é a escolha certa quando o que ele devolve é diferente — código num,
        parecer no outro. Confira pelos termos em comum:
      </div>
      {agents.map((a) => {
        const m = mark(a.slug, a.name)
        return (
          <div key={a.id} className={styles.item}>
            <span className={styles.mark} style={{ background: m.bg, color: m.fg }} aria-hidden>
              {m.initials}
            </span>
            <div className={styles.body}>
              <div className={styles.name}>{a.name}</div>
              <div className={styles.terms}>
                {a.matched_terms.map((t) => (
                  <span key={t} className={styles.term}>
                    {t}
                  </span>
                ))}
              </div>
              {a.capabilities.length > 0 ? (
                <div className={styles.caps}>
                  {a.capabilities.length} capacidades · {a.lifecycle}
                </div>
              ) : null}
            </div>
            <div className={styles.actions}>
              <Tooltip content="Gera uma versão nova deste agente, somando a capacidade pedida ao que ele já faz.">
                <Button size="sm" onClick={() => onEvolve(a)}>
                  Evoluir este
                </Button>
              </Tooltip>
            </div>
          </div>
        )
      })}
    </div>
  )
}

/** Confirmação do alvo quando a tela já entrou em modo de evolução. */
export function EvolveTarget({ agent, onCancel }: { agent: SimilarAgent; onCancel: () => void }) {
  const m = mark(agent.slug, agent.name)
  return (
    <div className={[styles.box, styles.target].join(' ')}>
      <div className={styles.head}>
        <b>Evoluindo um agente existente.</b> A versão nova vai conter o que ele já faz,
        mais o que você descrever abaixo. Nada é removido sem você pedir.
      </div>
      <div className={styles.item}>
        <span className={styles.mark} style={{ background: m.bg, color: m.fg }} aria-hidden>
          {m.initials}
        </span>
        <div className={styles.body}>
          <div className={styles.name}>{agent.name}</div>
          <div className={styles.caps}>
            {agent.capabilities.length} capacidades hoje
            {agent.model_ref ? ` · ${agent.model_ref}` : ''}
          </div>
        </div>
        <div className={styles.actions}>
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Criar agente novo
          </Button>
        </div>
      </div>
    </div>
  )
}
