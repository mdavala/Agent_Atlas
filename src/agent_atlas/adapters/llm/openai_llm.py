from typing import List, AsyncIterator
import ssl
import httpx
import truststore
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential
from ...core.ports.llm import BaseLLM, Message, LLMResponse
import structlog

logger = structlog.get_logger()


class OpenAILLM(BaseLLM):
    """ADAPTER: OpenAI chat completion. Model configurable via settings."""

    def __init__(self, api_key: str, model: str = "gpt-4.1-nano"):
        # truststore injects macOS Keychain / Windows CertStore / Linux NSS certs
        # into Python's SSL context. This trusts corporate Zscaler/proxy certs
        # that are already trusted by the OS (e.g. Neysa ZS Intermediate CA).
        ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        http_client = httpx.AsyncClient(verify=ssl_context)
        self.client = AsyncOpenAI(api_key=api_key, http_client=http_client)
        self.model = model

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def complete(
        self,
        messages: List[Message],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        oai_messages = [{"role": m.role, "content": m.content} for m in messages]
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=oai_messages,
            temperature=temperature,
            max_completion_tokens=max_tokens,
        )
        choice = response.choices[0]
        return LLMResponse(
            content=choice.message.content,
            model=response.model,
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            finish_reason=choice.finish_reason,
        )

    async def stream(
        self,
        messages: List[Message],
        temperature: float = 0.1,
    ) -> AsyncIterator[str]:
        oai_messages = [{"role": m.role, "content": m.content} for m in messages]
        async with self.client.chat.completions.stream(
            model=self.model,
            messages=oai_messages,
            temperature=temperature,
        ) as stream:
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
