"""Render cinematic 1080x1920 30fps Hindi AI Stories YouTube Shorts via Pillow + FFmpeg."""

from __future__ import annotations

import math
import os
import random
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH = 1080
HEIGHT = 1920
BG_WIDTH = 1200
BG_HEIGHT = 2133
FPS = 30

# Rich futuristic sci-fi palettes for each story mood
PALETTES: dict[str, dict[str, tuple[int, int, int]]] = {
    "cyber_blue": {
        "top": (6, 14, 38),
        "mid": (10, 38, 86),
        "bot": (5, 16, 42),
        "accent": (0, 224, 255),
        "accent2": (86, 128, 255),
        "glow": (0, 180, 255),
    },
    "indigo_pulse": {
        "top": (12, 10, 38),
        "mid": (38, 22, 92),
        "bot": (10, 12, 34),
        "accent": (162, 120, 255),
        "accent2": (64, 200, 255),
        "glow": (128, 88, 255),
    },
    "crimson_alert": {
        "top": (28, 6, 18),
        "mid": (82, 16, 42),
        "bot": (20, 6, 18),
        "accent": (255, 78, 120),
        "accent2": (255, 152, 72),
        "glow": (255, 58, 98),
    },
    "violet_mystery": {
        "top": (18, 6, 36),
        "mid": (64, 18, 96),
        "bot": (14, 8, 32),
        "accent": (222, 108, 255),
        "accent2": (96, 165, 255),
        "glow": (196, 78, 255),
    },
    "amber_dawn": {
        "top": (28, 14, 8),
        "mid": (86, 42, 16),
        "bot": (20, 12, 14),
        "accent": (255, 194, 76),
        "accent2": (255, 118, 72),
        "glow": (255, 168, 52),
    },
    "emerald_hope": {
        "top": (6, 26, 24),
        "mid": (14, 72, 62),
        "bot": (6, 22, 24),
        "accent": (56, 242, 186),
        "accent2": (86, 196, 255),
        "glow": (36, 220, 166),
    },
}


def find_hindi_font(bold: bool = True) -> str:
    """Locate a Devanagari-capable font on Linux/Ubuntu runners."""
    bold_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.otf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Regular.otf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
    ]
    candidates = bold_candidates if bold else reg_candidates
    for path in candidates:
        if Path(path).exists():
            return path
    raise FileNotFoundError(
        "No Devanagari font found. Install fonts-noto-core (Noto Sans Devanagari)."
    )


def find_latin_font(bold: bool = True) -> str:
    """Locate a clean Latin/Unicode font for English words, handles, and bullets."""
    bold_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    for path in (bold_candidates if bold else reg_candidates):
        if Path(path).exists():
            return path
    return find_hindi_font(bold=bold)


def strip_emojis(text: str) -> str:
    """Remove emoji/pictograph codepoints that outline fonts cannot draw cleanly."""
    import re

    emoji_re = re.compile(
        "["
        "\U0001F000-\U0001FFFF"
        "\U00002600-\U000027BF"
        "\U0000FE00-\U0000FE0F"
        "\U0000200D"
        "]+",
        flags=re.UNICODE,
    )
    cleaned = emoji_re.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _is_devanagari(ch: str) -> bool:
    code = ord(ch)
    return (0x0900 <= code <= 0x097F) or (0xA8E0 <= code <= 0xA8FF) or code == 0x200C


def _split_runs(text: str) -> list[tuple[str, bool]]:
    """Split text into contiguous (segment, is_devanagari) runs; spaces attach to current run."""
    runs: list[tuple[str, bool]] = []
    if not text:
        return runs
    cur_chars: list[str] = []
    cur_deva: bool | None = None
    for ch in text:
        if ch.isspace() or ch in "।,?!:;—–-'\"()":
            # Attach Devanagari danda strictly to Devanagari; spaces/punct follow current script
            if ch == "।" or cur_deva is None:
                is_deva = True if ch == "।" else (cur_deva if cur_deva is not None else False)
            else:
                is_deva = cur_deva
        else:
            is_deva = _is_devanagari(ch)

        if cur_deva is None:
            cur_deva = is_deva
            cur_chars.append(ch)
        elif is_deva == cur_deva:
            cur_chars.append(ch)
        else:
            runs.append(("".join(cur_chars), cur_deva))
            cur_deva = is_deva
            cur_chars = [ch]
    if cur_chars and cur_deva is not None:
        runs.append(("".join(cur_chars), cur_deva))
    return runs


