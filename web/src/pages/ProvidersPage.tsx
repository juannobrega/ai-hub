import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { api, errorMessage } from '../api/client'
import type { Chain, Page, Provider } from '../api/types'
import { Button } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { TableSkeleton } from '../components/Skeleton'
import { useToast } from '../components/useToast'
import { ProviderIcon } from '../layout/icons'
import { SectionPage } from '../layout/SectionPage'
import { byPriority, chainPositions, moved, prioritiesFor } from '../providers/chain'
import { ProviderChain } from '../providers/ProviderChain'
import { ProviderDialog } from '../providers/ProviderDialog'
import { ProviderRow } from '../providers/ProviderRow'
import styles from './ProvidersPage.module.css'

export function ProvidersPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const [dialog, setDialog] = useState<{ open: boolean; provider?: Provider }>({ open: false })

  const providers = useQuery({
    queryKey: ['providers'],
    queryFn: () => api<Page<Provider>>('/v1/providers'),
  })
  const chain = useQuery({ queryKey: ['chain'], queryFn: () => api<Chain>('/v1/providers/chain') })

  const ordered = useMemo(() => byPriority(providers.data?.data ?? []), [providers.data])

  /** Modelos de cada provedor na cadeia, em ordem — para a coluna de resumo. */
  const chainByProvider = useMemo(() => {
    const map = new Map<string, string[]>()
    for (const step of chain.data?.steps ?? []) {
      const list = map.get(step.provider_slug) ?? []
      list.push(step.model_ref)
      map.set(step.provider_slug, list)
    }
    return map
  }, [chain.data])

  const reorder = useMutation({
    mutationFn: async (next: Provider[]) => {
      // Sequencial de propósito: o servidor valida um por um, e em paralelo
      // uma falha no meio deixaria metade da ordem aplicada sem aviso.
      for (const { slug, priority } of prioritiesFor(next)) {
        await api(`/v1/providers/${slug}`, { method: 'PATCH', json: { priority } })
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['providers'] })
      void qc.invalidateQueries({ queryKey: ['chain'] })
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao reordenar.'), 'error'),
  })

  function move(index: number, direction: -1 | 1) {
    const next = moved(ordered, index, direction)
    if (next !== ordered) reorder.mutate(next)
  }

  const positions = chainPositions(ordered)

  return (
    <SectionPage
      title="Provedores"
      description="Configurados uma vez aqui, ficam disponíveis para todos os agentes do workspace. A ordem desta lista é a ordem de tentativa: se um falha, o próximo recebe a chamada."
      actions={
        <Button variant="primary" onClick={() => setDialog({ open: true })}>
          Novo provedor
        </Button>
      }
      meta={
        ordered.length > 0 ? (
          <span className={styles.legend}>
            <span>{ordered.length} provedor(es)</span>
            <span>{chain.data?.usable_steps ?? 0} modelo(s) prontos na cadeia</span>
          </span>
        ) : null
      }
    >
      {ordered.length > 0 ? <ProviderChain /> : null}

      <div className="panel">
        {providers.isPending ? (
          <TableSkeleton rows={3} cols={5} />
        ) : providers.isError ? (
          <ErrorState error={providers.error} onRetry={() => void providers.refetch()} />
        ) : ordered.length === 0 ? (
          <EmptyState
            icon={<ProviderIcon width={28} height={28} />}
            title="Nenhum provedor configurado"
            description="Um provedor é a porta de entrada para os modelos de IA. Cadastre o primeiro, escolha os modelos na ordem em que devem ser chamados, e todos os agentes do workspace passam a poder usá-los."
            action={
              <Button variant="primary" onClick={() => setDialog({ open: true })}>
                Cadastrar provedor
              </Button>
            }
          />
        ) : (
          <table className={['table', styles.table].join(' ')}>
            <thead>
              <tr>
                <th>Ordem</th>
                <th>Provedor</th>
                <th>Cadeia de chamada</th>
                <th>Chave</th>
                <th>Conexão</th>
                <th className="right">Ativo</th>
              </tr>
            </thead>
            <tbody>
              {ordered.map((provider, index) => (
                <ProviderRow
                  key={provider.id}
                  provider={provider}
                  index={positions.get(provider.id) ?? -1}
                  position={index}
                  total={ordered.length}
                  chainPreview={chainByProvider.get(provider.slug) ?? []}
                  onEdit={() => setDialog({ open: true, provider })}
                  onMove={(direction) => move(index, direction)}
                />
              ))}
            </tbody>
          </table>
        )}
      </div>

      <ProviderDialog
        key={dialog.provider?.id ?? 'novo'}
        provider={dialog.provider}
        open={dialog.open}
        onOpenChange={(open) => setDialog((prev) => ({ ...prev, open }))}
      />
    </SectionPage>
  )
}
