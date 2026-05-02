from __future__ import annotations

import html
import logging
import random
import secrets as _secrets
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence

from langchain_core.messages import HumanMessage, ToolMessage
from telethon import Button, TelegramClient, events
from telethon.tl.functions.bots import SetBotCommandsRequest
from telethon.tl.types import BotCommand, BotCommandScopeDefault

from src.agent.tools import POSTER_PATH_SENTINEL
from src.domain.job import Job
from src.pipeline.scheduler import IngestorScheduler
from src.posters.poster_engine import PosterEngine
from src.posters.post_text import PostTextFormatter
from src.repository.job_repo import JobRepository

log = logging.getLogger(__name__)


# --- Callback-data prefixes (Telegram limits callback_data to 64 bytes) ---
CB_TOP = "top"
CB_JOB = "job:"
CB_POST = "post:"
CB_POSTER = "poster:"   # format: poster:<theme_name>:<hash16>
CB_RAND5 = "rand5"      # generate a fresh Random-5 selection
CB_PMUL = "pmul:"       # combined poster: pmul:<theme>:<rand_id>

# --- Poster theme bindings (button label -> theme name in PosterEngine) ---
POSTER_BUTTONS = [
    ("🖼 Poster 1", "white_dayx"),
    ("🖼 Poster 2", "classic"),
    ("🖼 Poster 3", "white_clean"),
]
# In the multi-company (Random 5) flow we drop the template-based Poster 2
# because the existing template has only one company slot.
POSTER_BUTTONS_MULTI = [
    ("🖼 Poster 1 (5 cos)", "white_dayx"),
    ("🖼 Poster 3 (5 cos)", "white_clean"),
]

TOP_N = 20
HASH_LEN = 16
RANDOM5_CACHE_MAX = 100   # bounded so memory doesn't grow unbounded


WELCOME = (
    "Hey! I'm your job-curator bot.\n\n"
    "Tap the menu (☰) below or use:\n"
    "  /top        — Top 20 (10 prestige + 10 recent)\n"
    "  /random5    — 5 random jobs as one combined post\n"
    "  /ingest_now — Force a fetch right now\n"
    "  /stats      — DB & scheduler stats\n\n"
    "You can also just chat: \"any TCS jobs?\", \"product roles\"."
)


# -----------------------------------------------------------------------------

