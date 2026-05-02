from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw

from src.domain.job import Job

from ._helpers import (
    darken,
    hex_to_rgb,
    lighten,
    load_font,
    vertical_gradient,
    wrap_text,
)


class PosterTheme(ABC):
    """Strategy pattern. Each theme renders a Job into a poster image at the
    given output path and returns the path back."""

    name: str

    @abstractmethod
    def render(self, job: Job, output_path: Path, accent_hex: str) -> Path:
        raise NotImplementedError

    def render_multi(self, jobs: list[Job], output_path: Path, accent_hex: str) -> Path:
        """Render a single poster covering multiple companies. Override in
        themes that support a list of jobs (white_dayx, white_clean). Themes
        like `classic` (template-based, single-company layout) leave this
        unimplemented and the bot UI doesn't expose them in the multi flow.
        """
        raise NotImplementedError(
            f"Theme {self.name!r} does not support multi-company posters."
        )


# -----------------------------------------------------------------------------
# White-background "minimalist" themes.
# Just CompanyName + "is Hiring" centered on a white canvas. Day counter is
# a tiny series tag ("Day X of Hidden Jobs") in the top-left for white_dayx.
# -----------------------------------------------------------------------------
class _WhiteThemeBase(PosterTheme):
    SIZE = (1080, 1080)

    def __init__(self, font_primary: str, font_secondary: str):
        self._font_primary = font_primary
        self._font_secondary = font_secondary

    def _draw_corner_label(self, draw: ImageDraw.ImageDraw, accent: tuple) -> None:
        """No-op by default; subclasses override to add a series tag."""
        return

    def render(self, job: Job, output_path: Path, accent_hex: str) -> Path:
        accent = hex_to_rgb(accent_hex)
        img = Image.new("RGB", self.SIZE, "white")
        draw = ImageDraw.Draw(img)

        self._draw_corner_label(draw, accent)

        company_font = load_font(self._font_primary, 130)
        subtitle_font = load_font(self._font_secondary, 70)

        max_w = self.SIZE[0] - 120
        name_lines = wrap_text(draw, job.company_name, company_font, max_width=max_w)
        line_h = company_font.getbbox("Ag")[3] + 12
        block_h = len(name_lines) * line_h

        subtitle = "is Hiring"
        sub_h = subtitle_font.getbbox(subtitle)[3] + 8

        total_h = block_h + 40 + sub_h
        y0 = (self.SIZE[1] - total_h) // 2

        for i, line in enumerate(name_lines):
            line_w = company_font.getbbox(line)[2]
            x = (self.SIZE[0] - line_w) // 2
            draw.text((x, y0 + i * line_h), line, fill="black", font=company_font)

        sub_w = subtitle_font.getbbox(subtitle)[2]
        sub_x = (self.SIZE[0] - sub_w) // 2
        sub_y = y0 + block_h + 40
        draw.text((sub_x, sub_y), subtitle, fill=accent, font=subtitle_font)

        img.save(output_path)
        return output_path

    def render_multi(self, jobs: list[Job], output_path: Path, accent_hex: str) -> Path:
        accent = hex_to_rgb(accent_hex)
        img = Image.new("RGB", self.SIZE, "white")
        draw = ImageDraw.Draw(img)

        self._draw_corner_label(draw, accent)

        # Pick a font size that fits all company names (longest one wins).
        max_w = self.SIZE[0] - 120
        font_size = 84
        while font_size >= 36:
            f = load_font(self._font_primary, font_size)
            if all(f.getbbox(j.company_name)[2] <= max_w for j in jobs):
                break
            font_size -= 6
        company_font = load_font(self._font_primary, font_size)
        subtitle_font = load_font(self._font_secondary, 60)

        line_h = company_font.getbbox("Ag")[3] + 22
        block_h = len(jobs) * line_h
        subtitle = "are Hiring" if len(jobs) > 1 else "is Hiring"
        sub_h = subtitle_font.getbbox(subtitle)[3] + 8

        total_h = block_h + 50 + sub_h
        y0 = (self.SIZE[1] - total_h) // 2

        for i, j in enumerate(jobs):
            name = j.company_name
            line_w = company_font.getbbox(name)[2]
            x = (self.SIZE[0] - line_w) // 2
            draw.text((x, y0 + i * line_h), name, fill="black", font=company_font)

        sub_w = subtitle_font.getbbox(subtitle)[2]
        sub_x = (self.SIZE[0] - sub_w) // 2
        sub_y = y0 + block_h + 50
        draw.text((sub_x, sub_y), subtitle, fill=accent, font=subtitle_font)

        img.save(output_path)
        return output_path


