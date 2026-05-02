from __future__ import annotations

from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont


def load_font(path: str | Path, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(path), size)
    except (IOError, OSError):
        return ImageFont.load_default()


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Greedy word-wrap to fit `max_width` pixels."""
    if not text:
        return [""]
    words = text.split()
    lines: list[str] = []
    current = ""
    for w in words:
        candidate = f"{current} {w}".strip()
        cand_w = draw.textbbox((0, 0), candidate, font=font)[2]
        if cand_w <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def vertical_gradient(
    size: Tuple[int, int],
    color_top: Tuple[int, int, int],
    color_bottom: Tuple[int, int, int],
) -> Image.Image:
    """Render a top-to-bottom RGB linear gradient."""
    w, h = size
    img = Image.new("RGB", size, color_top)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(color_top[0] + (color_bottom[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bottom[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bottom[2] - color_top[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


def lighten(rgb: Tuple[int, int, int], amount: float = 0.85) -> Tuple[int, int, int]:
    """Mix the color with white by `amount` (0=white, 1=original)."""
    return tuple(int(c + (255 - c) * (1 - amount)) for c in rgb)  # type: ignore


def darken(rgb: Tuple[int, int, int], amount: float = 0.4) -> Tuple[int, int, int]:
    """Multiply rgb by amount (0=black, 1=original)."""
    return tuple(int(c * amount) for c in rgb)  # type: ignore


def to_unicode_bold(text: str) -> str:
    """Convert ASCII letters/digits to Unicode Sans-Serif Bold codepoints.

    The output uses real Unicode characters (not formatting markers), so it
    renders as bold on LinkedIn / X / Telegram / Slack — even when copy-pasted
    as plain text. Non-ASCII characters pass through unchanged.

    Example: "Google" -> "𝗚𝗼𝗼𝗴𝗹𝗲"
    """
    out = []
    for c in text:
        cp = ord(c)
        if 0x41 <= cp <= 0x5A:        # A-Z
            out.append(chr(cp - 0x41 + 0x1D5D4))
        elif 0x61 <= cp <= 0x7A:      # a-z
            out.append(chr(cp - 0x61 + 0x1D5EE))
        elif 0x30 <= cp <= 0x39:      # 0-9
            out.append(chr(cp - 0x30 + 0x1D7EC))
        else:
            out.append(c)
    return "".join(out)
