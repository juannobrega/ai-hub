# Pipeline de criação de agentes

> **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
> **Base da decisão:** especificação entregue pelo dono do produto
> (*Agent Creation Pipeline*, v1.0), com a instrução *"esse vai ser o pipeline
> para criar um agente"*. Este documento é a leitura normativa dela, adaptada
> ao que já existe no Hub. Onde eu divergi da especificação, está marcado e
> justificado.

## O que muda

Criar um agente deixa de ser preencher um formulário e passa a ser **descrever
em linguagem natural o que se quer**. O pipeline interpreta, projeta, descobre
recursos, gera a configuração, valida, testa e publica.

O wizard de quatro passos da [ADR-0012](../05-decisoes/adr.md#adr-0012) não
morre: vira a **visão avançada**, para quem quer controlar os parâmetros
diretamente — exatamente o que a especificação prevê em §13.2.

## Os três artefatos

A separação é o centro do desenho, e vale repetir porque é o que permite
trocar o pipeline sem tocar no motor de execução:

| Artefato | Responde | Vive em |
|---|---|---|
| **Blueprint** | *o que* construir — intenção, requisitos, arquitetura, recursos, pressupostos | `agent_blueprints` |
| **Specification** | *como* o agente funciona — instruções, modelo, ferramentas, memória, limites | `agent_versions.specification` (JSONB versionado) |
| **Runtime** | executa a Specification | já existe, e **não conhece o pipeline** |

> **Divergência que assumi:** a especificação descreve a Agent Specification
> como documento JSON. Eu já havia modelado a versão do agente em colunas
> relacionais. Vou adotar o JSON como **contrato** (é ele que o runtime lê e o
> que é versionado), mantendo colunas só para o que precisa de índice e chave
> estrangeira — `model_id`, sobretudo. Guardar tudo em JSONB perderia a
> integridade referencial do modelo; guardar tudo em coluna perderia a
> evolução de schema que a especificação pede.

## As nove etapas

```
descrição em linguagem natural
   ↓
1. Intent Analysis          o que a pessoa quer, em forma estruturada
2. Requirements Engineering requisitos, pressupostos e o que ficou faltando
3. Architecture Design       padrão, modelo, memória, conhecimento, ferramentas
4. Resource Discovery        o que existe de verdade na plataforma
5. Configuration Generation  a Specification executável
6. Validation & Security     schema, configuração, consistência, segurança
7. Simulation & Evaluation   cenários derivados dos requisitos + juiz
8. Optimization              corrige e repete, com teto de tentativas
9. Deployment                versão imutável publicada no runtime
   ↓
agente no ar em /a/{nome}
```

Cada etapa tem contrato de entrada, contrato de saída, critério de validação e
estado próprio. **Etapa concluída tem o resultado persistido**: uma falha na
avaliação não obriga a repetir a análise de intenção.

### O que cada etapa decide, no nosso contexto

| Etapa | No Hub hoje |
|---|---|
| 1. Intent | Tipo, domínio, objetivo, entradas, saídas, capacidades, complexidade |
| 2. Requirements | Funcionais, não funcionais, restrições, **pressupostos com confiança** e lacunas classificadas em crítica / importante / opcional |
| 3. Architecture | Só `single_agent` por enquanto — multiagente depende de workflows, que ficaram para depois. Modelo escolhido do **catálogo real**, nunca inventado |
| 4. Discovery | Ferramentas nativas existentes; conhecimento reporta **dependência não atendida**, porque bases ainda não existem |
| 5. Configuration | Gera a Specification validável por JSON Schema |
| 6. Validation | Schema, configuração (modelo e ferramentas existem?), consistência (o que foi pedido é suportado?), segurança, instruções |
| 7. Evaluation | Cenários derivados dos requisitos, executados contra o agente real, julgados por LLM |
| 8. Optimization | Corrige instrução e parâmetros, nunca remove requisito para melhorar nota |
| 9. Deployment | Cria a versão imutável e publica |

## Regras que não são negociáveis

Vêm da especificação e valem a pena destacar porque são onde pipelines desse
tipo costumam falhar:

1. **Nunca inventar recurso.** Ferramenta ou base só entram na configuração se
   existirem e estiverem autorizadas. Faltando, vira dependência declarada.
2. **Não interromper por qualquer lacuna.** Só pergunta ao usuário quando a
   resposta muda significativamente comportamento ou segurança. O resto vira
   pressuposto explícito, com confiança registrada.
3. **Nota média não aprova.** Falha crítica de segurança ou requisito
   obrigatório não atendido reprova independentemente da pontuação.
4. **Otimização não remove requisito** para melhorar nota, e não altera
   permissão de segurança sozinha.
5. **Credencial nunca entra na Specification** — só referência ao recurso
   autorizado ([ADR-0025](../05-decisoes/adr.md#adr-0025)).
6. **Conteúdo recuperado é dado, não instrução.** Documento e resultado de
   ferramenta podem ser hostis.

## Custo do pipeline — um ponto que a especificação não trata

Rodar as nove etapas envolve muitas chamadas de LLM: análise, requisitos,
arquitetura, geração, mais um cenário por requisito e um juiz para cada, mais
as voltas de otimização. Numa estimativa conservadora são **20 a 50 chamadas
por agente criado**.

Três decisões minhas para que isso não vire surpresa na fatura:

| Decisão | Razão |
|---|---|
| As etapas usam um **modelo barato por padrão**, configurável por workspace | Classificar intenção e extrair requisitos não precisa do modelo mais caro; julgar, talvez |
| O pipeline inteiro tem **teto de custo próprio**, separado do teto do agente | Um pipeline em loop de otimização é um loop caro, e o teto do agente não o cobre |
| Cada etapa grava tokens e custo no seu artefato | Sem isso, ninguém sabe qual etapa ficou cara |

## Decisões de stack

A especificação sugere LiteLLM, Qdrant/Chroma e RabbitMQ. Mantemos o que já
existe e já foi decidido: camada de provedores própria
([ADR-0003](../05-decisoes/adr.md#adr-0003)), Weaviate
([ADR-0002](../05-decisoes/adr.md#adr-0002)) e Redis com Arq
([ADR-0015](../05-decisoes/adr.md#adr-0015)). A própria especificação diz que
a escolha deve considerar o stack da plataforma.

## Escopo desta rodada

Por decisão do dono do produto (2026-12-02): **só criação de agentes e os
agentes**. Bases de conhecimento e workflows ficam para depois.

Consequência prática: a etapa 4 reporta conhecimento como dependência não
atendida, e a etapa 3 só produz `single_agent`. O desenho não muda — essas
capacidades entram quando as entidades existirem.
