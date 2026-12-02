# Software

> Preenchida conforme o código aparece. As especificações continuam em
> [`../planning/`](../planning/).

## Disponível agora

| Documento | Conteúdo |
|---|---|
| [setup-local.md](setup-local.md) | Subir o `docker-compose.yml`, portas, decisões embutidas e o resultado da validação de 2026-12-01 |

## O que ainda falta

Documentação **do código que existe**, não do código planejado:

| Documento previsto | Conteúdo | Chega em |
|---|---|---|
| `seed-demo.md` | O workspace de demonstração ([ADR-0024](../planning/05-decisoes/adr.md#adr-0024)) | F2 |
| `convencoes.md` | Estilo de código, tipagem, estrutura de módulos, nomenclatura | F0 |
| `migracoes.md` | Fluxo Alembic: criar, revisar, aplicar, reverter | F0 |
| `testes.md` | Estratégia de testes, testcontainers, testes de contrato de provedor | F0 |
| `api-reference.md` | Gerado a partir do OpenAPI (não escrito à mão) | F1 |
| `runbooks/` | Operação: reindexar KB, provedor degradado, fila travada, restaurar backup | F5+ |
| `observabilidade.md` | Dashboards, alertas, SLOs | F6 |
| `deploy.md` | Pipelines, ambientes, manifests/Helm, rollback | F8 |

## Regra de fronteira

- **`planning/`** responde *"o que vamos construir e por quê"* — muda por decisão.
- **`software/`** responde *"como mexer no que está construído"* — muda junto com o
  código, no mesmo commit.

Se um documento de `planning/` for contrariado pelo código, a divergência é um bug de
documentação: corrija o doc ou registre uma ADR nova explicando a mudança de rumo.
