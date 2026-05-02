from __future__ import annotations

import logging
from typing import Sequence

from telethon import TelegramClient
from telethon.errors import FloodWaitError

from src.domain.job import RawJob, utc_now

from .base import JobSource

log = logging.getLogger(__name__)


class TelegramChannelSource(JobSource):
    """Reads the most recent messages from a list of Telegram channels via
    a pre-authenticated Telethon user client.

    The Telethon client lifecycle is owned by the caller (main.py). This
    class only borrows it.
    """

    def __init__(
        self,
        client: TelegramClient,
        name: str,
        channels: list[str],
        fetch_limit_per_channel: int = 5,
    ):
        self._client = client
        self.name = name
        self._channels = channels
        self._limit = fetch_limit_per_channel

    async def fetch(self) -> Sequence[RawJob]:
        if not self._client.is_connected():
            await self._client.connect()

        out: list[RawJob] = []
        for ch in self._channels:
            try:
                async for msg in self._client.iter_messages(ch, limit=self._limit):
                    text = (msg.message or "").strip()
                    if not text:
                        continue
                    # Use the channel's actual post date (not our fetch time) so
                    # the 5-day freshness filter and recency scorer correctly
                    # treat old posts as old, even when we just joined.
                    posted_at = msg.date or utc_now()
                    out.append(
                        RawJob(
                            source_type="telegram_channel",
                            source_name=self.name,
                            source_msg_id=f"{ch}/{msg.id}",
                            source_url=f"https://t.me/{ch}/{msg.id}",
                            raw_text=text,
                            fetched_at=posted_at,
                        )
                    )
            except FloodWaitError as e:
                # Telegram is asking us to back off. Stop this fetch cycle;
                # next scheduled run will retry. Don't sleep here — let the
                # scheduler's interval be the cooldown.
                log.warning("FloodWait on channel %s: wait %ss", ch, e.seconds)
                break
            except Exception as e:
                log.exception("Failed to fetch from channel %s: %s", ch, e)
                continue
        return out
