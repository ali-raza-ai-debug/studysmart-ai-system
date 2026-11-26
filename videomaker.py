"""StudySmart video maker.

Turns a simple video script (a Python dict, see videos/*.py) into a vertical
1080x1920 MP4 in the StudySmart navy-and-gold style.

    python videomaker.py videos/day01_long.py
    python videomaker.py videos/day01_short.py --voice    # adds an AI voice (needs: pip install edge-tts)

Scene types: title, nested, point, predict, bullets, cta.
Music is added inside Instagram when posting, so the video has no music.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- brand
W, H, FPS = 1080, 1920, 30
NAVY = (15, 30, 61)
NAVY_DEEP = (10, 21, 48)
NAVY_CARD = (24, 44, 84)
GOLD = (212, 164, 55)
GOLD_LIGHT = (243, 210, 122)
WHITE = (255, 255, 255)
MUTED = (201, 211, 230)
SAFE_TOP, SAFE_BOTTOM = 230, 1560      # keep text clear of Instagram's buttons
MARGIN = 90

ROOT = Path(__file__).resolve().parent
FONT_DIR = ROOT / "fonts"


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


HEAD = "Poppins-Bold.ttf"
SEMI = "Poppins-Medium.ttf"
BODY = "Inter-Regular.otf"
BODY_MED = "Inter-Medium.otf"
BODY_SEMI = "Inter-SemiBold.otf"


# ---------------------------------------------------------------- helpers
def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def wrap(text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words, line = para.split(" "), ""
        for w in words:
            test = (line + " " + w).strip()
            if fnt.getlength(test) <= max_w:
                line = test
            else:
                if line:
                    lines.append(line)
                line = w
        lines.append(line)
    return lines


def text_block(text: str, fnt, color, max_w: int, line_gap: float = 1.25,
               align: str = "left") -> Image.Image:
    """Render wrapped text to a transparent image."""
    lines = wrap(text, fnt, max_w)
    asc, desc = fnt.getmetrics()
    lh = int((asc + desc) * line_gap)
    img = Image.new("RGBA", (max_w, lh * len(lines) + desc), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        x = 0
        if align == "center":
            x = (max_w - fnt.getlength(ln)) / 2
        d.text((x, i * lh), ln, font=fnt, fill=color)
    return img


def rounded_card(w: int, h: int, fill, radius=36, outline=None, width=3) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=fill,
                                          outline=outline, width=width)
    return img


def bezier(p0, p1, p2, p3, n=60):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0]
        y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts


def monogram(size: int, with_box: bool = True) -> Image.Image:
    """The StudySmart monogram (gold S with AI nodes and a cap), drawn from the logo's SVG coordinates."""
    ss = 4
    S = size * ss
    k = S / 200
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if with_box:
        d.rounded_rectangle((0, 0, S - 1, S - 1), int(64 / 260 * S), fill=NAVY_DEEP,
                            outline=GOLD, width=int(3 * k))
    # scale the 200-unit drawing to ~80% of the box, centred
    inner = 0.82 if with_box else 1.0
    off = S * (1 - inner) / 2

    def P(x, y):
        return (off + x * k * inner, off + y * k * inner)

    def r(v):
        return v * k * inner

    d.polygon([P(100, 18), P(140, 33), P(100, 48), P(60, 33)], fill=GOLD)
    d.line([P(132, 36), P(132, 54)], fill=GOLD, width=max(1, int(r(3))))
    cx, cy = P(132, 57)
    d.ellipse((cx - r(4), cy - r(4), cx + r(4), cy + r(4)), fill=GOLD)
    segs = [((134, 80), (124, 64), (84, 62), (76, 84)),
            ((76, 84), (68, 106), (128, 110), (128, 136)),
            ((128, 136), (128, 160), (86, 166), (68, 148))]
    pts = []
    for s in segs:
        pts += bezier(*[P(*p) for p in s])
    rad = r(9)
    for (x, y) in pts:
        d.ellipse((x - rad, y - rad, x + rad, y + rad), fill=GOLD)
    for (nx, ny) in [(138, 84), (64, 146)]:
        x, y = P(nx, ny)
        d.ellipse((x - r(13.5), y - r(13.5), x + r(13.5), y + r(13.5)), fill=GOLD_LIGHT)
        d.ellipse((x - r(8.5), y - r(8.5), x + r(8.5), y + r(8.5)), fill=NAVY_DEEP)
    return img.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- background
