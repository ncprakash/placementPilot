"""LLM access: Claude when ANTHROPIC_API_KEY is set, otherwise Groq."""
import anthropic
import groq

from app.core.config import get_settings

GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_FAST_MODEL = "openai/gpt-oss-20b"  # stands in for Claude Haiku

# gpt-oss reasons before answering, and that counts against the token limit
GROQ_REASONING_HEADROOM = 1024

_client: anthropic.Anthropic | None = None
_groq_client: groq.Groq | None = None


def get_llm() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key)
    return _client


def get_groq() -> groq.Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = groq.Groq(api_key=get_settings().groq_api_key)
    return _groq_client


async def ask(
    prompt: str,
    system: str = "",
    model: str = "claude-sonnet-4-6",
    max_tokens: int = 4096,
    use_cache: bool = True,
) -> str:
    settings = get_settings()
    if settings.anthropic_api_key:
        return _ask_claude(prompt, system, model, max_tokens, use_cache)
    if settings.groq_api_key:
        return _ask_groq(prompt, system, model, max_tokens)
    raise RuntimeError("No LLM key: set ANTHROPIC_API_KEY or GROQ_API_KEY in .env")


def _ask_claude(prompt: str, system: str, model: str, max_tokens: int, use_cache: bool) -> str:
    client = get_llm()
    messages = [{"role": "user", "content": prompt}]

    kwargs: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
    }

    if system:
        if use_cache:
            kwargs["system"] = [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            kwargs["system"] = system

    if use_cache:
        kwargs["betas"] = ["prompt-caching-2024-07-31"]

    response = client.beta.messages.create(**kwargs) if use_cache else client.messages.create(**kwargs)
    return response.content[0].text


def _ask_groq(prompt: str, system: str, model: str, max_tokens: int) -> str:
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})

    response = get_groq().chat.completions.create(
        model=GROQ_FAST_MODEL if "haiku" in model else GROQ_MODEL,
        messages=messages,
        max_completion_tokens=max_tokens + GROQ_REASONING_HEADROOM,
        reasoning_effort="low",
    )
    return response.choices[0].message.content or ""
