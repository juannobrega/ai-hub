"""Senhas e chaves de API."""

from ai_hub.security.api_keys import generate_api_key, parse_api_key, verify_api_key
from ai_hub.security.passwords import hash_password, verify_password
from ai_hub.security.sessions import issue_session, read_session


def test_senha_verifica_e_rejeita() -> None:
    h = hash_password("senha-correta")
    assert verify_password("senha-correta", h)
    assert not verify_password("senha-errada", h)


def test_senha_hash_nao_contem_a_senha() -> None:
    assert "senha-correta" not in hash_password("senha-correta")


def test_chave_de_api_formato_e_verificacao() -> None:
    gen = generate_api_key("test")
    assert gen.full_key.startswith("ahk_test_")
    parsed = parse_api_key(gen.full_key)
    assert parsed is not None
    prefix, secret = parsed
    assert prefix == gen.prefix
    assert verify_api_key(secret, gen.key_hash)
    assert not verify_api_key("outro-segredo", gen.key_hash)


def test_chave_de_api_com_underscore_no_segredo() -> None:
    """token_urlsafe gera `_`: o parse não pode partir o segredo."""
    parsed = parse_api_key("ahk_test_abcd1234_seg_com_underscore-e-hifen")
    assert parsed == ("abcd1234", "seg_com_underscore-e-hifen")


def test_chave_de_api_sobrevive_a_qualquer_segredo_gerado() -> None:
    for _ in range(200):
        gen = generate_api_key("test")
        parsed = parse_api_key(gen.full_key)
        assert parsed is not None, gen.full_key
        assert verify_api_key(parsed[1], gen.key_hash)


def test_chave_de_api_rejeita_formato_invalido() -> None:
    for ruim in ("", "sem-prefixo", "ahk_test_curto", "xxx_test_abcdefgh_segredo"):
        assert parse_api_key(ruim) is None


def test_sessao_assinada_ida_e_volta() -> None:
    token = issue_session("018f3c00-0000-7000-8000-000000000000")
    claims = read_session(token)
    assert claims is not None
    assert claims["sub"] == "018f3c00-0000-7000-8000-000000000000"


def test_sessao_rejeita_assinatura_adulterada() -> None:
    token = issue_session("abc")
    body, sig = token.split(".", 1)
    assert read_session(f"{body}.{'A' * len(sig)}") is None


def test_sessao_rejeita_expirada() -> None:
    assert read_session(issue_session("abc", ttl_s=-1)) is None
