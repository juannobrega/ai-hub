import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, errorMessage } from '../api/client'
import type { Credential, Page } from '../api/types'
import { Badge } from '../components/StatusBadge'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { TableSkeleton } from '../components/Skeleton'
import { relative } from '../components/format'
import { useToast } from '../components/useToast'
import { CredentialIcon } from '../layout/icons'
import { SectionPage } from '../layout/SectionPage'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { Menu } from '../ui/Menu'
import { Tooltip } from '../ui/Tooltip'

export function CredentialsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const [removing, setRemoving] = useState<Credential | null>(null)

  const credentials = useQuery({
    queryKey: ['credentials'],
    queryFn: () => api<Page<Credential>>('/v1/credentials'),
  })

  const remove = useMutation({
    mutationFn: (id: string) => api(`/v1/credentials/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      toast.show('Credencial removida.', 'success')
      setRemoving(null)
      void qc.invalidateQueries({ queryKey: ['credentials'] })
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao remover.'), 'error'),
  })

  const rows = credentials.data?.data ?? []

  return (
    <SectionPage
      title="Credenciais"
      description="Segredos usados pelo Hub. Quem é criada junto com um provedor fica cifrada no banco; as demais podem apenas referenciar um cofre externo. Nenhuma tela exibe o valor, e a API nunca o retorna."
    >
      <div className="panel">
        {credentials.isPending ? (
          <TableSkeleton rows={3} cols={5} />
        ) : credentials.isError ? (
          <ErrorState error={credentials.error} onRetry={() => void credentials.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<CredentialIcon width={28} height={28} />}
            title="Nenhuma credencial"
            description="Credenciais são criadas automaticamente quando você cadastra um provedor com chave de API. Esta tela existe para auditá-las e para registrar segredos que vivem num cofre externo."
          />
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Identificador</th>
                <th>Origem</th>
                <th>Valor</th>
                <th>Resolve</th>
                <th>Em uso</th>
                <th>Último uso</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <td>
                    <span style={{ fontWeight: 500 }}>{c.slug}</span>
                    <div className="muted" style={{ fontSize: 'var(--text-sm)' }}>
                      {c.name}
                    </div>
                  </td>
                  <td className="muted">
                    {c.backend === 'db' ? (
                      'cifrada no banco'
                    ) : (
                      <span className="mono">
                        {c.backend}:{c.ref}
                      </span>
                    )}
                  </td>
                  <td className="mono muted">{c.hint ?? '—'}</td>
                  <td>
                    <Tooltip content={c.resolve_error ?? 'O valor pode ser lido agora.'}>
                      <span>
                        <Badge
                          tone={c.resolvable ? 'ok' : 'error'}
                          label={c.resolvable ? 'resolve' : 'não resolve'}
                        />
                      </span>
                    </Tooltip>
                  </td>
                  <td className="muted">
                    {c.used_by_providers > 0 ? `${c.used_by_providers} provedor(es)` : '—'}
                  </td>
                  <td className="muted">{relative(c.last_used_at)}</td>
                  <td className="right">
                    <Menu
                      label={`Ações de ${c.slug}`}
                      actions={[
                        {
                          label: 'Remover',
                          onSelect: () => setRemoving(c),
                          disabled: c.used_by_providers > 0,
                          hint: 'Está em uso por um provedor. Troque a credencial dele antes.',
                          danger: true,
                        },
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={`Remover ${removing?.slug}?`}
        description="O segredo é apagado e não há como recuperá-lo. Se ainda for necessário, será preciso cadastrá-lo de novo."
        confirmLabel="Remover"
        danger
        loading={remove.isPending}
        onConfirm={() => removing && remove.mutate(removing.id)}
      />
    </SectionPage>
  )
}
