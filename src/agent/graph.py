from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent

from src.posters.poster_engine import PosterEngine
from src.posters.post_text import PostTextFormatter
from src.repository.job_repo import JobRepository

from .prompts import AGENT_SYSTEM_PROMPT
from .tools import build_agent_tools


def build_agent(
    chat_model: BaseChatModel,
    repo: JobRepository,
    formatter: PostTextFormatter,
    poster_engine: PosterEngine,
    diversifier,
):
    """Compile a tool-using ReAct agent. State is persisted per-thread via the
    in-memory checkpointer — pass a stable `thread_id` (e.g. Telegram user_id)
    in the runnable config so each user gets their own conversation history.
    """
    tools = build_agent_tools(repo, formatter, poster_engine, diversifier)
    checkpointer = MemorySaver()
    return create_react_agent(
        model=chat_model,
        tools=tools,
        prompt=AGENT_SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )