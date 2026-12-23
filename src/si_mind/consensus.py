"""Ask several providers the same question and keep their disagreements visible.

The value is not a majority vote on truth. It is that a number only one provider
produced stops being invisible: it lands in ``disputed`` next to the answer.
"""

from __future__ import annotations

from typing import Callable, Sequence

from . import agent, providers


def provider_chain(preferred: str, env: dict[str, str] | None = None) -> list[str]:
    name = (preferred or "openai").lower()
    if name not in providers.PROVIDERS:
        name = "openai"
    others = [
        candidate
        for candidate in providers.PROVIDERS
        if candidate != name and providers.provider_is_configured(candidate, env)
    ]
    return [name, *others]


def run(
    message: str,
    documents: Sequence[dict] | None = None,
    preferred: str = "openai",
    generate: Callable[[str, str], str] | None = None,
    env: dict[str, str] | None = None,
    strict: bool = True,
) -> dict:
    send = generate or (lambda provider, prompt: providers.generate(provider, prompt))
    chain = provider_chain(preferred, env)
    called: list[str] = []

    def make(provider: str) -> Callable[[str], str]:
        def call(prompt: str) -> str:
            called.append(provider)
            return send(provider, prompt)

        return call

    result = agent.run(
        message,
        make(chain[0]),
        documents,
        strict=strict,
        generators=[make(candidate) for candidate in chain[1:]],
    )
    result["provider"] = chain[0]
    result["providers"] = list(dict.fromkeys(called))
    return result
