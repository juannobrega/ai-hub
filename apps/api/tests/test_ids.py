"""UUIDv7 (ADR-0018): versão, variante e ordenação temporal."""

import uuid

from ai_hub.domain.ids import uuid7, uuid7_at


def test_versao_e_variante() -> None:
    u = uuid7()
    assert u.version == 7
    assert (u.int >> 62) & 0b11 == 0b10


def test_ordenacao_temporal() -> None:
    ids = [uuid7_at(1_700_000_000_000 + i) for i in range(50)]
    assert [str(i) for i in ids] == sorted(str(i) for i in ids)


def test_unicidade_no_mesmo_milissegundo() -> None:
    ms = 1_700_000_000_000
    assert len({uuid7_at(ms) for _ in range(1000)}) == 1000


def test_parseavel_como_uuid() -> None:
    assert uuid.UUID(str(uuid7())).version == 7
