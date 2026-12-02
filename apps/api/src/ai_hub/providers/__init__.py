"""Camada de provedores de inferência (ADR-0003).

Nenhum módulo de domínio importa SDK de fornecedor: tudo passa pelos tipos
canônicos de `base.py` e pelos adapters deste pacote. O critério de aceite do
desenho é que adicionar um provedor novo não altere nenhum arquivo fora daqui.
"""

from ai_hub.providers.base import (
    ChatEvent,
    ChatProvider,
    ChatRequest,
    ChatResponse,
    EmbeddingProvider,
    Message,
    ToolCall,
    ToolSchema,
    Usage,
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind

__all__ = [
    "ChatEvent",
    "ChatProvider",
    "ChatRequest",
    "ChatResponse",
    "EmbeddingProvider",
    "Message",
    "ProviderError",
    "ProviderErrorKind",
    "ToolCall",
    "ToolSchema",
    "Usage",
]
