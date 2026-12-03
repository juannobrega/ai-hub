import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, api, errorMessage } from '../api/client'
import { lista, numero, objeto, streamSSE, texto } from '../api/sse'
import type { Agent, AgentTimeline, OpenQuestion, Pipeline, SimilarAgent } from '../api/types'
import { BlueprintView } from '../agents/BlueprintView'
import { PipelineProgress } from '../agents/PipelineProgress'
import { PipelineQuestions } from '../agents/PipelineQuestions'
import { EvolveTarget, SimilarAgents } from '../agents/SimilarAgents'
import { initialSteps } from '../agents/steps'
import { Button } from '../components/Button'
import { Field } from '../components/Field'
import { usd } from '../components/format'
import { useToast } from '../components/useToast'
import { SectionPage } from '../layout/SectionPage'
import styles from './CreateAgentPage.module.css'

const EXEMPLOS = [
  'Um agente que ajude a planejar viagens corporativas, respeitando o limite de diária e calculando o custo total.',
  'Um agente que classifique chamados de suporte por urgência e área responsável.',
  'Um agente que resuma reuniões em tópicos de decisão e próximos passos.',
]

/**
 * Criação de agente por descrição.
 *
 * Uma tela só, em três momentos: você descreve, acompanha as nove etapas, e
 * revisa o que foi decidido. A complexidade técnica fica no pipeline — quem
 * cria interage com conceitos de negócio, não com parâmetros de inferência.
 */
