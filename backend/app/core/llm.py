import anthropic
from app.core.config import get_settings

_client: anthropic.Anthropic | None = None


def get_llm() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key)
    return _client


async def ask(
    prompt: str,
    system: str = "",
    model: str = "claude-sonnet-4-6",
    max_tokens: int = 4096,
    use_cache: bool = True,
) -> str:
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