_BG_CACHE: dict = {}


def background(handle: str) -> Image.Image:
    if handle in _BG_CACHE:
        return _BG_CACHE[handle]
    bg = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        c = tuple(int(NAVY[i] * (1 - t) + NAVY_DEEP[i] * t) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)
    # soft dot grid
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    for x in range(45, W, 60):
        for y in range(45, H, 60):
            dd.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 255, 14))
    bg.paste(dots, (0, 0), dots)
    # header: monogram + wordmark
    m = monogram(84)
    bg.paste(m, (MARGIN, 120), m)
    hd = ImageDraw.Draw(bg)
    f = font(HEAD, 40)
    hd.text((MARGIN + 104, 128), "Study", font=f, fill=WHITE)
    hd.text((MARGIN + 104 + f.getlength("Study"), 128), "Smart", font=f, fill=GOLD)
    hd.text((MARGIN + 106, 176), handle, font=font(BODY_MED, 24), fill=MUTED)
    _BG_CACHE[handle] = bg
    return bg


# ---------------------------------------------------------------- layers
class Layer:
    """An image placed at (x, y) that fades and slides in at time `at` (seconds into its scene)."""

    def __init__(self, img: Image.Image, x: int, y: int, at: float = 0.0, slide: int = 40,
                 dur: float = 0.55):
        self.img, self.x, self.y, self.at, self.slide, self.dur = img, x, y, at, slide, dur

    def draw(self, frame: Image.Image, t: float):
        if t < self.at:
            return
        p = ease_out((t - self.at) / self.dur)
        img = self.img
        if p < 1:
            a = img.getchannel("A").point(lambda v: int(v * p))
            img = img.copy()
            img.putalpha(a)
        frame.paste(img, (int(self.x), int(self.y + self.slide * (1 - p))), img)


