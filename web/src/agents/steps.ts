import type { PipelineStep, StepStatus } from '../api/types'

/** As dez etapas, com rótulo e explicação do que cada uma faz.
 *
 *  Vive no frontend porque é texto de interface, e precisa estar disponível
 *  antes do primeiro evento chegar — a barra de progresso que só descobre os
 *  passos conforme avança não informa quanto falta.
 */
export const STEPS: { name: string; label: string; explains: string }[] = [
  {
    name: 'intent_analysis',
    label: 'Entendendo o que você quer',
    explains: 'Converte a descrição em objetivo, domínio, entradas e saídas.',
  },
  {
    name: 'feasibility_check',
    label: 'Conferindo se dá para atender',
    explains:
      'Compara o que o pedido exige com o que a plataforma faz hoje, e para aqui se faltar algo.',
  },
  {
    name: 'requirements_engineering',
    label: 'Levantando requisitos',
    explains: 'Separa o que você pediu do que o sistema está inferindo.',
  },
  {
    name: 'architecture_design',
    label: 'Projetando o agente',
    explains: 'Escolhe a arquitetura mais simples que atende, e a faixa de modelo.',
  },
  {
    name: 'resource_discovery',
    label: 'Procurando os recursos',
    explains: 'Casa o que foi pedido com as ferramentas e modelos que existem de verdade.',
  },
  {
    name: 'configuration_generation',
    label: 'Gerando a configuração',
    explains: 'Escreve as instruções e monta a especificação executável.',
  },
  {
    name: 'validation_security',
    label: 'Validando',
    explains: 'Confere schema, recursos, consistência, segurança e instruções.',
  },
  {
    name: 'simulation_evaluation',
    label: 'Testando o comportamento',
    explains: 'Executa o agente contra cenários derivados dos requisitos e julga as respostas.',
  },
  {
    name: 'optimization',
    label: 'Ajustando',
    explains: 'Corrige o que reprovou. Pulada quando a avaliação passa.',
  },
  {
    name: 'deployment',
    label: 'Publicando',
    explains: 'Cria a versão imutável e põe o agente no ar.',
  },
]

export function stepLabel(name: string): string {
  return STEPS.find((s) => s.name === name)?.label ?? name
}

/** Estado inicial: todas pendentes, para a tela mostrar o caminho inteiro. */
export function initialSteps(): PipelineStep[] {
  return STEPS.map((s, i) => ({
    name: s.name,
    position: i + 1,
    status: 'pending' as StepStatus,
    attempts: 0,
    artifact: null,
    error: null,
    tokens_in: 0,
    tokens_out: 0,
    cost_usd: null,
    model_ref: null,
    duration_ms: null,
  }))
}
