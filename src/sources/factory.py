from __future__ import annotations

from typing import Sequence

from telethon import TelegramClient

from src.config.settings import SourceCfg

from .base import JobSource
from .telegram_channel import TelegramChannelSource


class UnknownSourceTypeError(ValueError):
    pass


def build_sources(
    source_cfgs: Sequence[SourceCfg],
    telethon_user_client: TelegramClient,
) -> list[JobSource]:
    """Factory: turn config entries into concrete JobSource adapters.

    To add a new source type:
      1. implement `JobSource` in src/sources/<your_source>.py
      2. add a branch here on `cfg.type`
      3. add an entry under `sources:` in config.yaml — no other code changes
    """
    sources: list[JobSource] = []
    for cfg in source_cfgs:
        if not cfg.enabled:
            continue

        if cfg.type == "telegram_channel":
            sources.append(
                TelegramChannelSource(
                    client=telethon_user_client,
                    name=cfg.name,
                    channels=cfg.channels,
                    fetch_limit_per_channel=cfg.fetch_limit_per_channel,
                )
            )
        else:
            raise UnknownSourceTypeError(
                f"Unknown source type: {cfg.type!r}. "
                f"Add a branch in src/sources/factory.py to handle it."
            )

    return sources