class TelegramBotFrontend:
    """Two surfaces:
       1. Structured (button-driven, no LLM cost):
          /top → numbered list with bold company names + score + post date
              → tap N → post text (with Unicode-bold company name) ready to copy
              → 3 poster buttons map to specific themes (white_dayx /
                classic / white_clean)
       2. Free chat: anything else goes to the LangGraph agent.
    """

    def __init__(
        self,
        bot_client: TelegramClient,
        agent,
        scheduler: IngestorScheduler,
        repo: JobRepository,
        formatter: PostTextFormatter,
        poster_engine: PosterEngine,
        diversifier,
        admin_ids: Sequence[int],
    ):
        self._bot = bot_client
        self._agent = agent
        self._scheduler = scheduler
        self._repo = repo
        self._formatter = formatter
        self._poster_engine = poster_engine
        self._diversifier = diversifier
        self._admin_ids = set(admin_ids)
        # rand_id -> [content_hash, ...]  (for Random-5 multi-poster lookups)
        self._random5_cache: OrderedDict[str, list[str]] = OrderedDict()
        self._register_handlers()

    # ---------- public lifecycle ----------

    async def setup_commands(self) -> None:
        try:
            await self._bot(SetBotCommandsRequest(
                scope=BotCommandScopeDefault(),
                lang_code="en",
                commands=[
                    BotCommand(command="start", description="Welcome / help"),
                    BotCommand(command="top", description="Top 20 fresh jobs (10 prestige + 10 recent)"),
                    BotCommand(command="random5", description="5 random jobs as one combined post"),
                    BotCommand(command="ingest_now", description="Fetch latest jobs now"),
                    BotCommand(command="stats", description="DB and scheduler stats"),
                ],
            ))
            log.info("bot command menu registered.")
        except Exception:
            log.exception("failed to register bot command menu (non-fatal).")

    # ---------- handlers ----------

    def _is_authorized(self, sender_id: int | None) -> bool:
        if not self._admin_ids:
            return True
        return sender_id in self._admin_ids

    def _register_handlers(self) -> None:
        @self._bot.on(events.NewMessage())
        async def _on_msg(event):
            if not self._is_authorized(event.sender_id):
                return
            text = (event.raw_text or "").strip()
            if not text:
                return
            try:
                if text.startswith("/"):
                    await self._handle_command(event, text)
                else:
                    await self._handle_chat(event, text)
            except Exception:
                log.exception("error on message from %s", event.sender_id)
                await event.respond("Something broke. Check logs.")

        @self._bot.on(events.CallbackQuery())
        async def _on_cb(event):
            if not self._is_authorized(event.sender_id):
                return
            try:
                await self._handle_callback(event)
            except Exception:
                log.exception("error on callback from %s", event.sender_id)
                await event.answer("Something broke.", alert=True)

    async def _handle_command(self, event, text: str) -> None:
        cmd = text.split(maxsplit=1)[0].lower()
        if cmd == "/start":
            await event.respond(WELCOME)
        elif cmd in ("/top", "/jobs"):
            await self._send_top_list(event)
        elif cmd == "/random5":
            await self._send_random5(event)
        elif cmd == "/ingest_now":
            await event.respond("Fetching now… can take 10-60s.")
            stats = await self._scheduler.trigger_now()
            await event.respond(f"Done.\n{_fmt_stats(stats)}")
            await self._send_top_list(event)
        elif cmd == "/stats":
            await event.respond(self._build_stats_text())
        else:
            await event.respond("Unknown command. Try /start.")

    async def _handle_callback(self, event) -> None:
        data = event.data.decode()
        if data == CB_TOP:
            await self._send_top_list(event)
            await event.answer()
            return
        if data == CB_RAND5:
            await self._send_random5(event)
            return
        if data.startswith(CB_JOB):
            await self._send_post(event, data[len(CB_JOB):])
            return
        if data.startswith(CB_POST):
            await self._send_post(event, data[len(CB_POST):])
            return
        if data.startswith(CB_POSTER):
            rest = data[len(CB_POSTER):]
            parts = rest.split(":", 1)
            if len(parts) != 2:
                await event.answer("Bad poster callback.", alert=True)
                return
            theme_name, hash_prefix = parts
            await self._send_poster(event, hash_prefix, theme_name)
            return
        if data.startswith(CB_PMUL):
            rest = data[len(CB_PMUL):]
            parts = rest.split(":", 1)
            if len(parts) != 2:
                await event.answer("Bad combined-poster callback.", alert=True)
                return
            theme_name, rand_id = parts
            await self._send_combined_poster(event, rand_id, theme_name)
            return
        await event.answer("Unknown action.", alert=True)

    # ---------- structured flows ----------

    async def _send_top_list(self, event) -> None:
        # Pull a wide pool. Top 10 = tier-diversified (prestige weighted).
        # Bottom 10 = same pool sorted by recency (NO prestige judgment) so
        # smaller / unknown companies that posted recently aren't lost.
        pool = self._repo.top_n_today(n=200)
        if not pool:
            await event.respond(
                "No fresh jobs in the database. Hit /ingest_now to fetch."
            )
            return

        top_10 = self._diversifier.diversify(pool, n=10)
        top_hashes = {j.content_hash for j in top_10}
        rest = sorted(
            (j for j in pool if j.content_hash not in top_hashes),
            key=lambda j: j.fetched_at,
            reverse=True,
        )
        bottom_10 = rest[:10]
        jobs = top_10 + bottom_10

        parts = [f"📋 <b>Top {len(jobs)} fresh jobs</b>", ""]
        if top_10:
            parts.append("<b>🏆 Diversified picks (1-10):</b>")
            parts.append("")
            for i, j in enumerate(top_10, 1):
                parts.append(self._format_listing_entry(i, j))
                parts.append("")
        if bottom_10:
            parts.append("<b>🆕 Most recent (11-20, broader companies):</b>")
            parts.append("")
            for i, j in enumerate(bottom_10, 11):
                parts.append(self._format_listing_entry(i, j))
                parts.append("")

        # Number-grid: 5 buttons per row.
        rows: list[list[Button]] = []
        row: list[Button] = []
        for i, j in enumerate(jobs, 1):
            row.append(Button.inline(str(i), f"{CB_JOB}{j.content_hash[:HASH_LEN]}".encode()))
            if len(row) == 5:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([
            Button.inline("🎲 Random 5", CB_RAND5.encode()),
            Button.inline("🔄 Refresh", CB_TOP.encode()),
        ])

        await event.respond("\n".join(parts), buttons=rows, parse_mode="html")

    async def _send_post(self, event, hash_prefix: str) -> None:
        job = self._repo.find_by_hash_prefix(hash_prefix)
        if job is None:
            await event.answer("Job not found.", alert=True)
            return

        post_text = self._formatter.render(job)
        rows = self._poster_button_rows(job)
        # Plain text — no markdown, no <pre>. Unicode bold in the template
        # already makes the company name visually bold AND survives copy-paste.
        await event.respond(post_text, buttons=rows)
        await event.answer("Long-press the post to copy.")

    async def _send_poster(self, event, hash_prefix: str, theme_name: str) -> None:
        job = self._repo.find_by_hash_prefix(hash_prefix)
        if job is None:
            await event.answer("Job not found.", alert=True)
            return

        path = self._poster_engine.render(job, theme_name=theme_name)
        self._repo.mark_seen(job.content_hash)

        rows = self._poster_button_rows(job)
        await event.respond(file=str(path), buttons=rows)
        await event.answer(f"Poster ({theme_name}) ready.")

    # ---------- Random 5 (combined view) ----------

    async def _send_random5(self, event) -> None:
        pool = self._repo.top_n_today(n=200)
        if len(pool) < 5:
            await event.respond(
                f"Need at least 5 fresh jobs ({len(pool)} available). Run /ingest_now."
            )
            return

        picks = random.sample(pool, 5)
        rand_id = _secrets.token_urlsafe(6)
        self._random5_cache[rand_id] = [j.content_hash for j in picks]
        # Bounded LRU eviction
        while len(self._random5_cache) > RANDOM5_CACHE_MAX:
            self._random5_cache.popitem(last=False)

        post_text = self._formatter.render_combined(picks)
        rows = self._multi_poster_button_rows(rand_id)

        await event.respond(post_text, buttons=rows)
        await event.answer("Long-press the post to copy.")

    async def _send_combined_poster(self, event, rand_id: str, theme_name: str) -> None:
        hashes = self._random5_cache.get(rand_id)
        if not hashes:
            await event.answer(
                "This selection expired. Tap '🎲 Random 5' again.", alert=True
            )
            return
        jobs = [self._repo.get_by_hash(h) for h in hashes]
        jobs = [j for j in jobs if j is not None]
        if not jobs:
            await event.answer("Jobs not found in DB anymore.", alert=True)
            return

        path = self._poster_engine.render_combined(
            jobs, theme_name=theme_name, out_filename_stem=f"random5_{rand_id}"
        )

        rows = self._multi_poster_button_rows(rand_id)
        await event.respond(file=str(path), buttons=rows)
        await event.answer(f"Multi-company poster ({theme_name}) ready.")

    def _multi_poster_button_rows(self, rand_id: str) -> list[list[Button]]:
        poster_row = [
            Button.inline(label, f"{CB_PMUL}{theme}:{rand_id}".encode())
            for label, theme in POSTER_BUTTONS_MULTI
        ]
        return [
            poster_row,
            [
                Button.inline("🎲 New Random 5", CB_RAND5.encode()),
                Button.inline("🔙 Top 20", CB_TOP.encode()),
            ],
        ]

    # ---------- formatting ----------

    def _format_listing_entry(self, idx: int, j: Job) -> str:
        company = html.escape(j.company_name)
        title = html.escape(j.job_title)
        loc = html.escape(j.location or "N/A")
        yoe = html.escape(j.yoe_text or "Open")
        ctc = html.escape(j.ctc or "N/A")
        score = f"{j.score:.2f}" if j.score is not None else "—"
        date_str = j.fetched_at.strftime("%d %b")
        return (
            f"{idx}. <b>{company}</b> — {title}\n"
            f"   📍 {loc} | 💼 {yoe} | 💰 {ctc}\n"
            f"   ⭐ {score} | 📅 {date_str}"
        )

    def _poster_button_rows(self, job: Job) -> list[list[Button]]:
        h = job.content_hash[:HASH_LEN]
        poster_row = [
            Button.inline(label, f"{CB_POSTER}{theme}:{h}".encode())
            for label, theme in POSTER_BUTTONS
        ]
        return [
            poster_row,
            [
                Button.inline("📝 Get Post Again", f"{CB_POST}{h}".encode()),
                Button.inline("🔙 Top 20", CB_TOP.encode()),
            ],
        ]

    # ---------- stats ----------

    def _build_stats_text(self) -> str:
        total = self._repo.count()
        last_24h = self._repo.count_since(
            datetime.now(tz=timezone.utc) - timedelta(hours=24)
        )
        fresh_pool = len(self._repo.top_n_today(n=200, include_seen=True))

        last_run = self._scheduler.last_run_at
        if last_run:
            mins_ago = int((datetime.now(tz=timezone.utc) - last_run).total_seconds() / 60)
            last_run_str = f"{mins_ago} min ago ({last_run.strftime('%H:%M UTC')})"
        else:
            last_run_str = "never (waiting for first scheduled tick)"

        stats_str = ""
        if self._scheduler.last_run_stats:
            stats_str = f"\nLast ingest stats: {self._scheduler.last_run_stats}"

        return (
            f"📊 Stats\n"
            f"  Total jobs in DB: {total}\n"
            f"  Added in last 24h: {last_24h}\n"
            f"  Fresh pool (within freshness window): {fresh_pool}\n"
            f"  Last ingest: {last_run_str}"
            f"{stats_str}"
        )

    # ---------- agent free-chat ----------

    async def _handle_chat(self, event, text: str) -> None:
        config = {"configurable": {"thread_id": str(event.sender_id)}}
        response = await self._agent.ainvoke(
            {"messages": [HumanMessage(content=text)]},
            config=config,
        )
        messages = response.get("messages", [])

        # If the agent generated a LinkedIn post via the tool, send THAT raw
        # (plain text — Unicode bold in the template handles styling).
        post_text = _new_post_text(messages)
        if post_text:
            await event.respond(post_text)
        else:
            final = messages[-1] if messages else None
            reply_text = getattr(final, "content", "") if final is not None else ""
            if isinstance(reply_text, list):
                reply_text = "".join(
                    b.get("text", "") for b in reply_text if isinstance(b, dict)
                )
            if reply_text:
                await event.respond(reply_text)

        for path in _new_poster_paths(messages):
            try:
                await self._bot.send_file(event.chat_id, path)
            except Exception:
                log.exception("failed to send poster %s", path)


