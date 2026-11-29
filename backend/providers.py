"""Thin SDK adapters for the external assistant."""

from collections.abc import Callable
from dataclasses import dataclass

Provider = Callable[[str, str, str, str, int], str | None]


def anthropic_answer(key: str, model: str, prompt: str, content: str, timeout: int) -> str:
    import anthropic

    result = anthropic.Anthropic(api_key=key, timeout=timeout, max_retries=0).messages.create(
        model=model, max_tokens=1800, system=prompt,
        messages=[{"role": "user", "content": content}],
    )
    return "\n".join(block.text for block in result.content if block.type == "text")


def openai_answer(key: str, model: str, prompt: str, content: str, timeout: int) -> str | None:
    from openai import OpenAI

    result = OpenAI(api_key=key, timeout=timeout, max_retries=0).chat.completions.create(
        model=model, max_completion_tokens=1800,
        messages=[{"role": "system", "content": prompt}, {"role": "user", "content": content}],
    )
    return result.choices[0].message.content


@dataclass(frozen=True)
class ProviderAdapters:
    anthropic: Provider = anthropic_answer
    openai: Provider = openai_answer