export function CreateAgentPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const [params] = useSearchParams()
  const [descricao, setDescricao] = useState('')
  const [teto, setTeto] = useState(1)
  const [pipeline, setPipeline] = useState<Pipeline | null>(null)
  const [rodando, setRodando] = useState(false)
  const [respondendo, setRespondendo] = useState(false)
  const [retomando, setRetomando] = useState(false)
  const [parecidos, setParecidos] = useState<SimilarAgent[]>([])
  const [alvo, setAlvo] = useState<SimilarAgent | null>(null)
  const abort = useRef<AbortController | null>(null)

  // `?evoluir=slug` entra pelo card do catálogo e pela página do agente.
  // Busca o agente pelo identificador, não por semelhança: aqui já se sabe
  // qual é, e as capacidades vêm da linha do tempo da versão corrente.
  const evoluir = params.get('evoluir')

  // `?pedido=` vem da proposta de correção, montada a partir do que a
  // operação do agente revelou. Preenche o campo em vez de enviar sozinho:
  // criar uma versão custa dinheiro, e quem aperta precisa ler antes.
  const pedido = params.get('pedido')
  useEffect(() => {
    if (pedido) setDescricao((atual) => atual || pedido)
  }, [pedido])

  useEffect(() => {
    if (!evoluir || alvo) return
    let cancelado = false
    void Promise.all([
      api<Agent>(`/v1/agents/${evoluir}`),
      api<AgentTimeline>(`/v1/agents/${evoluir}/timeline`),
    ])
      .then(([agente, linha]) => {
        if (cancelado) return
        const atual = linha.entries.find((e) => e.is_current) ?? linha.entries[0]
        setAlvo({
          id: agente.id,
          slug: agente.slug,
          name: agente.name,
          description: agente.description,
          lifecycle: agente.lifecycle,
          similarity: 1,
          matched_terms: [],
          capabilities: atual?.capabilities ?? [],
          model_ref: agente.model_ref,
        })
      })
      .catch(() => {
        if (!cancelado) toast.show(`Agente “${evoluir}” não encontrado.`, 'error')
      })
    return () => {
      cancelado = true
    }
  }, [evoluir, alvo, toast])

  /** Procura agentes parecidos enquanto a pessoa escreve.
   *
   *  Com atraso, e só a partir de 25 caracteres: consultar a cada tecla
   *  gastaria consulta à toa e mostraria sugestões sobre meia frase, que
   *  mudam de lugar enquanto a pessoa ainda está pensando. */
  useEffect(() => {
    if (alvo || descricao.trim().length < 25) {
      setParecidos([])
      return
    }
    const timer = setTimeout(() => {
      void api<SimilarAgent[]>(
        `/v1/agents/similar?description=${encodeURIComponent(descricao.trim())}`,
      )
        .then(setParecidos)
        .catch(() => setParecidos([]))
    }, 600)
    return () => clearTimeout(timer)
  }, [descricao, alvo])

  /** Consome o SSE e vai aplicando os eventos no estado local.
   *
   *  O estado vem do servidor no fim (`GET`), mas durante a execução a tela
   *  se atualiza pelos eventos: esperar a etapa terminar para mostrar que
   *  começou deixaria minutos de silêncio. */
  const acompanhar = useCallback(
    async (pipelineId: string) => {
      setRodando(true)
      const controller = new AbortController()
      abort.current = controller

      try {
        for await (const evento of streamSSE(`/v1/agent-creations/${pipelineId}/events`, {
          method: 'GET',
          signal: controller.signal,
        })) {
          const d = evento.data as Record<string, never>
          setPipeline((atual) => {
            if (!atual) return atual
            const passos = [...atual.steps]
            const nome = texto(d, 'step')
            const indice = nome ? passos.findIndex((s) => s.name === nome) : -1

            if (indice !== -1) {
              const passo = { ...passos[indice]! }
              if (evento.type === 'step_started') {
                passo.status = 'running'
                passo.attempts += 1
                passo.error = null
              } else if (evento.type === 'step_completed') {
                passo.status = 'completed'
                passo.duration_ms = numero(d, 'duration_ms')
                passo.cost_usd = numero(d, 'cost_usd')
                passo.artifact = objeto(d, 'artifact')
              } else if (evento.type === 'step_skipped') {
                passo.status = 'skipped'
              } else if (evento.type === 'step_failed') {
                passo.status = 'failed'
                passo.error = { message: texto(d, 'message') ?? 'Falhou sem mensagem.' }
              } else if (evento.type === 'step_retry') {
                passo.status = 'pending'
              }
              passos[indice] = passo
            }

            const proximo: Pipeline = { ...atual, steps: passos }
            if (evento.type === 'pipeline_succeeded') {
              proximo.status = 'succeeded'
              proximo.url_path = texto(d, 'url_path')
              proximo.agent_slug = texto(d, 'agent_slug')
              proximo.cost_usd = numero(d, 'cost_usd') ?? proximo.cost_usd
              proximo.tokens_in = numero(d, 'tokens_in') ?? proximo.tokens_in
              proximo.tokens_out = numero(d, 'tokens_out') ?? proximo.tokens_out
            } else if (evento.type === 'pipeline_failed') {
              proximo.status = 'failed'
              proximo.error = { message: texto(d, 'message') ?? 'O pipeline falhou.' }
            } else if (evento.type === 'input_required') {
              proximo.status = 'awaiting_input'
              proximo.open_questions = lista(d, 'questions') as OpenQuestion[]
            }
            return proximo
          })
        }
      } catch (erro) {
        if (!controller.signal.aborted) {
          toast.show(errorMessage(erro, 'A conexão com o pipeline caiu.'), 'error')
        }
      } finally {
        setRodando(false)
        // O servidor é a fonte de verdade: os eventos movem a tela, mas o
        // estado final vem do banco — inclusive tokens e custo acumulados.
        try {
          setPipeline(await api<Pipeline>(`/v1/agent-creations/${pipelineId}`))
        } catch {
          /* o que está na tela já basta */
        }
      }
    },
    [toast],
  )

  async function criar() {
    try {
      const criado = await api<Pipeline>('/v1/agent-creations', {
        method: 'POST',
        json: {
          description: descricao.trim(),
          max_cost_usd: teto,
          enhance_agent_id: alvo?.id ?? null,
        },
      })
      setPipeline({ ...criado, steps: criado.steps.length ? criado.steps : initialSteps() })
      void acompanhar(criado.id)
    } catch (erro) {
      const detalhe =
        erro instanceof ApiError
          ? (erro.fieldError('description') ?? erro.problem.detail)
          : 'Falha ao iniciar a criação.'
      toast.show(detalhe, 'error')
    }
  }

  /** Retoma um pipeline que falhou, a partir da etapa que quebrou.
   *
   *  Não aparece quando a recusa foi de viabilidade: ali o problema é o
   *  pedido, e tentar de novo daria exatamente o mesmo resultado. */
  async function retomar() {
    if (!pipeline) return
    setRetomando(true)
    try {
      const atualizado = await api<Pipeline>(`/v1/agent-creations/${pipeline.id}/retry`, {
        method: 'POST',
      })
      setPipeline({ ...atualizado, steps: atualizado.steps.length ? atualizado.steps : initialSteps() })
      void acompanhar(atualizado.id)
    } catch (erro) {
      toast.show(errorMessage(erro, 'Não foi possível retomar.'), 'error')
    } finally {
      setRetomando(false)
    }
  }

  async function responder(answers: Record<string, string>) {
    if (!pipeline) return
    setRespondendo(true)
    try {
      const atualizado = await api<Pipeline>(
        `/v1/agent-creations/${pipeline.id}/answers`,
        { method: 'POST', json: { answers } },
      )
      setPipeline({ ...atualizado, open_questions: [] })
      void acompanhar(pipeline.id)
    } catch (erro) {
      toast.show(errorMessage(erro, 'Falha ao enviar as respostas.'), 'error')
    } finally {
      setRespondendo(false)
    }
  }

  const curta = descricao.trim().length < 15
  // Recusa por viabilidade é diferente de falha: o pedido é que não cabe, e
  // repetir daria o mesmo. O botão oferecido muda por causa disso.
  const inviavel =
    pipeline?.status === 'failed' &&
    pipeline.steps.some((s) => s.name === 'feasibility_check' && s.status === 'failed')

  return (
    <SectionPage
      title={alvo ? 'Evoluir agente' : 'Criar agente'}
      description={
        alvo
          ? 'Descreva a capacidade nova. A plataforma projeta a versão seguinte somando ao que o agente já faz, testa e deixa o registro na linha do tempo.'
          : 'Descreva o que o agente deve fazer. A plataforma interpreta, projeta, escolhe o modelo, gera as instruções, testa o comportamento e publica.'
      }
    >
      {pipeline === null ? (
        <div className={styles.form}>
          {alvo ? <EvolveTarget agent={alvo} onCancel={() => setAlvo(null)} /> : null}
          <p className={styles.hint}>
            Escreva como explicaria para um colega: o que o agente precisa resolver, para
            quem, e o que ele deve devolver. Quanto mais concreto, menos o sistema
            precisa supor.
          </p>

          <div className={styles.examples}>
            {EXEMPLOS.map((exemplo) => (
              <button
                key={exemplo}
                type="button"
                className={styles.example}
                onClick={() => setDescricao(exemplo)}
              >
                {exemplo.slice(0, 54)}…
              </button>
            ))}
          </div>

          <textarea
            className={styles.textarea}
            value={descricao}
            onChange={(e) => setDescricao(e.target.value)}
            placeholder="Quero um agente que…"
            aria-label="Descrição do agente"
            autoFocus
          />
          <div className={styles.counter}>
            {descricao.trim().length} caracteres
            {curta && descricao.length > 0 ? ' — pelo menos 15' : ''}
          </div>

          <SimilarAgents agents={parecidos} onEvolve={setAlvo} />

          <div className={styles.row}>
            <div className={styles.budget}>
              <Field
                label="Teto de custo"
                type="number"
                min={0.1}
                max={20}
                step={0.5}
                value={teto}
                onChange={(e) => setTeto(Number(e.target.value))}
                help="US$ gastos na criação"
              />
            </div>
            <div className={styles.grow} />
            <Button variant="primary" disabled={curta} onClick={criar}>
              {alvo ? `Evoluir ${alvo.name}` : 'Criar agente'}
            </Button>
          </div>
        </div>
      ) : (
        <>
          {pipeline.status === 'awaiting_input' && pipeline.open_questions.length > 0 ? (
            <PipelineQuestions
              questions={pipeline.open_questions}
              pending={respondendo}
              onAnswer={responder}
            />
          ) : null}

          {pipeline.status === 'succeeded' ? (
            <div className={styles.done}>
              <div className={styles.doneBody}>
                <div className={styles.doneTitle}>Agente publicado</div>
                <div className={styles.doneSub}>
                  Disponível em <span className="mono">/a/{pipeline.url_path}</span> ·
                  criado por {usd(pipeline.cost_usd, 4)}
                </div>
              </div>
              <Button variant="primary" onClick={() => navigate(`/a/${pipeline.url_path}`)}>
                Conversar com ele
              </Button>
            </div>
          ) : null}

          {pipeline.status === 'failed' ? (
            <div className={[styles.failed, inviavel ? styles.unfeasible : ''].join(' ')}>
              <div className={styles.failedTitle}>
                {inviavel ? 'Isso a plataforma ainda não faz' : 'A criação não foi concluída'}
              </div>
              {/* `pre-line` porque a recusa por viabilidade vem em parágrafos:
                  o que não dá, por quê, e o que dá para fazer. Colapsar as
                  quebras transforma a explicação em parede de texto. */}
              <div className={styles.failedBody}>
                {String(pipeline.error?.message ?? 'Sem detalhe.')}
              </div>
              <div className={styles.failedActions}>
                {inviavel ? (
                  <Button onClick={() => setPipeline(null)}>Reescrever o pedido</Button>
                ) : (
                  <>
                    <Button onClick={() => void retomar()} loading={retomando}>
                      Tentar de novo
                    </Button>
                    <span className={styles.failedHint}>
                      As etapas já concluídas são reaproveitadas — você não paga por elas
                      de novo.
                    </span>
                  </>
                )}
              </div>
            </div>
          ) : null}

          <div className={styles.form}>
            <div className={styles.panelHead}>
              <div>
                <div className={styles.panelTitle}>
                  {rodando ? 'Construindo o agente' : 'Etapas'}
                </div>
                <div className={styles.panelSub}>{pipeline.description}</div>
              </div>
              {pipeline.status === 'failed' || pipeline.status === 'succeeded' ? (
                <Button onClick={() => setPipeline(null)}>Criar outro</Button>
              ) : null}
            </div>
            <PipelineProgress pipeline={pipeline} />
          </div>

          {pipeline.blueprint ? (
            <div className={styles.form}>
              <div className={styles.panelHead}>
                <div>
                  <div className={styles.panelTitle}>O projeto</div>
                  <div className={styles.panelSub}>
                    Por que o agente ficou assim, e o que foi decidido sem você.
                  </div>
                </div>
              </div>
              <BlueprintView
                blueprint={pipeline.blueprint}
                specification={pipeline.specification}
              />
            </div>
          ) : null}
        </>
      )}
    </SectionPage>
  )
}
