from abc import ABC, abstractmethod
from typing import List, AsyncIterator
from dataclasses import dataclass


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResponse:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str


class BaseLLM(ABC):
    """
    PORT: LLM interface.
    Swap OpenAI ↔ Ollama ↔ vLLM ↔ Anthropic = zero core changes.
    """

    @abstractmethod
    async def complete(
        self,
        messages: List[Message],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Non-streaming completion."""
        ...

    @abstractmethod
    async def stream(
        self,
        messages: List[Message],
        temperature: float = 0.1,
    ) -> AsyncIterator[str]:
        """Streaming completion, yields string chunks."""
        ...
