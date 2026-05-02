from __future__ import annotations

import logging
import random
from datetime import date
from itertools import cycle
from pathlib import Path
from typing import Iterator, Optional, Sequence

from src.config.settings import PosterCfg
from src.domain.job import Job

from .themes import (
    ClassicTheme,
    GradientATheme,
    GradientBTheme,
    PosterTheme,
    WhiteCleanTheme,
    WhiteDayXTheme,
)

log = logging.getLogger(__name__)


class ThemeRotator:
    """Picks the next theme + accent color per render. Two strategies:
       random:      uniform random theme + uniform random color
       round_robin: deterministic cycle through both lists
    """

    def __init__(
        self,
        themes: Sequence[PosterTheme],
        palette: Sequence[str],
        rotation: str = "random",
    ):
        if not themes:
            raise ValueError("ThemeRotator needs at least one enabled theme")
        if not palette:
            raise ValueError("ThemeRotator needs at least one palette color")
        self._themes = list(themes)
        self._palette = list(palette)
        self._rotation = rotation
        self._theme_cycle: Iterator[PosterTheme] = cycle(self._themes)
        self._color_cycle: Iterator[str] = cycle(self._palette)

    def next(self) -> tuple[PosterTheme, str]:
        if self._rotation == "round_robin":
            return next(self._theme_cycle), next(self._color_cycle)
        return random.choice(self._themes), random.choice(self._palette)


class PosterEngine:
    """Orchestrates: pick theme (rotator OR explicit by name) + color, render,
    return file path.

    The bot's button UI passes an explicit `theme_name` (so each button maps
    to a specific layout). The free-chat agent calls without a theme_name and
    gets a random/round-robin pick over enabled themes.
    """

    def __init__(
        self,
        themes_by_name: dict[str, PosterTheme],
        rotator: ThemeRotator,
        palette: Sequence[str],
        output_dir: Path,
    ):
        self._themes_by_name = themes_by_name
        self._rotator = rotator
        self._palette = list(palette)
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def render(self, job: Job, theme_name: Optional[str] = None) -> Path:
        if theme_name and theme_name in self._themes_by_name:
            theme = self._themes_by_name[theme_name]
            accent = random.choice(self._palette)
        else:
            theme, accent = self._rotator.next()
        filename = f"{job.content_hash[:12]}_{theme.name}.png"
        path = self._output_dir / filename
        log.info("rendering poster: theme=%s accent=%s -> %s", theme.name, accent, path)
        return theme.render(job, path, accent)

    def render_combined(
        self,
        jobs: list[Job],
        theme_name: str,
        out_filename_stem: str,
    ) -> Path:
        """Render one poster covering multiple companies. The theme must
        implement `render_multi` (white_dayx and white_clean do)."""
        if theme_name not in self._themes_by_name:
            raise ValueError(f"Unknown theme {theme_name!r} for combined render.")
        theme = self._themes_by_name[theme_name]
        accent = random.choice(self._palette)
        filename = f"{out_filename_stem}_{theme.name}.png"
        path = self._output_dir / filename
        log.info("rendering combined poster: theme=%s -> %s", theme.name, path)
        return theme.render_multi(jobs, path, accent)


def _instantiate_theme(name: str, tcfg, primary: str, secondary: str, day_cfg) -> PosterTheme:
    if name == "classic":
        if not tcfg.template:
            raise ValueError("classic theme requires `template` path in config")
        return ClassicTheme(tcfg.template, primary, secondary)
    if name == "gradient_a":
        return GradientATheme(primary, secondary)
    if name == "gradient_b":
        return GradientBTheme(primary, secondary)
    if name == "white_dayx":
        return WhiteDayXTheme(
            primary, secondary,
            start_date=date.fromisoformat(day_cfg.start_date),
            label=day_cfg.label,
        )
    if name == "white_clean":
        return WhiteCleanTheme(primary, secondary)
    raise ValueError(
        f"Unknown poster theme {name!r}. Add a class in "
        f"src/posters/themes.py and a branch in poster_engine._instantiate_theme."
    )


def build_poster_engine(cfg: PosterCfg) -> PosterEngine:
    """Factory: instantiate enabled themes from config and wire up engine."""
    primary = cfg.fonts["primary"]
    secondary = cfg.fonts["secondary"]

    themes_by_name: dict[str, PosterTheme] = {}
    enabled_themes: list[PosterTheme] = []
    for tcfg in cfg.themes:
        if not tcfg.enabled:
            continue
        theme = _instantiate_theme(tcfg.name, tcfg, primary, secondary, cfg.day_counter)
        themes_by_name[tcfg.name] = theme
        enabled_themes.append(theme)

    rotator = ThemeRotator(enabled_themes, cfg.palette, rotation=cfg.rotation)
    return PosterEngine(themes_by_name, rotator, cfg.palette, Path(cfg.output_dir))