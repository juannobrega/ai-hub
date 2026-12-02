"""Identificadores UUIDv7 (ADR-0018).

Implementação própria em vez de dependência: são ~15 linhas, e a stdlib do
Python ainda não oferece `uuid7`. Layout da RFC 9562:

    48 bits  unix_ts_ms  │ 4 bits versão (7) │ 12 bits rand_a
     2 bits variante (2) │ 62 bits rand_b

O prefixo temporal dá ordenação por criação, que é o que torna o índice de
`runs`/`spans` eficiente em consulta por período.
"""

import os
import time
import uuid

__all__ = ["uuid7", "uuid7_at"]


def uuid7_at(unix_ts_ms: int) -> uuid.UUID:
    """UUIDv7 com timestamp explícito — usado em testes e em backfill."""
    if not 0 <= unix_ts_ms < 2**48:
        raise ValueError("unix_ts_ms fora da faixa de 48 bits")
    rand = int.from_bytes(os.urandom(10), "big")  # 80 bits
    rand_a = rand >> 68 & 0x0FFF  # 12 bits
    rand_b = rand & (2**62 - 1)  # 62 bits

    value = unix_ts_ms << 80
    value |= 0x7 << 76  # versão 7
    value |= rand_a << 64
    value |= 0b10 << 62  # variante RFC 4122
    value |= rand_b
    return uuid.UUID(int=value)


def uuid7() -> uuid.UUID:
    return uuid7_at(time.time_ns() // 1_000_000)