class WhiteDayXTheme(_WhiteThemeBase):
    """White minimalist + 'Day X of Hidden Jobs' series tag in the top-left."""

    name = "white_dayx"

    def __init__(
        self,
        font_primary: str,
        font_secondary: str,
        start_date: date,
        label: str,
    ):
        super().__init__(font_primary, font_secondary)
        self._start_date = start_date
        self._label = label

    def _day_n(self) -> int:
        return max(1, (date.today() - self._start_date).days + 1)

    def _draw_corner_label(self, draw, accent):
        small = load_font(self._font_secondary, 30)
        text = self._label.format(n=self._day_n())
        draw.text((50, 50), text, fill=accent, font=small)
        # subtle accent underline
        draw.rectangle([(50, 92), (50 + 240, 96)], fill=accent)


class WhiteCleanTheme(_WhiteThemeBase):
    """Same layout as WhiteDayXTheme but without the series tag."""

    name = "white_clean"


# -----------------------------------------------------------------------------


# -----------------------------------------------------------------------------
# Classic theme — uses the existing hiring_template.png from the old project.
# Coordinates are tuned for that template; replace the template if you redesign.
# -----------------------------------------------------------------------------
class ClassicTheme(PosterTheme):
    name = "classic"

    def __init__(self, template_path: str, font_primary: str, font_secondary: str):
        self._template_path = template_path
        self._font_primary = font_primary
        self._font_secondary = font_secondary

    def render(self, job: Job, output_path: Path, accent_hex: str) -> Path:
        img = Image.open(self._template_path).convert("RGB")
        draw = ImageDraw.Draw(img)

        company_font = load_font(self._font_primary, 70)
        body_font = load_font(self._font_secondary, 27)

        # company name: centered around (90, 105), wraps at 560px
        name_lines = wrap_text(draw, job.company_name, company_font, max_width=560)
        sample_bbox = draw.textbbox((0, 0), "Ag", font=company_font)
        line_height = sample_bbox[3] - sample_bbox[1] + 5
        total_height = line_height * len(name_lines)
        y0 = 105 - total_height // 2
        for i, line in enumerate(name_lines):
            draw.text((90, y0 + i * line_height), line, fill=accent_hex, font=company_font)

        coords = {
            "package": (150, 410),
            "role": (150, 518),
            "yoe": (150, 637),
            "location": (150, 745),
        }
        draw.text(coords["package"], job.ctc or "Not specified", fill="black", font=body_font)
        draw.text(coords["role"], job.job_title, fill="black", font=body_font)
        draw.text(coords["yoe"], job.yoe_text or "Open", fill="black", font=body_font)
        draw.text(coords["location"], job.location or "Not specified", fill="black", font=body_font)

        img.save(output_path)
        return output_path


