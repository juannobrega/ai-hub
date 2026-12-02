import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import type { Chain } from '../api/types'
import { Skeleton } from '../components/Skeleton'
import { Tooltip } from '../ui/Tooltip'
import styles from './ProviderChain.module.css'

/**
 * A ordem real de tentativa, atravessando provedores.
 *
 * Vem resolvida do servidor, pelo mesmo código que a execução usa. A tela não
 * pode recalcular a ordem por conta própria: duas implementações da mesma
 * regra divergem, e aí a interface passa a mentir sobre o comportamento real.
 */
export function ProviderChain() {
  const chain = useQuery({ queryKey: ['chain'], queryFn: () => api<Chain>('/v1/providers/chain') })

  if (chain.isPending) {
    return (
      <div className={styles.panel}>
        <Skeleton width={220} height={14} />
      </div>
    )
  }
  if (!chain.data) return null

  const { steps, usable_steps: usable } = chain.data
  const blocked = steps.length - usable

  return (
    <div className={styles.panel}>
      <div className={styles.head}>
        <div>
          <h2 className={styles.heading}>Cadeia de fallback</h2>
          <p className={styles.sub}>
            Prioridade do provedor, depois posição do modelo. Se um falha, o próximo
            recebe a chamada.
          </p>
        </div>
        <span className={styles.count}>
          {usable} de {steps.length} utilizáveis
        </span>
      </div>

      {steps.length === 0 ? (
        <p className={styles.empty}>
          Nenhum modelo na cadeia ainda. Expanda um provedor abaixo e escolha os modelos na
          ordem em que devem ser chamados.
        </p>
      ) : (
        <ol className={styles.flow}>
          {steps.map((step, index) => (
            <li className={styles.node} key={step.model_id}>
              {index > 0 ? (
                <svg className={styles.arrow} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4">
                  <path d="M5 12h12m-5-5 5 5-5 5" />
                </svg>
              ) : null}
              <Tooltip
                content={
                  step.blocked_reason ??
                  `${step.provider_slug} · prioridade ${step.provider_priority} · posição ${step.fallback_order}`
                }
              >
                <span
                  className={[
                    styles.card,
                    index === 0 && step.usable ? styles.first : '',
                    step.usable ? '' : styles.blocked,
                  ]
                    .filter(Boolean)
                    .join(' ')}
                >
                  <span className={[styles.rank, index === 0 && step.usable ? styles.rankFirst : ''].join(' ')}>
                    {step.position}
                  </span>
                  <span>
                    <span className={styles.ref}>{step.model_ref.split('/').pop()}</span>
                    <br />
                    <span className={styles.owner}>{step.provider_slug}</span>
                  </span>
                </span>
              </Tooltip>
            </li>
          ))}
        </ol>
      )}

      {blocked > 0 ? (
        <p className={styles.warning}>
          <span aria-hidden>⚠</span>
          <span>
            {blocked} passo(s) seriam <strong>pulados</strong> na execução — normalmente
            por chave de API ausente ou provedor desativado. A rede de segurança real é
            menor do que a lista sugere.
          </span>
        </p>
      ) : null}
    </div>
  )
}
