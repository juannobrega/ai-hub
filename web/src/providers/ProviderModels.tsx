import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { api, errorMessage } from '../api/client'
import type { Model, Page, Provider } from '../api/types'
import { Button } from '../components/Button'
import { pricePerMtok, tokens } from '../components/format'
import { useToast } from '../components/useToast'
import { Combobox, type ComboboxOption } from '../ui/Combobox'
import { Tooltip } from '../ui/Tooltip'
import { kindSpec } from './kinds'
import styles from './ProviderModels.module.css'

/**
 * Cadeia de chamada do provedor.
 *
 * A ordem da lista **é** a ordem de tentativa: o primeiro recebe a chamada, e
 * cada seguinte só entra se o anterior falhar. Esgotada a lista, a execução
 * passa ao próximo provedor por prioridade.
 *
 * A edição é local até o "Salvar": reordenar dispara requisição a cada clique
 * seria lento de usar e deixaria estados intermediários inconsistentes no
 * banco — uma cadeia com dois modelos na mesma posição, por exemplo.
 */
export function ProviderModels({ provider }: { provider: Provider }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [chain, setChain] = useState<Model[]>([])
  const [dirty, setDirty] = useState(false)

  const models = useQuery({
    queryKey: ['models', provider.slug],
    queryFn: () => api<Page<Model>>(`/v1/models?provider=${provider.slug}&limit=500`),
  })

  const all = useMemo(() => models.data?.data ?? [], [models.data])

  useEffect(() => {
    setChain(
      all
        .filter((m) => m.fallback_order !== null)
        .sort((a, b) => (a.fallback_order ?? 0) - (b.fallback_order ?? 0)),
    )
    setDirty(false)
  }, [all])

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ['models'] })
    void qc.invalidateQueries({ queryKey: ['providers'] })
    void qc.invalidateQueries({ queryKey: ['chain'] })
  }

  const save = useMutation({
    mutationFn: () =>
      api<Page<Model>>(`/v1/providers/${provider.slug}/fallback-chain`, {
        method: 'PUT',
        json: { model_ids: chain.map((m) => m.id) },
      }),
    onSuccess: () => {
      toast.show(`Cadeia de ${provider.display_name} salva.`, 'success')
      setDirty(false)
      invalidate()
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao salvar a cadeia.'), 'error'),
  })

  const sync = useMutation({
    mutationFn: () =>
      api<{ created: number; total_in_catalog: number; detail: string }>(
        `/v1/providers/${provider.slug}/sync-models`,
        { method: 'POST' },
      ),
    onSuccess: (r) => {
      toast.show(`${r.created} modelo(s) novo(s) de ${r.total_in_catalog}. ${r.detail}`, 'success')
      invalidate()
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao sincronizar.'), 'error'),
  })

  function move(from: number, to: number) {
    if (to < 0 || to >= chain.length) return
    const next = [...chain]
    const [moved] = next.splice(from, 1)
    if (moved) next.splice(to, 0, moved)
    setChain(next)
    setDirty(true)
  }

  const inChain = new Set(chain.map((m) => m.id))
  const options: ComboboxOption[] = all
    .filter((m) => !inChain.has(m.id))
    .map((m) => ({
      value: m.id,
      label: m.model_ref,
      hint: m.price_in_per_mtok !== null ? pricePerMtok(m.price_in_per_mtok) : undefined,
    }))

  const spec = kindSpec(provider.kind)

  return (
    <div className={styles.panel}>
      <div className={styles.bar}>
        <div>
          <h3 className={styles.heading}>Cadeia de chamada</h3>
          <p className={styles.sub}>
            O primeiro recebe a chamada; cada seguinte entra se o anterior falhar. Esgotada
            a lista, a execução passa ao próximo provedor por prioridade.
          </p>
        </div>
        <div className={styles.pick}>
          <Combobox
            aria-label={`Adicionar modelo à cadeia de ${provider.display_name}`}
            options={options}
            onSelect={(id) => {
              const model = all.find((m) => m.id === id)
              if (!model) return
              setChain((prev) => [...prev, model])
              setDirty(true)
            }}
            placeholder={all.length === 0 ? 'catálogo vazio' : 'adicionar modelo'}
            searchPlaceholder="buscar no catálogo"
            loading={models.isPending}
            disabled={all.length === 0}
            emptyLabel={
              options.length === 0
                ? 'Todos os modelos do catálogo já estão na cadeia.'
                : 'Nenhum modelo com esse nome.'
            }
          />
          <Button size="sm" variant="ghost" loading={sync.isPending} onClick={() => sync.mutate()}>
            Sincronizar catálogo
          </Button>
        </div>
      </div>

      {chain.length === 0 ? (
        <p className={styles.empty}>
          Nenhum modelo na cadeia. Sem pelo menos um, este provedor não participa do
          fallback automático e não pode ser ativado.
          {spec.catalog === 'needs-key' && !provider.credential_hint
            ? ' Salve a chave de API para o catálogo ficar disponível.'
            : ''}
        </p>
      ) : (
        <ol className={styles.chain}>
          {chain.map((model, index) => (
            <li className={styles.item} key={model.id}>
              <span className={[styles.rank, index === 0 ? styles.rankFirst : ''].join(' ')}>
                {index + 1}
              </span>
              <span className={styles.info}>
                <span className={styles.ref} title={model.model_ref}>
                  {model.model_ref}
                </span>
                <span className={styles.facts}>
                  <span>{tokens(model.context_window)} ctx</span>
                  <span>
                    {pricePerMtok(model.price_in_per_mtok)} entrada ·{' '}
                    {pricePerMtok(model.price_out_per_mtok)} saída
                  </span>
                  <span className={styles.caps}>
                    {model.supports_tools ? <Tooltip content="Suporta ferramentas"><span>⚒</span></Tooltip> : null}
                    {model.supports_vision ? <Tooltip content="Suporta visão"><span>◉</span></Tooltip> : null}
                  </span>
                </span>
              </span>
              <span className={styles.controls}>
                <button
                  className={styles.iconBtn}
                  onClick={() => move(index, index - 1)}
                  disabled={index === 0}
                  aria-label={`Mover ${model.model_ref} para a posição ${index}`}
                >
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                    <path d="m6 15 6-6 6 6" />
                  </svg>
                </button>
                <button
                  className={styles.iconBtn}
                  onClick={() => move(index, index + 1)}
                  disabled={index === chain.length - 1}
                  aria-label={`Mover ${model.model_ref} para a posição ${index + 2}`}
                >
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                    <path d="m6 9 6 6 6-6" />
                  </svg>
                </button>
                <button
                  className={[styles.iconBtn, styles.removeBtn].join(' ')}
                  onClick={() => {
                    setChain((prev) => prev.filter((m) => m.id !== model.id))
                    setDirty(true)
                  }}
                  aria-label={`Tirar ${model.model_ref} da cadeia`}
                >
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6">
                    <path d="M18 6 6 18M6 6l12 12" />
                  </svg>
                </button>
              </span>
            </li>
          ))}
        </ol>
      )}

      {dirty ? (
        <div className={styles.dirty}>
          <span>Cadeia alterada e ainda não salva.</span>
          <Button size="sm" variant="primary" loading={save.isPending} onClick={() => save.mutate()}>
            Salvar cadeia
          </Button>
        </div>
      ) : null}
    </div>
  )
}
