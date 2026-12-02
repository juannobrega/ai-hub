"""O diff entre versões de agente.

Os exemplos vêm dos agentes COBOL que existem no banco de desenvolvimento —
foram eles que mostraram os dois casos que o módulo precisa acertar: o
pipeline de otimização, que repete as capacidades palavra por palavra, e a
evolução, que as regenera reescritas.
"""

from ai_hub.domain.changelog import (
    Diff,
    Snapshot,
    build_idf,
    coverage,
    diff,
    matched_terms,
    summarize,
)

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


class TestCobertura:
    """`coverage` responde outra pergunta que `similarity`: quanto de um
    pedido novo já é atendido por um agente que existe.

    O catálogo abaixo reproduz o do banco de desenvolvimento, com os seis
    agentes, porque foi nele que tudo isto foi medido — e porque o peso por
    raridade depende do catálogo inteiro. Um catálogo de teste menor daria
    outros números e validaria outra coisa.
    """

    CONSULTOR = (
        "Consultor COBOL Mainframe Agente consultor especializado em COBOL e "
        "ambientes mainframe JCL CICS DB2 VSAM IMS z/OS que esclarece dúvidas "
        "técnicas revisa trechos de código e apoia decisões de arquitetura"
    )
    GERADOR = (
        "Gerador COBOL Mainframe traduz descrições de requisitos de negócio em "
        "linguagem natural para código COBOL aderente às convenções de "
        "ambientes mainframe dialeto IBM Enterprise COBOL"
    )
    VIAGEM_1 = (
        "Planejador de Viagens Corporativas Agente que monta roteiros de viagem "
        "corporativa dentro do limite de diária da empresa calcula o custo total "
        "estimado e informa quantos dias faltam para o embarque"
    )
    VIAGEM_2 = (
        "Viagem Corporativa Agente que organiza viagens a trabalho conferindo o "
        "valor total contra a política de diárias da empresa"
    )
    VIAGEM_3 = "Planejador de Viagem Agente que sugere roteiro e calcula o custo total da viagem"
    RH = (
        "Assistente de Pessoas Agente que responde perguntas de colaboradores "
        "sobre política de férias benefícios e reembolso"
    )

    CATALOGO = (CONSULTOR, GERADOR, VIAGEM_1, VIAGEM_2, VIAGEM_3, RH)

    PEDIDO_CONSULTORIA = (
        "Quero um agente que tire dúvidas de COBOL e revise código de mainframe, "
        "explicando decisões de arquitetura em JCL e DB2"
    )
    PEDIDO_NOTA_FISCAL = "Agente que resume notas fiscais eletrônicas e extrai o valor total"
    LIMIAR = 0.12
    """O mesmo de `agents.LIMIAR_PARECIDO`."""

    def _idf(self) -> dict[str, float]:
        return build_idf(list(self.CATALOGO))

    def test_pedido_casa_com_o_agente_do_mesmo_dominio(self) -> None:
        assert coverage(self.PEDIDO_CONSULTORIA, self.CONSULTOR, self._idf()) > 0.4

    def test_pega_o_caso_dificil_gerador_versus_consultor(self) -> None:
        """O caso que motivou o endpoint: pedir um consultor de COBOL quando
        existe um gerador de COBOL. Só o domínio se sobrepõe — suficiente para
        merecer um aviso, insuficiente para parecer coberto."""
        grau = coverage(self.PEDIDO_CONSULTORIA, self.GERADOR, self._idf())
        assert self.LIMIAR <= grau < 0.4

    def test_ignora_pedido_sem_relacao_nenhuma(self) -> None:
        idf = self._idf()
        pedido = "Agente de telemetria que correlaciona traces de kubernetes e istio"
        for documento in self.CATALOGO:
            assert coverage(pedido, documento, idf) < self.LIMIAR

    def test_coincidencia_lexica_pode_pontuar_acima_do_caso_dificil(self) -> None:
        """O limite conhecido do método, fixado em teste para não ser
        redescoberto: "valor total" aparece tanto num pedido de nota fiscal
        quanto num agente de viagem, e a coincidência pontua **acima** do
        caso relevante mais difícil. Com seis documentos o IDF não tem
        amostra para saber que "valor" é genérico e "cobol" não.

        Nenhum limiar separa os dois. Por isso a resposta carrega
        `matched_terms`, e por isso o endpoint avisa em vez de decidir."""
        idf = self._idf()
        coincidencia = coverage(self.PEDIDO_NOTA_FISCAL, self.VIAGEM_2, idf)
        dificil = coverage(self.PEDIDO_CONSULTORIA, self.GERADOR, idf)
        assert coincidencia > dificil

    def test_termos_casados_distinguem_o_que_o_numero_nao_distingue(self) -> None:
        idf = self._idf()
        dominio = matched_terms(self.PEDIDO_CONSULTORIA, self.GERADOR, idf)
        assert "cobol" in dominio and "mainframe" in dominio

        incidental = matched_terms(self.PEDIDO_NOTA_FISCAL, self.VIAGEM_2, idf)
        assert set(incidental) <= {"valor", "total", "agente"}

    def test_termos_casados_vem_do_mais_raro_para_o_menos(self) -> None:
        idf = self._idf()
        termos = matched_terms(self.PEDIDO_CONSULTORIA, self.CONSULTOR, idf)
        pesos = [idf.get(t, 99.0) for t in termos]
        assert pesos == sorted(pesos, reverse=True)

    def test_peso_por_raridade_derruba_ruido_generico(self) -> None:
        """ "agente" está nos seis documentos do catálogo, então não distingue
        nada. Sem peso ele responde por 1/5 da pontuação de um pedido que não
        tem mais nada em comum; com peso, quase desaparece."""
        pedido = "Agente de telemetria kubernetes istio prometheus"
        idf = self._idf()
        sem_peso = max(coverage(pedido, d) for d in self.CATALOGO)
        com_peso = max(coverage(pedido, d, idf) for d in self.CATALOGO)
        assert sem_peso >= 0.2
        assert com_peso < sem_peso / 4

    def test_resiste_a_reescrita_do_pedido(self) -> None:
        """A fragilidade que derrubou a primeira calibragem: a mesma intenção
        escrita de outro jeito não pode atravessar o limiar."""
        idf = self._idf()
        for pedido in (
            self.PEDIDO_CONSULTORIA,
            "Preciso de alguém para esclarecer questões de COBOL e revisar programas de mainframe",
            "Agente consultivo de mainframe para revisar JCL e tirar dúvidas de DB2",
        ):
            assert coverage(pedido, self.CONSULTOR, idf) >= self.LIMIAR

    def test_palavra_inedita_conta_como_rara(self) -> None:
        """Palavra que o catálogo nunca viu vale o maior peso observado, não
        zero — zerá-la faria um pedido inteiramente novo parecer coberto."""
        idf = self._idf()
        assert coverage("telemetria kubernetes istio prometheus", self.VIAGEM_1, idf) < 0.05

    def test_nao_e_simetrico(self) -> None:
        """Diferente de Jaccard: o agente cobre o pedido, não o contrário."""
        a = coverage(self.PEDIDO_CONSULTORIA, self.CONSULTOR)
        b = coverage(self.CONSULTOR, self.PEDIDO_CONSULTORIA)
        assert a != b

    def test_pedido_vazio_nao_casa_com_nada(self) -> None:
        assert coverage("", self.CONSULTOR) == 0.0
        assert coverage("de o a para", self.CONSULTOR) == 0.0

    def test_catalogo_vazio_nao_quebra(self) -> None:
        assert build_idf([]) == {}
        assert 0.0 <= coverage(self.PEDIDO_CONSULTORIA, self.CONSULTOR, {}) <= 1.0
