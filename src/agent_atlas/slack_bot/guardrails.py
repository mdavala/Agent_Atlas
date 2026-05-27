"""
Guardrails for Agent Atlas message handling.

Responsibilities:
  - Detect greetings and farewells → respond gracefully, skip RAG.
  - Detect off-topic questions after a low-confidence RAG result →
    decline professionally, skip Mohan escalation.
  - Allow Neysa-related uncertain questions through to Mohan as before.
"""

import random
import re
from typing import Optional


# ── Greeting / farewell patterns ───────────────────────────────────────────────

_GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|hiya|howdy|greetings?|good\s+(morning|afternoon|evening|day)|"
    r"what'?s\s+up|sup|yo|namaste|heya|heyy+)\s*[!.,]*$",
    re.IGNORECASE,
)

_FAREWELL_RE = re.compile(
    r"^(bye+|goodbye|good\s+night|see\s+you(\s+later)?|take\s+care|later|"
    r"ciao|ttyl|cheers|have\s+a\s+(good|great|nice)\s+(day|one)|"
    r"ok\s+bye|ok+\s+thanks?|thanks?|thank\s+you|thx|ty)\s*[!.,]*$",
    re.IGNORECASE,
)

_GREETING_RESPONSES = [
    (
        "👋 Hey! I'm *Agent Atlas*, Neysa's AI assistant for the Velocis Platform.\n"
        "Ask me anything about GPU infrastructure, model deployment, pricing, or our services!"
    ),
    (
        "Hello! 👋 I'm *Agent Atlas* — here to help you with questions about "
        "*Neysa AI* and the *Neysa Velocis Platform*. What can I help you with today?"
    ),
    (
        "Hi there! I'm *Agent Atlas*, your guide to the Neysa Velocis Platform 🚀\n"
        "Feel free to ask about GPU sizing, model inference, onboarding, or anything else Neysa-related."
    ),
]

_FAREWELL_RESPONSES = [
    "Thanks for reaching out! Come back anytime you have questions about Neysa AI. 👋",
    "Take care! I'm here whenever you need help with the Neysa Velocis Platform. 😊",
    "Goodbye! Don't hesitate to ask if anything comes up about Neysa's products or services. 👋",
    "Cheers! Feel free to ping me anytime you need Neysa AI support. 🚀",
]

# ── Off-topic decline response ─────────────────────────────────────────────────

_OFF_TOPIC_RESPONSES = [
    (
        "I'm *Agent Atlas* — I specialise in answering questions about *Neysa AI* "
        "and the *Neysa Velocis Platform* (GPU infrastructure, LLM deployment, "
        "inference services, benchmarks, and more).\n\n"
        "This question falls outside my area of expertise. "
        "Is there something Neysa-related I can help you with? 🙂"
    ),
    (
        "Great question — but it's outside my scope! I'm built to help with "
        "*Neysa AI*, the *Neysa Velocis Platform*, and topics like GPU sizing, "
        "model serving, and AI infrastructure.\n\n"
        "For anything else, I'd suggest reaching out to the right team directly. "
        "Happy to help with anything Neysa-related though! 💡"
    ),
    (
        "I'm specialised in *Neysa AI* and *Neysa Velocis Platform* topics — "
        "things like GPU benchmarks, LLM inference, pricing, and onboarding.\n\n"
        "I'm not the right assistant for this one, but if you have any Neysa-related "
        "questions I'm all yours! 🚀"
    ),
]

# ── Neysa / AI domain keyword set ─────────────────────────────────────────────
# Used to decide whether a low-confidence response should escalate to Mohan
# (in-domain but uncertain) or politely decline (clearly off-topic).

_NEYSA_KEYWORDS: frozenset[str] = frozenset({
    # Company & platform
    "neysa", "velocis", "neysa ai", "neysa velocis",
    # GPU / hardware
    "gpu", "h100", "a100", "a10", "l40", "v100", "nvidia", "cuda", "vram",
    # AI / ML concepts
    "llm", "model", "inference", "serving", "vllm", "deployment", "fine-tun",
    "training", "finetune", "quantiz", "lora", "gguf",
    # Throughput / perf
    "throughput", "latency", "tps", "tpm", "rpm", "tokens", "ttft",
    "inter-token", "kv cache",
    # Use-case types
    "image model", "text-to-image", "diffusion", "stable diffusion",
    "vision", "embedding", "rag", "vector", "benchmark",
    # Business / support
    "pricing", "cost", "onboard", "customer", "support", "contract",
    "platform", "api", "endpoint", "cluster", "instance", "cloud",
    # Data / intake
    "use case", "intake", "discovery",
})


# ── Public helpers ─────────────────────────────────────────────────────────────

def detect_greeting(text: str) -> Optional[str]:
    """
    If the message is a greeting, return a friendly response string.
    Returns None if not a greeting.
    """
    if _GREETING_RE.match(text.strip()):
        return random.choice(_GREETING_RESPONSES)
    return None


def detect_farewell(text: str) -> Optional[str]:
    """
    If the message is a farewell / thank-you, return a graceful response string.
    Returns None if not a farewell.
    """
    if _FAREWELL_RE.match(text.strip()):
        return random.choice(_FAREWELL_RESPONSES)
    return None


def is_neysa_related(text: str) -> bool:
    """
    Quick keyword check: is this question plausibly about Neysa AI / Velocis?
    Used ONLY when RAG confidence is below threshold to decide:
      True  → escalate to Mohan (in-domain but uncertain)
      False → politely decline (off-topic)
    """
    lower = text.lower()
    return any(kw in lower for kw in _NEYSA_KEYWORDS)


def off_topic_response() -> str:
    """Return a randomly chosen professional off-topic decline message."""
    return random.choice(_OFF_TOPIC_RESPONSES)