class Bar:
    """A horizontal bar that grows to `frac` of its width."""

    def __init__(self, x, y, w, h, frac, color, at, dur=0.9):
        self.x, self.y, self.w, self.h, self.frac, self.color, self.at, self.dur = x, y, w, h, frac, color, at, dur

    def draw(self, frame, t):
        if t < self.at:
            return
        p = ease_out((t - self.at) / self.dur)
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle((self.x, self.y, self.x + self.w, self.y + self.h), self.h // 2, fill=NAVY_CARD)
        fill_w = max(self.h, int(self.w * self.frac * p))
        d.rounded_rectangle((self.x, self.y, self.x + fill_w, self.y + self.h), self.h // 2, fill=self.color)


# ---------------------------------------------------------------- scenes
CONTENT_W = W - 2 * MARGIN


def scene_title(s):
    layers, y = [], 430
    if s.get("kicker"):
        img = text_block(s["kicker"].upper(), font(BODY_SEMI, 34), GOLD, CONTENT_W)
        layers.append(Layer(img, MARGIN, y, 0.1)); y += img.height + 30
    img = text_block(s["headline"], font(HEAD, s.get("size", 92)), WHITE, CONTENT_W, 1.12)
    layers.append(Layer(img, MARGIN, y, 0.35)); y += img.height + 40
    if s.get("highlight"):
        img = text_block(s["highlight"], font(HEAD, s.get("size", 92)), GOLD, CONTENT_W, 1.12)
        layers.append(Layer(img, MARGIN, y - 20, 0.9)); y += img.height + 30
    if s.get("sub"):
        img = text_block(s["sub"], font(BODY, 44), MUTED, CONTENT_W, 1.35)
        layers.append(Layer(img, MARGIN, y + 10, 1.4))
    return layers


def scene_nested(s):
    """Nested rings, e.g. AI > ML > Deep Learning > LLMs, appearing one by one."""
    layers = []
    title = text_block(s["headline"], font(HEAD, 66), WHITE, CONTENT_W, 1.15)
    layers.append(Layer(title, MARGIN, 300, 0.1))
    items = s["layers"]
    top = 300 + title.height + 60
    n = len(items)
    for i, (label, desc) in enumerate(items):
        inset = i * 62
        w = CONTENT_W - 2 * inset
        h = (SAFE_BOTTOM - 60 - top) - 2 * inset - (i * 40)
        fill = (NAVY_CARD[0] + i * 6, NAVY_CARD[1] + i * 8, NAVY_CARD[2] + i * 10, 255)
        card = rounded_card(w, h, fill, 44, outline=GOLD if i == n - 1 else (212, 164, 55, 120), width=3)
        cd = ImageDraw.Draw(card)
        cd.text((34, 22), label, font=font(HEAD, 40), fill=GOLD if i == n - 1 else GOLD_LIGHT)
        if desc:
            cd.text((36, 72), desc, font=font(BODY, 28), fill=MUTED)
        layers.append(Layer(card, MARGIN + inset, top + inset + i * 52, 0.6 + i * s.get("step", 1.6), slide=24))
    return layers


def scene_point(s):
    layers, y = [], 380
    badge = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge)
    bd.ellipse((0, 0, 119, 119), fill=GOLD)
    f = font(HEAD, 60)
    num = str(s["number"])
    bd.text(((120 - f.getlength(num)) / 2, 18), num, font=f, fill=NAVY_DEEP)
    layers.append(Layer(badge, MARGIN, y, 0.05, slide=20))
    y += 160
    head = text_block(s["headline"], font(HEAD, 74), WHITE, CONTENT_W, 1.12)
    layers.append(Layer(head, MARGIN, y, 0.3)); y += head.height + 36
    body = text_block(s["body"], font(BODY, 46), MUTED, CONTENT_W, 1.38)
    layers.append(Layer(body, MARGIN, y, 1.0)); y += body.height + 60
    if s.get("example"):
        label_f, ex_f = font(BODY_SEMI, 32), font(BODY_MED, 42)
        ex = text_block(s["example"], ex_f, WHITE, CONTENT_W - 80, 1.35)
        card = rounded_card(CONTENT_W, ex.height + 130, NAVY_CARD + (255,), 32, outline=GOLD, width=3)
        cd = ImageDraw.Draw(card)
        cd.text((40, 32), s.get("example_label", "EXAMPLE"), font=label_f, fill=GOLD)
        card.paste(ex, (40, 88), ex)
        layers.append(Layer(card, MARGIN, y, s.get("example_at", 2.6)))
    return layers


def scene_predict(s):
    """Shows a sentence with a blank and probability bars for the next word."""
    layers, y = [], 360
    head = text_block(s["headline"], font(HEAD, 64), WHITE, CONTENT_W, 1.15)
    layers.append(Layer(head, MARGIN, y, 0.05)); y += head.height + 50
    prompt = text_block(s["prompt"], font(BODY_SEMI, 52), GOLD_LIGHT, CONTENT_W, 1.3)
    card = rounded_card(CONTENT_W, prompt.height + 80, NAVY_CARD + (255,), 32)
    card.paste(prompt, (40, 40), prompt)
    layers.append(Layer(card, MARGIN, y, 0.6)); y += card.height + 60
    bars = []
    for i, (word, pct) in enumerate(s["options"]):
        at = 1.4 + i * 0.5
        lab = text_block(f"{word}", font(BODY_SEMI, 44), WHITE, 420)
        layers.append(Layer(lab, MARGIN, y, at, slide=10))
        pl = text_block(f"{pct}%", font(BODY_SEMI, 44), GOLD if i == 0 else MUTED, 160)
        layers.append(Layer(pl, W - MARGIN - 130, y, at + 0.4, slide=10))
        bars.append(Bar(MARGIN, y + 66, CONTENT_W, 22, pct / 100, GOLD if i == 0 else MUTED, at))
        y += 130
    if s.get("note"):
        note = text_block(s["note"], font(BODY, 30), MUTED, CONTENT_W)
        layers.append(Layer(note, MARGIN, y + 10, 3.2, slide=10))
    return layers + bars


def scene_bullets(s):
    layers, y = [], 380
    head = text_block(s["headline"], font(HEAD, 70), WHITE, CONTENT_W, 1.12)
    layers.append(Layer(head, MARGIN, y, 0.05)); y += head.height + 60
    gap = s.get("step", 1.2)
    for i, item in enumerate(s["items"]):
        f = font(BODY_MED, 46)
        txt = text_block(item, f, WHITE, CONTENT_W - 70, 1.3)
        row = Image.new("RGBA", (CONTENT_W, txt.height + 10), (0, 0, 0, 0))
        rd = ImageDraw.Draw(row)
        rd.ellipse((0, 18, 26, 44), fill=GOLD)
        row.paste(txt, (60, 0), txt)
        layers.append(Layer(row, MARGIN, y, 0.6 + i * gap, slide=20))
        y += row.height + 34
    return layers


def scene_cta(s):
    layers = []
    m = monogram(240)
    layers.append(Layer(m, (W - 240) // 2, 420, 0.05, slide=30))
    y = 720
    head = text_block(s["headline"], font(HEAD, 76), WHITE, CONTENT_W, 1.12, align="center")
    layers.append(Layer(head, MARGIN, y, 0.4)); y += head.height + 40
    for i, line in enumerate(s.get("lines", [])):
        img = text_block(line, font(BODY_MED, 44), MUTED if i else GOLD_LIGHT, CONTENT_W, 1.3, align="center")
        layers.append(Layer(img, MARGIN, y, 1.0 + i * 0.5)); y += img.height + 26
    if s.get("button"):
        f = font(HEAD, 44)
        bw = int(f.getlength(s["button"])) + 120
        btn = rounded_card(bw, 110, GOLD + (255,), 55)
        ImageDraw.Draw(btn).text((60, 24), s["button"], font=f, fill=NAVY_DEEP)
        layers.append(Layer(btn, (W - bw) // 2, y + 40, 2.0))
    return layers


def center_vertically(layers, top=300, bottom=SAFE_BOTTOM):
    """Move a scene's content so it sits in the middle of the safe area."""
    tops, bottoms = [], []
    for l in layers:
        if isinstance(l, Layer):
            tops.append(l.y); bottoms.append(l.y + l.img.height)
        else:
            tops.append(l.y); bottoms.append(l.y + l.h)
    if not tops:
        return layers
    content_h = max(bottoms) - min(tops)
    shift = int(top + (bottom - top - content_h) / 2 - min(tops))
    shift = min(shift, 400)
    for l in layers:
        l.y += shift
    return layers


SCENES = {"title": scene_title, "nested": scene_nested, "point": scene_point,
          "predict": scene_predict, "bullets": scene_bullets, "cta": scene_cta}


# ---------------------------------------------------------------- voice (optional)
def make_voice(text: str, out: Path, voice: str) -> float | None:
    """Create an MP3 with edge-tts (free, needs internet). Returns its length in seconds."""
    if importlib.util.find_spec("edge_tts") is None:
        return None
    import edge_tts  # type: ignore

    async def run():
        await edge_tts.Communicate(text, voice).save(str(out))

    try:
        asyncio.run(run())
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", str(out)], capture_output=True, text=True)
        return float(probe.stdout.strip())
    except Exception as exc:  # no internet, bad voice name...
        print(f"  voice skipped: {exc}")
        return None


# ---------------------------------------------------------------- render
def render(script: dict, out_path: Path, use_voice: bool = False, music: Path | None = None,
           music_volume: float = 0.12):
    handle = script.get("handle", "@studysmart.uol")
    bg = background(handle)
    scenes = script["scenes"]
    tmp = Path(tempfile.mkdtemp())
    voice_name = script.get("voice", "en-US-AndrewNeural")

    # work out each scene's length (longer if its voiceover needs it)
    plans = []
    for i, s in enumerate(scenes):
        dur = float(s["seconds"])
        audio = None
        if use_voice and s.get("say"):
            mp3 = tmp / f"v{i:02d}.mp3"
            length = make_voice(s["say"], mp3, voice_name)
            if length:
                audio, dur = mp3, max(dur, length + 0.7)
        plans.append((s, dur, audio))
    total = sum(d for _, d, _ in plans)

    video_tmp = tmp / "video.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(video_tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    elapsed = 0.0
    for s, dur, _ in plans:
        layers = center_vertically(SCENES[s["type"]](s))
        frames = int(round(dur * FPS))
        for f in range(frames):
            t = f / FPS
            frame = bg.copy()
            for layer in layers:
                layer.draw(frame, t)
            # progress bar
            d = ImageDraw.Draw(frame)
            prog = (elapsed + t) / total
            d.rectangle((0, 0, W, 10), fill=NAVY_CARD)
            d.rectangle((0, 0, int(W * prog), 10), fill=GOLD)
            # fade out the last 0.25 s of each scene
            fade = dur - t
            if fade < 0.25:
                frame = Image.blend(bg, frame, max(0.0, fade / 0.25))
            proc.stdin.write(frame.tobytes())
        elapsed += dur
    proc.stdin.close()
    proc.wait()

    # audio: voice clips placed at each scene's start, else silence
    starts, acc = [], 0.0
    for _, dur, audio in plans:
        starts.append(acc); acc += dur
    clips = [(a, st) for (_, _, a), st in zip(plans, starts) if a]
    if clips:
        inputs, filters = [], []
        for i, (a, st) in enumerate(clips):
            inputs += ["-i", str(a)]
            ms = int(st * 1000)
            filters.append(f"[{i + 1}:a]adelay={ms}|{ms}[a{i}]")
        mix = "".join(f"[a{i}]" for i in range(len(clips)))
        filters.append(f"{mix}amix=inputs={len(clips)}:normalize=0,apad[aout]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_tmp), *inputs,
               "-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[aout]",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", str(out_path)]
    else:
        # silent AAC track: some apps refuse videos with no audio at all
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_tmp),
               "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
               "-c:v", "copy", "-c:a", "aac", "-t", f"{total:.2f}", str(out_path)]
    if music and Path(music).exists():
        # first build the voice/silent version, then lay soft background music under it
        voiced = tmp / "voiced.mp4"
        cmd[-1] = str(voiced)
        subprocess.run(cmd, check=True)
        fade_start = max(0.0, total - 2.0)
        mix = (f"[1:a]volume={music_volume},afade=t=in:d=1.5,afade=t=out:st={fade_start:.2f}:d=2[m];"
               f"[0:a][m]amix=inputs=2:duration=first:normalize=0[aout]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voiced),
                        "-stream_loop", "-1", "-i", str(music),
                        "-filter_complex", mix, "-map", "0:v", "-map", "[aout]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}",
                        str(out_path)], check=True)
    else:
        if music:
            print(f"  music file not found: {music} (made without music)")
        subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Saved {out_path}  ({total:.1f} s)")


def load_script(path: Path) -> dict:
    if path.suffix.lower() == ".json":
        import json
        return json.loads(path.read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore
    return mod.VIDEO


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="StudySmart video maker")
    ap.add_argument("script", help="path to a video script, e.g. videos/day01_long.py")
    ap.add_argument("--voice", action="store_true", help="add an AI voiceover (pip install edge-tts)")
    ap.add_argument("--music", nargs="?", const="music",
                    help="add soft background music: a song file, or a folder of songs (default: the music folder, a random song each time)")
    ap.add_argument("--music-volume", type=float, default=0.12, help="music loudness, 0.05-0.3 (default 0.12)")
    ap.add_argument("--out", help="output file (default: output/<script name>.mp4)")
    args = ap.parse_args()
    sp = Path(args.script)
    out = Path(args.out) if args.out else ROOT / "output" / (sp.stem + ".mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    music = None
    if args.music:
        music = Path(args.music) if Path(args.music).is_absolute() else ROOT / args.music
        if music.is_dir():
            import random
            songs = sorted(p for p in music.iterdir()
                           if p.is_file() and p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac", ".ogg"))
            if songs:
                music = random.choice(songs)
                print(f"  music: {music.name}")
            else:
                print(f"  no songs found in {music} (made without music)")
                music = None
    render(load_script(sp), out, use_voice=args.voice, music=music, music_volume=args.music_volume)
