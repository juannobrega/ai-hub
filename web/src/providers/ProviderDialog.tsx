import * as Dialog from '@radix-ui/react-dialog'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, api, errorMessage } from '../api/client'
import type { Provider, ProviderKind } from '../api/types'
import { Button } from '../components/Button'
import { Field, Labeled } from '../components/Field'
import { useToast } from '../components/useToast'
import { Select } from '../ui/Select'
import dialog from '../ui/Dialog.module.css'
import { ProviderMark } from './icons'
import { KINDS, kindSpec, PROVIDER_TINT } from './kinds'
import styles from './ProviderDialog.module.css'

interface Props {
  /** Ausente: cadastro. Presente: edição daquele provedor. */
  provider?: Provider
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function ProviderDialog({ provider, open, onOpenChange }: Props) {
  const qc = useQueryClient()
  const toast = useToast()
  const editing = provider !== undefined

  const [kind, setKind] = useState<ProviderKind>(provider?.kind ?? 'anthropic')
  const [slug, setSlug] = useState('')
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [reveal, setReveal] = useState(false)

  // Reabrir recomeça do estado do provedor, não do que ficou da última vez.
  useEffect(() => {
    if (!open) return
    const start = provider?.kind ?? 'anthropic'
    const spec = kindSpec(start)
    setKind(start)
    setSlug(provider?.slug ?? spec.suggestedSlug)
    setName(provider?.display_name ?? spec.suggestedName)
    setBaseUrl(provider?.base_url ?? '')
    setApiKey('')
    setReveal(false)
  }, [open, provider])

  const spec = kindSpec(kind)

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      editing
        ? api<Provider>(`/v1/providers/${provider.slug}`, { method: 'PATCH', json: body })
        : api<Provider>('/v1/providers', { method: 'POST', json: body }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ['providers'] })
      void qc.invalidateQueries({ queryKey: ['credentials'] })
      void qc.invalidateQueries({ queryKey: ['chain'] })
      toast.show(editing ? `${r.display_name} atualizado.` : `${r.display_name} cadastrado.`, 'success')
      onOpenChange(false)
    },
    onError: (e) => toast.show(errorMessage(e, 'Falha ao salvar o provedor.'), 'error'),
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    const common = {
      display_name: name.trim(),
      base_url: baseUrl.trim() || null,
      ...(apiKey ? { api_key: apiKey } : {}),
    }
    save.mutate(editing ? common : { ...common, slug: slug.trim(), kind })
  }

  const problem = save.error instanceof ApiError ? save.error : null

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={dialog.overlay} />
        <Dialog.Content className={dialog.content} style={{ maxWidth: 540 }}>
          <Dialog.Title className={dialog.title}>
            {editing ? `Editar ${provider.display_name}` : 'Novo provedor'}
          </Dialog.Title>
          <Dialog.Description className={dialog.description}>
            {editing
              ? 'O tipo não muda depois de cadastrado — ele define o formato da API e das credenciais.'
              : 'Tudo é configurado aqui. Nenhuma variável de ambiente é necessária.'}
          </Dialog.Description>

          <form onSubmit={onSubmit}>
            {editing ? (
              <div className={styles.current}>
                <span className={styles.glyph} style={{ ['--tint' as string]: PROVIDER_TINT[kind] }}>
                  <ProviderMark kind={kind} width={15} height={15} />
                </span>
                {kindSpec(kind).label}
                <span className={styles.lock}>tipo fixo</span>
              </div>
            ) : (
              <Labeled label="Tipo" htmlFor="provider-kind" required help={spec.hint}>
                <Select
                  id="provider-kind"
                  aria-label="Tipo de provedor"
                  value={kind}
                  onValueChange={(value) => {
                    const next = value as ProviderKind
                    const previous = kindSpec(kind)
                    const nextSpec = kindSpec(next)
                    setKind(next)
                    // Trocar de tipo só renomeia enquanto o texto ainda é o que
                    // nós sugerimos — nunca sobrescreve o que a pessoa digitou.
                    if (!name.trim() || name === previous.suggestedName) setName(nextSpec.suggestedName)
                    if (!slug.trim() || slug === previous.suggestedSlug) setSlug(nextSpec.suggestedSlug)
                    if (!nextSpec.baseUrlRequired) setBaseUrl('')
                  }}
                  options={KINDS.map((k) => ({
                    value: k.kind,
                    label: (
                      <span className={styles.option}>
                        <span className={styles.glyph} style={{ ['--tint' as string]: PROVIDER_TINT[k.kind] }}>
                          <ProviderMark kind={k.kind} width={14} height={14} />
                        </span>
                        {k.label}
                      </span>
                    ),
                  }))}
                />
              </Labeled>
            )}

            {editing ? null : (
              <Field
                label="Identificador"
                mono
                required
                pattern="[a-z0-9]+(-[a-z0-9]+)*"
                placeholder="meu-gateway"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                error={problem?.fieldError('slug')}
                help="Usado em URLs e na API. Minúsculas e hífens, e não muda depois."
              />
            )}

            <Field
              label="Nome"
              required
              placeholder={spec.suggestedName || 'Gateway interno'}
              value={name}
              onChange={(e) => setName(e.target.value)}
              error={problem?.fieldError('display_name')}
              help="Como este provedor aparece na cadeia. Útil quando há duas contas do mesmo tipo."
            />

            <Field
              label="URL base"
              mono
              required={spec.baseUrlRequired}
              placeholder={spec.baseUrlRequired ? 'https://llm.interno/v1' : 'padrão do provedor'}
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              error={problem?.fieldError('base_url')}
              help={spec.baseUrlHint}
            />

            <Field
              label="Chave de API"
              mono
              type={reveal ? 'text' : 'password'}
              autoComplete="off"
              placeholder={provider?.credential_hint ? '•••••••• (uma chave já está salva)' : 'cole a chave'}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              trailing={
                <Button type="button" size="md" iconOnly aria-label={reveal ? 'Ocultar' : 'Mostrar'} onClick={() => setReveal((v) => !v)}>
                  {reveal ? '🙈' : '👁'}
                </Button>
              }
              help={
                provider?.credential_hint
                  ? `Em branco mantém a chave atual (${provider.credential_hint}).`
                  : `${spec.keyHint} É cifrada antes de ser gravada e nunca mais exibida.`
              }
            />

            {problem && !problem.problem.errors?.length ? (
              <p role="alert" style={{ color: 'var(--error)', fontSize: 'var(--text-sm)' }}>
                {problem.problem.detail}
              </p>
            ) : null}

            <div className={dialog.actions}>
              <Dialog.Close asChild>
                <Button type="button">Cancelar</Button>
              </Dialog.Close>
              <Button type="submit" variant="primary" loading={save.isPending} disabled={!name.trim()}>
                {editing ? 'Salvar' : 'Cadastrar'}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
