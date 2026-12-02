import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError, api, errorMessage } from '../api/client'
import type { Page, Team } from '../api/types'
import { Button } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { Field } from '../components/Field'
import { TableSkeleton } from '../components/Skeleton'
import { useToast } from '../components/useToast'
import { TeamIcon } from '../layout/icons'
import { SectionPage } from '../layout/SectionPage'

function slugify(value: string): string {
  return value
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

export function TeamsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')

  const teams = useQuery({ queryKey: ['teams'], queryFn: () => api<Page<Team>>('/v1/teams') })

  const create = useMutation({
    mutationFn: () =>
      api<Team>('/v1/teams', {
        method: 'POST',
        json: { slug: slugify(name), name, description: description || undefined },
      }),
    onSuccess: (team) => {
      toast.show(`Time ${team.name} criado.`, 'success')
      setCreating(false)
      setName('')
      setDescription('')
      void qc.invalidateQueries({ queryKey: ['teams'] })
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao criar o time.'), 'error'),
  })

  const problem = create.error instanceof ApiError ? create.error : null
  const rows = teams.data?.data ?? []

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    create.mutate()
  }

  return (
    <SectionPage
      title="Times"
      description="Toda entidade do catálogo pertence a um time. É daqui que sai a propriedade de agentes, bases e rotinas."
      actions={
        <Button variant="primary" onClick={() => setCreating((v) => !v)}>
          Novo time
        </Button>
      }
    >
      {creating ? (
        <form className="panel" style={{ padding: 'var(--space-5)' }} onSubmit={onSubmit}>
          <Field
            label="Nome"
            required
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            error={problem?.fieldError('name')}
            help={
              <>
                Identificador: <code className="mono">{slugify(name) || '—'}</code>
              </>
            }
          />
          <Field
            label="Descrição"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
            <Button type="submit" variant="primary" loading={create.isPending} disabled={slugify(name).length < 2}>
              Criar time
            </Button>
            <Button type="button" variant="ghost" onClick={() => setCreating(false)}>
              Cancelar
            </Button>
          </div>
        </form>
      ) : null}

      <div className="panel">
        {teams.isPending ? (
          <TableSkeleton rows={3} cols={3} />
        ) : teams.isError ? (
          <ErrorState error={teams.error} onRetry={() => void teams.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<TeamIcon width={28} height={28} />}
            title="Nenhum time ainda"
            description="Times definem quem é dono de cada agente, base e rotina. Crie o primeiro para começar a atribuir propriedade."
            action={
              <Button variant="primary" onClick={() => setCreating(true)}>
                Criar time
              </Button>
            }
          />
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Nome</th>
                <th>Identificador</th>
                <th className="num">Membros</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((team) => (
                <tr key={team.id}>
                  <td>
                    <span style={{ fontWeight: 500 }}>{team.name}</span>
                    {team.description ? (
                      <div className="muted" style={{ fontSize: 'var(--text-sm)' }}>
                        {team.description}
                      </div>
                    ) : null}
                  </td>
                  <td className="mono muted">{team.slug}</td>
                  <td className="num">{team.member_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </SectionPage>
  )
}
