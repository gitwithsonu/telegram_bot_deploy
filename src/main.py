"""Application entrypoint. Boots:
  • Telethon user client (reads channels via your account)
  • Telethon bot client (chat surface)
  • SQLite repo + scoring + extractor + poster engine
  • LangGraph chat agent
  • APScheduler running the ingestor pipeline

Run with:
    python -m src.main
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession

from src.agent.graph import build_agent
from src.bot.telegram_bot import TelegramBotFrontend
from src.config.settings import REPO_ROOT, get_config, get_secrets
from src.extractors.factory import build_agent_chat_model, build_extractor
from src.pipeline.ingestor import Ingestor
from src.pipeline.scheduler import IngestorScheduler
from src.posters.poster_engine import build_poster_engine
from src.posters.post_text import build_post_text_formatter
from src.repository.job_repo import JobRepository
from src.scoring.factory import build_diversifier, build_scorer
from src.sources.factory import build_sources

logging.basicConfig(
    format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
    level=logging.INFO,
)
# Quiet third-party loggers a bit.
logging.getLogger("telethon").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

log = logging.getLogger("main")


async def amain() -> None:
    cfg = get_config()
    secrets = get_secrets()

    data_dir = REPO_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # --- Telethon clients ---------------------------------------------------
    # User client: reads channels through your personal account.
    user_client = TelegramClient(
        StringSession(secrets.telegram_session_string),
        secrets.telegram_api_id,
        secrets.telegram_api_hash,
    )
    await user_client.connect()
    if not await user_client.is_user_authorized():
        raise RuntimeError(
            "Telethon user session not authorized. Generate a fresh "
            "TELEGRAM_SESSION_STRING via Telethon's StringSession login flow."
        )
    log.info("user client connected.")

    # Bot client: receives messages from the user, sends replies + posters.
    bot_session_path = str(data_dir / "bot")
    bot_client = TelegramClient(
        bot_session_path,
        secrets.telegram_api_id,
        secrets.telegram_api_hash,
    )
    await bot_client.start(bot_token=secrets.telegram_bot_token)
    log.info("bot client started.")

    # --- core components ----------------------------------------------------
    repo = JobRepository(cfg.app.db_path)
    sources = build_sources(cfg.sources, user_client)
    extractor = build_extractor(cfg.llm, secrets)
    scorer = build_scorer(cfg.scoring)
    diversifier = build_diversifier(cfg.scoring, scorer)
    poster_engine = build_poster_engine(cfg.poster)
    formatter = build_post_text_formatter(cfg.post_format)

    # --- pipeline -----------------------------------------------------------
    ingestor = Ingestor(
        sources=sources,
        extractor=extractor,
        scorer=scorer,
        repo=repo,
        app_cfg=cfg.app,
    )
    scheduler = IngestorScheduler(
        ingestor,
        interval_minutes=cfg.ingestor.interval_minutes,
        jitter_seconds=cfg.ingestor.jitter_seconds,
    )

    # --- agent --------------------------------------------------------------
    agent_chat = build_agent_chat_model(cfg.llm, secrets)
    agent = build_agent(agent_chat, repo, formatter, poster_engine, diversifier)

    # --- bot frontend -------------------------------------------------------
    frontend = TelegramBotFrontend(
        bot_client=bot_client,
        agent=agent,
        scheduler=scheduler,
        repo=repo,
        formatter=formatter,
        poster_engine=poster_engine,
        diversifier=diversifier,
        admin_ids=secrets.admin_user_ids,
    )
    await frontend.setup_commands()

    scheduler.start()
    log.info(
        "ready. provider=%s extractor=%s agent=%s | %d source(s), %d admin(s)",
        cfg.llm.provider,
        cfg.llm.extractor_model,
        cfg.llm.agent_model,
        len(sources),
        len(secrets.admin_user_ids),
    )

    try:
        await bot_client.run_until_disconnected()
    finally:
        scheduler.shutdown()
        await user_client.disconnect()
        await bot_client.disconnect()
        log.info("clean shutdown.")


def main() -> None:
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        log.info("interrupted by user.")


if __name__ == "__main__":
    main()