def _measure_mixed(
    draw: ImageDraw.ImageDraw,
    text: str,
    deva_font: ImageFont.FreeTypeFont,
    latin_font: ImageFont.FreeTypeFont,
) -> tuple[float, int, int]:
    """Return (advance_width, min_top_offset, max_bottom_offset) for mixed-script text."""
    total_w = 0.0
    min_top = 0
    max_bot = 0
    first = True
    for seg, is_deva in _split_runs(text):
        font = deva_font if is_deva else latin_font
        total_w += draw.textlength(seg, font=font)
        bb = draw.textbbox((0, 0), seg, font=font)
        if first:
            min_top, max_bot = bb[1], bb[3]
            first = False
        else:
            min_top = min(min_top, bb[1])
            max_bot = max(max_bot, bb[3])
    return total_w, min_top, max_bot


def _draw_mixed(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    deva_font: ImageFont.FreeTypeFont,
    latin_font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
) -> None:
    x, y = xy
    for seg, is_deva in _split_runs(text):
        font = deva_font if is_deva else latin_font
        draw.text((x, y), seg, font=font, fill=fill)
        x += draw.textlength(seg, font=font)


def _lerp_color(
    c1: tuple[int, int, int], c2: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _make_vertical_gradient(
    w: int,
    h: int,
    top: tuple[int, int, int],
    mid: tuple[int, int, int],
    bot: tuple[int, int, int],
) -> Image.Image:
    # Draw at 1px width and resize smoothly for instant speed
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    for y in range(h):
        t = y / max(1, h - 1)
        if t < 0.48:
            c = _lerp_color(top, mid, t / 0.48)
        else:
            c = _lerp_color(mid, bot, (t - 0.48) / 0.52)
        px[0, y] = c
    return strip.resize((w, h), Image.Resampling.BILINEAR)


def _add_radial_glow(
    base: Image.Image,
    center: tuple[int, int],
    radius: int,
    color: tuple[int, int, int],
    intensity: int = 125,
) -> Image.Image:
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    cx, cy = center
    steps = 16
    for i in range(steps, 0, -1):
        frac = i / steps
        r = int(radius * frac)
        alpha = int(intensity * ((1.0 - frac) ** 1.7 + 0.08) * 0.28)
        draw.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            fill=(color[0], color[1], color[2], min(255, alpha)),
        )
    layer = layer.filter(ImageFilter.GaussianBlur(radius=max(12, radius // 8)))
    return Image.alpha_composite(base, layer)


def render_scene_background(
    mood: str,
    seed: int,
    out_path: Path,
    size: tuple[int, int] = (BG_WIDTH, BG_HEIGHT),
) -> Path:
    """Create a rich sci-fi neural-network artwork PNG for a single scene."""
    w, h = size
    pal = PALETTES.get(mood, PALETTES["cyber_blue"])
    rng = random.Random(seed)

    base = _make_vertical_gradient(w, h, pal["top"], pal["mid"], pal["bot"]).convert("RGBA")

    # Ambient nebula glow orbs
    base = _add_radial_glow(
        base,
        (int(w * rng.uniform(0.25, 0.75)), int(h * rng.uniform(0.22, 0.40))),
        int(w * 0.62),
        pal["glow"],
        intensity=165,
    )
    base = _add_radial_glow(
        base,
        (int(w * rng.uniform(0.15, 0.85)), int(h * rng.uniform(0.62, 0.84))),
        int(w * 0.50),
        pal["accent2"],
        intensity=110,
    )

    # Futuristic perspective grid at the bottom
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grid)
    horizon_y = int(h * 0.73)
    accent = pal["accent"]
    for i in range(1, 14):
        frac = (i / 13.0) ** 1.85
        y = int(horizon_y + frac * (h - horizon_y))
        alpha = int(14 + frac * 54)
        gdraw.line([(0, y), (w, y)], fill=(accent[0], accent[1], accent[2], alpha), width=2)
    vp_x = w // 2
    for j in range(-9, 10):
        bx = int(vp_x + j * (w * 0.16))
        gdraw.line(
            [(vp_x, horizon_y), (bx, h)],
            fill=(accent[0], accent[1], accent[2], 32),
            width=2,
        )
    # Horizon beam line
    gdraw.line(
        [(0, horizon_y), (w, horizon_y)],
        fill=(accent[0], accent[1], accent[2], 95),
        width=3,
    )
    base = Image.alpha_composite(base, grid)

    # Glowing AI core concentric orbital rings in upper half
    rings = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rings)
    core_x = int(w * 0.5 + rng.uniform(-70, 70))
    core_y = int(h * 0.28 + rng.uniform(-35, 35))
    for k, rad in enumerate([130, 210, 295, 390]):
        alpha = max(18, 95 - k * 18)
        rdraw.ellipse(
            (core_x - rad, core_y - rad, core_x + rad, core_y + rad),
            outline=(accent[0], accent[1], accent[2], alpha),
            width=2 if k % 2 else 3,
        )
        # Small orbiting tech ticks
        for angle_deg in range(0, 360, 45):
            if rng.random() > 0.45:
                ang = math.radians(angle_deg + rng.uniform(-10, 10))
                px = core_x + math.cos(ang) * rad
                py = core_y + math.sin(ang) * rad
                dr = rng.randint(4, 9)
                rdraw.ellipse(
                    (px - dr, py - dr, px + dr, py + dr),
                    fill=(255, 255, 255, min(230, alpha + 90)),
                )
    # Core subtle glowing center
    rdraw.ellipse(
        (core_x - 36, core_y - 36, core_x + 36, core_y + 36),
        fill=(accent[0], accent[1], accent[2], 80),
        outline=(255, 255, 255, 160),
        width=2,
    )
    base = Image.alpha_composite(base, rings)

    # Neural constellation nodes & edges
    net = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ndraw = ImageDraw.Draw(net)
    nodes: list[tuple[int, int]] = []
    for _ in range(34):
        nx = rng.randint(45, w - 45)
        ny = rng.randint(80, int(h * 0.88))
        nodes.append((nx, ny))

    for i, (x1, y1) in enumerate(nodes):
        for x2, y2 in nodes[i + 1 :]:
            dist = math.hypot(x2 - x1, y2 - y1)
            if dist < 260:
                alpha = int((1.0 - dist / 260.0) * 90)
                ndraw.line(
                    [(x1, y1), (x2, y2)],
                    fill=(pal["accent2"][0], pal["accent2"][1], pal["accent2"][2], alpha),
                    width=2,
                )

    for nx, ny in nodes:
        r = rng.randint(3, 8)
        ndraw.ellipse(
            (nx - r * 2, ny - r * 2, nx + r * 2, ny + r * 2),
            fill=(accent[0], accent[1], accent[2], 45),
        )
        ndraw.ellipse(
            (nx - r, ny - r, nx + r, ny + r),
            fill=(240, 248, 255, 210),
        )

    # Fine starfield dust
    for _ in range(95):
        sx = rng.randint(0, w - 1)
        sy = rng.randint(0, h - 1)
        sr = rng.choice([1, 1, 2, 2, 3])
        sa = rng.randint(60, 190)
        ndraw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 255, 255, sa))

    base = Image.alpha_composite(base, net)

    # Cinematic silky smooth dark vignette (zero banding)
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 145))
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.ellipse(
        (int(-w * 0.14), int(h * 0.04), int(w * 1.14), int(h * 0.94)),
        fill=255,
    )
    mask = mask.filter(ImageFilter.GaussianBlur(radius=int(w * 0.16)))
    inv_mask = mask.point(lambda p: int((255 - p) * 0.85 + 32))
    vig.putalpha(inv_mask)
    base = Image.alpha_composite(base, vig)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path, quality=95)
    return out_path


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    deva_font: ImageFont.FreeTypeFont,
    latin_font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        trial = f"{cur} {word}"
        tw, _, _ = _measure_mixed(draw, trial, deva_font, latin_font)
        if tw <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def render_caption_overlay(
    text: str,
    badge: str,
    mood: str,
    episode_num: int,
    scene_index: int,
    total_scenes: int,
    show_title: str,
    channel_handle: str,
    out_path: Path,
) -> Path:
    """Render a crisp transparent 1080x1920 mixed Devanagari+Latin overlay PNG."""
    pal = PALETTES.get(mood, PALETTES["cyber_blue"])
    accent = pal["accent"]

    text = strip_emojis(text)
    badge = strip_emojis(badge)
    show_title = strip_emojis(show_title)
    channel_handle = strip_emojis(channel_handle)

    deva_bold = find_hindi_font(bold=True)
    deva_reg = find_hindi_font(bold=False)
    latin_bold = find_latin_font(bold=True)
    latin_reg = find_latin_font(bold=False)

    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Top show badge pill
    brand_deva = ImageFont.truetype(deva_bold, 34)
    brand_latin = ImageFont.truetype(latin_bold, 31)
    brand_text = f"{show_title}  •  EP {episode_num:02d}"
    bw_text, btop, bbot = _measure_mixed(draw, brand_text, brand_deva, brand_latin)
    bw = int(bw_text) + 104
    bh = 74
    bx = (WIDTH - bw) // 2
    by = 122
    draw.rounded_rectangle(
        (bx, by, bx + bw, by + bh),
        radius=37,
        fill=(6, 12, 28, 195),
        outline=(accent[0], accent[1], accent[2], 205),
        width=3,
    )
    # Glowing indicator dot
    dot_x = bx + 36
    dot_y = by + bh // 2
    draw.ellipse((dot_x - 9, dot_y - 9, dot_x + 9, dot_y + 9), fill=(accent[0], accent[1], accent[2], 255))
    _draw_mixed(
        draw,
        (dot_x + 28, by + (bh - (bbot - btop)) // 2 - btop),
        brand_text,
        brand_deva,
        brand_latin,
        fill=(245, 250, 255, 255),
    )

    # Scene progress dots under header
    dot_gap = 28
    start_dx = WIDTH // 2 - ((total_scenes - 1) * dot_gap) // 2
    dy = 228
    for idx in range(total_scenes):
        cx = start_dx + idx * dot_gap
        if idx == scene_index:
            draw.rounded_rectangle(
                (cx - 14, dy - 5, cx + 14, dy + 5),
                radius=5,
                fill=(accent[0], accent[1], accent[2], 255),
            )
        elif idx < scene_index:
            draw.ellipse((cx - 5, dy - 5, cx + 5, dy + 5), fill=(255, 255, 255, 200))
        else:
            draw.ellipse((cx - 5, dy - 5, cx + 5, dy + 5), fill=(255, 255, 255, 75))

    # Central frosted glass caption card
    card_margin_x = 76
    card_w = WIDTH - card_margin_x * 2
    text_max_w = card_w - 104

    font_size = 54
    cap_deva = ImageFont.truetype(deva_bold, font_size)
    cap_latin = ImageFont.truetype(latin_bold, int(font_size * 0.90))
    lines = _wrap_text(draw, text, cap_deva, cap_latin, text_max_w)
    if len(lines) > 6:
        font_size = 46
        cap_deva = ImageFont.truetype(deva_bold, font_size)
        cap_latin = ImageFont.truetype(latin_bold, int(font_size * 0.90))
        lines = _wrap_text(draw, text, cap_deva, cap_latin, text_max_w)
    elif len(lines) <= 2:
        font_size = 62
        cap_deva = ImageFont.truetype(deva_bold, font_size)
        cap_latin = ImageFont.truetype(latin_bold, int(font_size * 0.90))
        lines = _wrap_text(draw, text, cap_deva, cap_latin, text_max_w)

    line_height = int(font_size * 1.56)
    text_block_h = len(lines) * line_height
    card_h = max(320, text_block_h + 150)
    card_x = card_margin_x
    card_y = int(HEIGHT * 0.50) - card_h // 2 + 40

    # Subtle outer shadow
    shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle(
        (card_x - 6, card_y + 10, card_x + card_w + 6, card_y + card_h + 18),
        radius=44,
        fill=(0, 0, 0, 125),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    img = Image.alpha_composite(img, shadow)
    draw = ImageDraw.Draw(img)

    # Glass card body
    draw.rounded_rectangle(
        (card_x, card_y, card_x + card_w, card_y + card_h),
        radius=40,
        fill=(8, 12, 28, 194),
        outline=(accent[0], accent[1], accent[2], 160),
        width=3,
    )
    # Top accent bar on the card
    draw.rounded_rectangle(
        (WIDTH // 2 - 90, card_y - 4, WIDTH // 2 + 90, card_y + 6),
        radius=5,
        fill=(accent[0], accent[1], accent[2], 255),
    )

    # Scene mood pill sitting above card
    if badge:
        badge_deva = ImageFont.truetype(deva_bold, 34)
        badge_latin = ImageFont.truetype(latin_bold, 30)
        tag_tw, tag_top, tag_bot = _measure_mixed(draw, badge, badge_deva, badge_latin)
        tag_w = int(tag_tw) + 64
        tag_h = 62
        tx = (WIDTH - tag_w) // 2
        ty = card_y - tag_h - 32
        draw.rounded_rectangle(
            (tx, ty, tx + tag_w, ty + tag_h),
            radius=31,
            fill=(accent[0], accent[1], accent[2], 240),
        )
        _draw_mixed(
            draw,
            (tx + 32, ty + (tag_h - (tag_bot - tag_top)) // 2 - tag_top),
            badge,
            badge_deva,
            badge_latin,
            fill=(8, 12, 24, 255),
        )

    # Render Hindi + English lines cleanly centered with crisp shadow
    y_cursor = card_y + (card_h - text_block_h) // 2 + 8
    for line in lines:
        lw, ltop, _ = _measure_mixed(draw, line, cap_deva, cap_latin)
        lx = (WIDTH - lw) / 2
        ly = y_cursor - ltop
        _draw_mixed(draw, (lx + 3, ly + 4), line, cap_deva, cap_latin, fill=(0, 0, 0, 175))
        _draw_mixed(draw, (lx, ly), line, cap_deva, cap_latin, fill=(250, 252, 255, 255))
        y_cursor += line_height

    # Bottom branding footer (safe zone above YouTube Shorts UI buttons)
    footer_deva = ImageFont.truetype(deva_reg, 31)
    footer_latin = ImageFont.truetype(latin_reg, 28)
    footer_text = f"सुनिए रोज़ शाम 7 बजे  •  {channel_handle}"
    fw, _, _ = _measure_mixed(draw, footer_text, footer_deva, footer_latin)
    fx = (WIDTH - fw) / 2
    fy = HEIGHT - 230
    _draw_mixed(draw, (fx + 2, fy + 2), footer_text, footer_deva, footer_latin, fill=(0, 0, 0, 180))
    _draw_mixed(draw, (fx, fy), footer_text, footer_deva, footer_latin, fill=(225, 236, 255, 235))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


def render_thumbnail(
    story: dict[str, Any],
    episode_num: int,
    show_title: str,
    out_path: Path,
) -> Path:
    """Create a vertical cover PNG (1080x1920) for preview / thumbnail use."""
    mood = story.get("palette", "cyber_blue")
    bg_tmp = out_path.with_suffix(".bg.png")
    render_scene_background(mood, seed=hash(story["id"]) & 0xFFFF, out_path=bg_tmp, size=(WIDTH, HEIGHT))
    bg = Image.open(bg_tmp).convert("RGBA")
    bg_tmp.unlink(missing_ok=True)

    overlay_tmp = out_path.with_suffix(".ov.png")
    clean_title = story["title"].replace("#Shorts", "").replace("#AIकीकहानियां", "").strip()
    render_caption_overlay(
        text=clean_title,
        badge="नई AI कहानी",
        mood=mood,
        episode_num=episode_num,
        scene_index=0,
        total_scenes=1,
        show_title=show_title,
        channel_handle=os.getenv("CHANNEL_HANDLE", "@AIKahaniyan"),
        out_path=overlay_tmp,
    )
    ov = Image.open(overlay_tmp).convert("RGBA")
    overlay_tmp.unlink(missing_ok=True)

    combined = Image.alpha_composite(bg, ov).convert("RGB")
    combined.save(out_path, quality=92)
    return out_path


def _run_ffmpeg(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}):\n{proc.stderr[-1800:]}")


def build_scene_clip(
    bg_png: Path,
    overlay_png: Path,
    audio_mp3: Path,
    duration: float,
    out_mp4: Path,
    zoom_in: bool = True,
    pause_after: float = 0.25,
) -> float:
    """Build a smooth 30fps animated MP4 segment for one story scene."""
    total_dur = max(1.2, duration + pause_after)
    frames = int(math.ceil(total_dur * FPS))

    if zoom_in:
        z_expr = f"min(1.0+0.09*on/{frames},1.09)"
    else:
        z_expr = f"max(1.09-0.09*on/{frames},1.0)"

    x_expr = "iw/2-(iw/zoom/2)"
    y_expr = "ih/2-(ih/zoom/2)"

    fade_out_start = max(0.3, total_dur - 0.30)

    filter_complex = (
        f"[0:v]zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"format=rgba[bg];"
        f"[1:v]format=rgba,fade=t=in:st=0:d=0.28:alpha=1,fade=t=out:st={fade_out_start:.3f}:d=0.28:alpha=1[ov];"
        f"[bg][ov]overlay=0:0:shortest=1,format=yuv420p[v];"
        f"[2:a]apad=pad_dur={pause_after:.3f},atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates=48000:channel_layouts=stereo[a]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(bg_png),
        "-loop",
        "1",
        "-i",
        str(overlay_png),
        "-i",
        str(audio_mp3),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{total_dur:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-r",
        str(FPS),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(out_mp4),
    ]
    _run_ffmpeg(cmd)
    return total_dur


def assemble_final_short(
    scene_clips: list[Path],
    total_duration: float,
    out_mp4: Path,
    work_dir: Path,
) -> Path:
    """Concat scene clips, add copyright-free ambient sci-fi music bed and progress bar."""
    concat_file = work_dir / "concat.txt"
    with concat_file.open("w", encoding="utf-8") as f:
        for clip in scene_clips:
            f.write(f"file '{clip.resolve()}'\n")

    merged_raw = work_dir / "merged_raw.mp4"
    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-c",
            "copy",
            str(merged_raw),
        ]
    )

    # Synthesize a gentle, copyright-free ambient sci-fi pad directly in FFmpeg
    bgm_wav = work_dir / "ambient_bgm.wav"
    fade_out_st = max(0.5, total_duration - 2.0)
    expr = (
        "0.22*sin(2*PI*110*t)"
        "+0.18*sin(2*PI*164.81*t)"
        "+0.14*sin(2*PI*220*t+0.4*sin(2*PI*0.18*t))"
        "+0.09*sin(2*PI*261.63*t)"
        "+0.06*sin(2*PI*329.63*t)"
    )
    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{expr}':s=48000:d={total_duration:.3f}",
            "-af",
            f"lowpass=f=680,volume=0.22,afade=t=in:st=0:d=1.6,afade=t=out:st={fade_out_st:.3f}:d=2.0",
            "-ac",
            "2",
            str(bgm_wav),
        ]
    )

    # Mix voiceover + subtle ambient pad and overlay smooth bottom progress bar
    filter_complex = (
        f"color=c=#00E0FF:s={WIDTH}x10:r={FPS}:d={total_duration:.3f}[bar];"
        f"[0:v][bar]overlay=x='-w+(w*t/{total_duration:.3f})':y=H-10:shortest=1,format=yuv420p[v];"
        f"[0:a]volume=1.08[voice];"
        f"[1:a]volume=0.32[music];"
        f"[voice][music]amix=inputs=2:duration=first:dropout_transition=2,"
        f"alimiter=limit=0.95[a]"
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(merged_raw),
            "-i",
            str(bgm_wav),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            str(out_mp4),
        ]
    )
    return out_mp4
