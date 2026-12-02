"""O diff entre versões de agente.

Os exemplos vêm dos agentes COBOL que existem no banco de desenvolvimento —
foram eles que mostraram os dois casos que o módulo precisa acertar: o
pipeline de otimização, que repete as capacidades palavra por palavra, e a
evolução, que as regenera reescritas.
"""

from ai_hub.domain.changelog import Diff, Snapshot, diff, summarize

CONSULTOR_V1 = (
    "Responder dúvidas técnicas sobre a linguagem COBOL "
    "(sintaxe, estruturas, boas práticas de programação)",
    "Explicar conceitos e componentes do ambiente mainframe "
    "(z/OS, JCL, CICS, DB2, VSAM, IMS) quando relevantes ao contexto COBOL",
    "Revisar e comentar trechos de código COBOL fornecidos pelo usuário, "
    "apontando problemas, riscos e sugestões de melhoria",
)


def _snap(**kwargs: object) -> Snapshot:
    base: dict[str, object] = {
        "capabilities": CONSULTOR_V1,
        "model_ref": "anthropic/claude-sonnet-5.5",
        "tools": (),
        "limits": {"max_iterations": 3, "timeout_s": 60},
        "params": {"temperature": 0.2},
        "prompt": "x" * 2434,
    }
    base.update(kwargs)
    return Snapshot(**base)  # type: ignore[arg-type]


class TestVersaoSemMudanca:
    """O caso que motivou o módulo: a v2 do consultor-cobol-mainframe saiu
    idêntica à v1, e o changelog ainda assim afirmava ter otimizado algo."""

    def test_diff_vazio_quando_nada_muda(self) -> None:
        assert diff(_snap(), _snap()).empty

    def test_resumo_nao_inventa_mudanca(self) -> None:
        assert summarize(diff(_snap(), _snap())) == (
            "Nenhuma mudança em relação à versão anterior."
        )

    def test_mudanca_de_prompt_nao_e_vazia(self) -> None:
        d = diff(_snap(), _snap(prompt="y" * 3331))
        assert not d.empty
        assert d.prompt_delta_chars == 897
        assert "+897 caracteres" in summarize(d)


class TestCapacidades:
    def test_capacidade_nova_aparece(self) -> None:
        nova = (*CONSULTOR_V1, "Gerar código COBOL a partir de requisitos de negócio")
        d = diff(_snap(), _snap(capabilities=nova))
        assert d.capabilities_added == ("Gerar código COBOL a partir de requisitos de negócio",)
        assert d.capabilities_removed == ()
        assert summarize(d).lower().startswith("ganhou")

    def test_capacidade_removida_aparece(self) -> None:
        d = diff(_snap(), _snap(capabilities=CONSULTOR_V1[:2]))
        assert len(d.capabilities_removed) == 1
        assert summarize(d).lower().startswith("perdeu")

    def test_reescrita_nao_vira_ganho_mais_perda(self) -> None:
        """Sem isto, evoluir um agente anuncia que ele perdeu e ganhou a
        mesma capacidade — a linha do tempo fica ilegível."""
        reescrita = (
            "Esclarecer dúvidas técnicas da linguagem COBOL "
            "(sintaxe, estruturas e boas práticas de programação)",
            *CONSULTOR_V1[1:],
        )
        d = diff(_snap(), _snap(capabilities=reescrita))
        assert d.capabilities_added == ()
        assert d.capabilities_removed == ()
        assert len(d.capabilities_reworded) == 1

    def test_capacidade_de_outro_dominio_nao_casa_por_engano(self) -> None:
        """O limiar precisa separar o que é genuinamente novo. Esta frase
        compartilha palavras com as de COBOL e ainda assim é outra coisa."""
        outra = (
            *CONSULTOR_V1,
            "Monitorar o custo das execuções e alertar quando passar do teto",
        )
        d = diff(_snap(), _snap(capabilities=outra))
        assert len(d.capabilities_added) == 1
        assert d.capabilities_removed == ()

    def test_troca_completa_e_ganho_mais_perda(self) -> None:
        d = diff(_snap(), _snap(capabilities=("Traduzir textos do inglês para o português",)))
        assert len(d.capabilities_added) == 1
        assert len(d.capabilities_removed) == 3


class TestConfiguracao:
    def test_troca_de_modelo(self) -> None:
        d = diff(_snap(), _snap(model_ref="anthropic/claude-opus-5"))
        assert d.model_from == "anthropic/claude-sonnet-5.5"
        assert "anthropic/claude-sonnet-5.5 → anthropic/claude-opus-5" in summarize(d)

    def test_ferramenta_nova(self) -> None:
        d = diff(_snap(), _snap(tools=("calcular",)))
        assert d.tools_added == ("calcular",)
        assert "erramenta calcular" in summarize(d)

    def test_limite_alterado_nomeia_o_campo(self) -> None:
        d = diff(_snap(), _snap(limits={"max_iterations": 8, "timeout_s": 60}))
        assert d.limits_changed == ("max_iterations",)
        assert "max_iterations" in summarize(d)

    def test_fallback_alterado(self) -> None:
        d = diff(_snap(), _snap(fallbacks=("openrouter/llama",)))
        assert d.fallbacks_changed


class TestPrimeiraVersao:
    def test_conta_as_capacidades(self) -> None:
        d = diff(None, _snap())
        assert d.capabilities_added == CONSULTOR_V1
        assert summarize(d, first=True) == "Primeira versão, com 3 capacidades."

    def test_singular_quando_uma_so(self) -> None:
        d = diff(None, _snap(capabilities=("Responder dúvidas",)))
        assert summarize(d, first=True) == "Primeira versão, com 1 capacidade."

    def test_menciona_ferramentas(self) -> None:
        d = diff(None, _snap(tools=("agora", "calcular")))
        assert "2 ferramentas" in summarize(d, first=True)


class TestResumo:
    def test_corta_capacidade_longa_sem_cortar_a_frase(self) -> None:
        longa = "Gerar " + "código COBOL estruturado " * 10
        d = diff(_snap(), _snap(capabilities=(*CONSULTOR_V1, longa)))
        resumo = summarize(d)
        assert "…" in resumo
        assert len(resumo) < 200

    def test_resume_varias_mudancas_numa_frase(self) -> None:
        d = diff(
            _snap(),
            _snap(
                capabilities=(*CONSULTOR_V1, "Gerar código COBOL a partir de requisitos"),
                tools=("calcular",),
                model_ref="anthropic/claude-opus-5",
            ),
        )
        resumo = summarize(d)
        assert resumo.startswith("Ganhou")
        assert resumo.endswith(".")
        assert "calcular" in resumo and "opus" in resumo

    def test_prompt_nao_vira_manchete_junto_de_capacidade(self) -> None:
        """Contagem de caracteres ao lado de uma capacidade nova é ruído."""
        d = diff(
            _snap(),
            _snap(capabilities=(*CONSULTOR_V1, "Gerar código COBOL"), prompt="y" * 9000),
        )
        assert "caracteres" not in summarize(d)


def test_diff_default_e_vazio() -> None:
    assert Diff().empty
