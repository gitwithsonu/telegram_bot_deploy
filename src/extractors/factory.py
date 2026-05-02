from __future__ import annotations

from src.config.settings import LLMCfg, Secrets

from .base import LLMExtractor
from .langchain_extractor import LangChainExtractor


class UnknownLLMProviderError(ValueError):
    pass


def build_extractor(llm_cfg: LLMCfg, secrets: Secrets) -> LLMExtractor:
    """Build an extractor for the configured LLM provider.

    To add a new provider:
      1. install the langchain-* package for it
      2. add a branch here returning a `LangChainExtractor(<chat_model>)`
      3. (optional) add the provider to `LLMCfg.provider` Literal in settings.py
    """
    if llm_cfg.provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        chat = ChatAnthropic(
            model=llm_cfg.extractor_model,
            api_key=secrets.anthropic_api_key,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_tokens,
        )
        return LangChainExtractor(chat)

    if llm_cfg.provider == "openai":
        from langchain_openai import ChatOpenAI

        chat = ChatOpenAI(
            model=llm_cfg.extractor_model,
            api_key=secrets.openai_api_key,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_tokens,
        )
        return LangChainExtractor(chat)

    raise UnknownLLMProviderError(
        f"Unknown LLM provider: {llm_cfg.provider!r}. "
        f"Add a branch in src/extractors/factory.py."
    )


def build_agent_chat_model(llm_cfg: LLMCfg, secrets: Secrets):
    """Same provider switch but returns the raw LangChain ChatModel for the
    LangGraph agent (which manages its own prompts and tool-binding)."""
    if llm_cfg.provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=llm_cfg.agent_model,
            api_key=secrets.anthropic_api_key,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_tokens,
        )

    if llm_cfg.provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=llm_cfg.agent_model,
            api_key=secrets.openai_api_key,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_tokens,
        )

    raise UnknownLLMProviderError(f"Unknown LLM provider: {llm_cfg.provider!r}")