# -----------------------------------------------------------------------------
# helpers
# -----------------------------------------------------------------------------

def _fmt_stats(stats: dict) -> str:
    return "\n".join(f"  {k}: {v}" for k, v in stats.items())


def _new_post_text(messages: Iterable) -> str | None:
    """Walk back to the most recent user message; return the most recent
    LinkedIn post tool output (raw text) if any. We bypass the agent's prose
    so newbies can copy-paste blindly without 'Here are the details' clutter.
    """
    for m in reversed(list(messages)):
        if isinstance(m, HumanMessage):
            return None
        if isinstance(m, ToolMessage):
            content = m.content if isinstance(m.content, str) else str(m.content)
            if content and not content.startswith(POSTER_PATH_SENTINEL):
                first = content.lstrip().split("\n", 1)[0]
                if any(emo in first for emo in ("🚀", "🏢", "📢", "🔥")):
                    return content
    return None


def _new_poster_paths(messages: Iterable) -> list[str]:
    paths: list[str] = []
    for m in reversed(list(messages)):
        if isinstance(m, HumanMessage):
            break
        if isinstance(m, ToolMessage):
            content = m.content if isinstance(m.content, str) else str(m.content)
            if content.startswith(POSTER_PATH_SENTINEL):
                paths.append(content[len(POSTER_PATH_SENTINEL):])
    return list(reversed(paths))
