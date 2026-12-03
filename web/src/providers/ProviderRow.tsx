import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, api, errorMessage } from '../api/client'
import type { Provider } from '../api/types'
import { Badge } from '../components/StatusBadge'
import { dateTime, plural, relative } from '../components/format'
import { useToast } from '../components/useToast'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { Menu } from '../ui/Menu'
import { Switch } from '../ui/Switch'
import { Tooltip } from '../ui/Tooltip'
import { blockedReason } from './chain'
import { ProviderMark } from './icons'
import { PROVIDER_TINT } from './kinds'
import { ProviderModels } from './ProviderModels'
import styles from './ProviderRow.module.css'

interface Props {
  provider: Provider
  /** Posição na cadeia, contando só os que entram nela. -1 quando está fora. */
  index: number
  /** Posição na lista inteira, que é o que as setas movem. */
  position: number
  total: number
  chainPreview: string[]
  onEdit: () => void
  onMove: (direction: -1 | 1) => void
}

export function ProviderRow({
  provider: p,
  index,
  position,
  total,
  chainPreview,
  onEdit,
  onMove,
}: Props) {
  const qc = useQueryClient()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [conflict, setConflict] = useState<string | null>(null)

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ['providers'] })
    void qc.invalidateQueries({ queryKey: ['chain'] })
  }

  const toggle = useMutation({
    mutationFn: (enabled: boolean) =>
      api<Provider>(`/v1/providers/${p.slug}`, { method: 'PATCH', json: { enabled } }),
    onSuccess: (r) => {
      toast.show(r.enabled ? `${r.display_name} entrou na cadeia.` : `${r.display_name} saiu da cadeia.`, 'success')
      invalidate()
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao mudar o estado.'), 'error'),
  })

  /** Remove o provedor. Arquiva, não apaga: runs e spans antigos apontam
   *  para os modelos dele, e um histórico de custo sem referência de modelo
   *  deixa de responder "quanto gastamos com quem". */
  const remove = useMutation({
    mutationFn: (force: boolean) =>
      api<void>(`/v1/providers/${p.slug}${force ? '?force=true' : ''}`, { method: 'DELETE' }),
    onSuccess: () => {
      toast.show(`${p.display_name} removido.`, 'success')
      void qc.invalidateQueries({ queryKey: ['providers'] })
      void qc.invalidateQueries({ queryKey: ['chain'] })
      setRemoving(false)
    },
    onError: (erro) => {
      // 409 aqui é informação, não falha: o servidor está dizendo quais
      // agentes dependem deste provedor antes de deixar remover.
      if (erro instanceof ApiError && erro.status === 409) {
        setConflict(erro.problem.detail)
        return
      }
      toast.show(errorMessage(erro, 'Não foi possível remover.'), 'error')
    },
  })

  const test = useMutation({
    mutationFn: () => api<{ status: string; detail: string }>(`/v1/providers/${p.slug}/health-check`, { method: 'POST' }),
    onSuccess: (r) => {
      toast.show(
        r.status === 'ok' ? `${p.display_name}: ${r.detail}` : r.detail,
        r.status === 'ok' ? 'success' : 'error',
      )
      invalidate()
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao testar.'), 'error'),
  })

  const sync = useMutation({
    mutationFn: () =>
      api<{ created: number; updated: number; detail: string }>(`/v1/providers/${p.slug}/sync-models`, { method: 'POST' }),
    onSuccess: (r) => {
      toast.show(`${r.created} modelo(s) novo(s), ${r.updated} atualizado(s). ${r.detail}`, 'success')
      void qc.invalidateQueries({ queryKey: ['models'] })
      invalidate()
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao sincronizar o catálogo.'), 'error'),
  })

  const blocked = blockedReason(p)

  const status =
    p.health_status === 'ok'
      ? { tone: 'ok' as const, label: 'ok', title: p.health_detail ?? 'Conexão verificada.' }
      : p.health_status === null
        ? { tone: 'neutral' as const, label: 'nunca testada', title: 'Nenhum teste de conexão até agora.' }
        : { tone: 'error' as const, label: 'falhou', title: p.health_detail ?? 'O último teste falhou.' }

  return (
    <>
      <tr>
        <td className={styles.order}>
          <span className={styles.arrows}>
            <button
              className={styles.arrow}
              onClick={() => onMove(-1)}
              disabled={position === 0}
              aria-label={`Subir ${p.display_name} na ordem de tentativa`}
            >
              <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2">
                <path d="m6 15 6-6 6 6" />
              </svg>
            </button>
            <button
              className={styles.arrow}
              onClick={() => onMove(1)}
              disabled={position === total - 1}
              aria-label={`Descer ${p.display_name} na ordem de tentativa`}
            >
              <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2">
                <path d="m6 9 6 6 6-6" />
              </svg>
            </button>
          </span>
          {index === 0 ? (
            <Tooltip content="Primeiro da cadeia: é quem recebe a chamada.">
              <span className={[styles.position, styles.primary].join(' ')}>1º</span>
            </Tooltip>
          ) : index > 0 ? (
            <Tooltip content={`Entra se os ${index} anteriores falharem.`}>
              <span className={styles.position}>{index + 1}º</span>
            </Tooltip>
          ) : (
            <Tooltip content={blocked ?? 'Desativado: fora da cadeia.'}>
              <span className={[styles.position, styles.out].join(' ')}>—</span>
            </Tooltip>
          )}
        </td>

        <td>
          <span className={styles.name}>
            <button
              className={styles.expand}
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              aria-label={`${open ? 'Esconder' : 'Ver'} os modelos de ${p.display_name}`}
            >
              <svg
                className={[styles.chevron, open ? styles.chevronOpen : ''].join(' ')}
                width="11"
                height="11"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="3"
              >
                <path d="m9 6 6 6-6 6" />
              </svg>
            </button>
            <span className={styles.tile} style={{ ['--tint' as string]: PROVIDER_TINT[p.kind] }}>
              <ProviderMark kind={p.kind} />
            </span>
            <span>
              <span className={styles.title}>{p.display_name}</span>
              <div className={styles.sub}>
                <span className="mono">{p.slug}</span>
                {p.base_url ? ` · ${new URL(p.base_url).host}` : ''}
              </div>
            </span>
          </span>
        </td>

        <td>
          {chainPreview.length > 0 ? (
            <span className={styles.chain}>
              {chainPreview.map((ref, i) => (
                <span className={styles.step} key={ref} title={ref}>
                  <span className={styles.stepIndex}>{i + 1}</span>
                  <span className={styles.stepLabel}>{ref.split('/').pop()}</span>
                </span>
              ))}
            </span>
          ) : (
            <span className={styles.none}>nenhum modelo na cadeia</span>
          )}
          <div className={styles.sub}>
            {plural(p.model_count, 'modelo no catálogo', 'modelos no catálogo')}
          </div>
        </td>

        <td>
          {p.credential_hint ? (
            <span className="mono muted">{p.credential_hint}</span>
          ) : (
            <span className={styles.none}>sem chave</span>
          )}
          <div className={styles.sub}>
            {p.credential_backend === 'db' ? 'cifrada no banco' : (p.credential_backend ?? '—')}
          </div>
        </td>

        <td>
          <Tooltip content={status.title}>
            <span>
              <Badge tone={status.tone} label={status.label} />
            </span>
          </Tooltip>
          {p.health_checked_at ? (
            <div className={styles.sub} title={dateTime(p.health_checked_at)}>
              {relative(p.health_checked_at)}
            </div>
          ) : null}
          {p.health_status === 'down' && p.health_detail ? (
            <div className={styles.problem}>{p.health_detail}</div>
          ) : null}
        </td>

        <td>
          <div className={styles.actions}>
            <Tooltip content={blocked ?? (p.enabled ? 'Na cadeia de fallback.' : 'Fora da cadeia.')}>
              <span>
                <Switch
                  aria-label={`Ativar ${p.display_name}`}
                  checked={p.enabled}
                  disabled={Boolean(blocked) && !p.enabled}
                  onCheckedChange={(v) => toggle.mutate(v)}
                />
              </span>
            </Tooltip>
            <Menu
              label={`Ações de ${p.display_name}`}
              actions={[
                { label: open ? 'Esconder modelos' : 'Modelos e cadeia', onSelect: () => setOpen((v) => !v) },
                {
                  label: test.isPending ? 'Testando…' : 'Testar conexão',
                  onSelect: () => test.mutate(),
                  disabled: !p.credential_hint || test.isPending,
                  hint: 'Configure a chave de API antes de testar.',
                },
                {
                  label: sync.isPending ? 'Sincronizando…' : 'Sincronizar catálogo',
                  onSelect: () => sync.mutate(),
                  disabled: sync.isPending,
                },
                { label: 'Editar provedor', onSelect: onEdit },
                {
                  label: 'Desativar',
                  onSelect: () => setConfirming(true),
                  disabled: !p.enabled,
                  hint: 'Já está fora da cadeia.',
                  danger: true,
                  separatorBefore: true,
                },
                {
                  label: 'Remover provedor',
                  onSelect: () => {
                    setConflict(null)
                    setRemoving(true)
                  },
                  danger: true,
                },
              ]}
            />
          </div>
        </td>
      </tr>

      {open ? (
        <tr className={styles.detail}>
          <td colSpan={6}>
            <ProviderModels provider={p} />
          </td>
        </tr>
      ) : null}

      <ConfirmDialog
        open={removing}
        onOpenChange={(aberto) => {
          setRemoving(aberto)
          if (!aberto) setConflict(null)
        }}
        title={`Remover ${p.display_name}?`}
        description={
          conflict ? (
            <>
              <strong>Há agentes publicados usando este provedor.</strong> {conflict}
            </>
          ) : (
            <>
              O provedor sai do catálogo e os <strong>{p.chain_length}</strong> modelo(s) dele
              saem da cadeia. O histórico de execuções e custo é preservado — por isso o
              provedor é arquivado, não apagado. Para voltar a usá-lo, cadastre de novo.
            </>
          )
        }
        confirmLabel={conflict ? 'Remover assim mesmo' : 'Remover'}
        confirmWord={p.slug}
        danger
        loading={remove.isPending}
        onConfirm={() => remove.mutate(conflict !== null)}
      />

      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Desativar ${p.display_name}?`}
        description={
          <>
            Os <strong>{p.chain_length}</strong> modelo(s) deste provedor saem da cadeia de
            fallback. Nada é apagado: a configuração permanece e reativar devolve tudo ao
            lugar.
          </>
        }
        confirmLabel="Desativar"
        confirmWord={p.slug}
        danger
        loading={toggle.isPending}
        onConfirm={() => {
          toggle.mutate(false)
          setConfirming(false)
        }}
      />
    </>
  )
}