# -----------------------------------------------------------------------------
# Gradient A — programmatic vertical gradient (white -> light accent), bold
# header, large company name, body details below.
# -----------------------------------------------------------------------------
class GradientATheme(PosterTheme):
    name = "gradient_a"
    SIZE = (1080, 1080)

    def __init__(self, font_primary: str, font_secondary: str):
        self._font_primary = font_primary
        self._font_secondary = font_secondary

    def render(self, job: Job, output_path: Path, accent_hex: str) -> Path:
        accent = hex_to_rgb(accent_hex)
        bg_top = (255, 255, 255)
        bg_bottom = lighten(accent, amount=0.5)
        img = vertical_gradient(self.SIZE, bg_top, bg_bottom)
        draw = ImageDraw.Draw(img)

        header_font = load_font(self._font_secondary, 38)
        company_font = load_font(self._font_primary, 96)
        title_font = load_font(self._font_secondary, 44)
        body_font = load_font(self._font_secondary, 32)

        # Header strap
        draw.rectangle([(0, 60), (self.SIZE[0], 130)], fill=accent)
        draw.text((60, 78), "WE'RE HIRING", fill="white", font=header_font)

        # Company name
        name_lines = wrap_text(draw, job.company_name, company_font, max_width=960)
        y = 220
        for line in name_lines:
            draw.text((60, y), line, fill=darken(accent, 0.6), font=company_font)
            y += company_font.getbbox(line)[3] + 10

        # Role
        y += 20
        for line in wrap_text(draw, job.job_title, title_font, max_width=960):
            draw.text((60, y), line, fill="black", font=title_font)
            y += title_font.getbbox(line)[3] + 6

        # Body details
        y += 40
        rows = [
            ("Experience", job.yoe_text or "Open"),
            ("CTC",        job.ctc or "Not specified"),
            ("Location",   job.location or "Not specified"),
        ]
        for label, value in rows:
            draw.text((60, y), f"{label}:", fill=darken(accent, 0.5), font=body_font)
            draw.text((280, y), value, fill="black", font=body_font)
            y += body_font.getbbox("Ag")[3] + 18

        # Footer strap
        draw.rectangle([(0, self.SIZE[1] - 70), self.SIZE], fill=accent)

        img.save(output_path)
        return output_path


# -----------------------------------------------------------------------------
# Gradient B — dark card with accent side stripe. Different visual rhythm.
# -----------------------------------------------------------------------------
class GradientBTheme(PosterTheme):
    name = "gradient_b"
    SIZE = (1080, 1080)

    def __init__(self, font_primary: str, font_secondary: str):
        self._font_primary = font_primary
        self._font_secondary = font_secondary

    def render(self, job: Job, output_path: Path, accent_hex: str) -> Path:
        accent = hex_to_rgb(accent_hex)
        bg_top = darken(accent, 0.15)
        bg_bottom = darken(accent, 0.35)
        img = vertical_gradient(self.SIZE, bg_top, bg_bottom)
        draw = ImageDraw.Draw(img)

        # Accent left stripe
        draw.rectangle([(0, 0), (24, self.SIZE[1])], fill=accent)

        header_font = load_font(self._font_secondary, 32)
        company_font = load_font(self._font_primary, 88)
        title_font = load_font(self._font_secondary, 42)
        body_font = load_font(self._font_secondary, 30)

        draw.text((80, 90), "HIRING ALERT", fill=lighten(accent, 0.95), font=header_font)

        # Company name (large, light)
        y = 170
        for line in wrap_text(draw, job.company_name, company_font, max_width=920):
            draw.text((80, y), line, fill="white", font=company_font)
            y += company_font.getbbox(line)[3] + 8

        # Divider
        y += 10
        draw.rectangle([(80, y), (260, y + 6)], fill=accent)
        y += 30

        # Role
        for line in wrap_text(draw, job.job_title, title_font, max_width=920):
            draw.text((80, y), line, fill=lighten(accent, 0.9), font=title_font)
            y += title_font.getbbox(line)[3] + 8

        # Body
        y += 30
        rows = [
            ("Experience", job.yoe_text or "Open"),
            ("CTC",        job.ctc or "Not specified"),
            ("Location",   job.location or "Not specified"),
        ]
        for label, value in rows:
            draw.text((80, y), label.upper(), fill=accent, font=body_font)
            draw.text((340, y), value, fill="white", font=body_font)
            y += body_font.getbbox("Ag")[3] + 22

        img.save(output_path)
        return output_path
