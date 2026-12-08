#!/usr/bin/env python3
import gzip
import hashlib
import html
import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FX = "https://api.fxtwitter.com/status/"
MAX_PREVIEW_BYTES = 60_000
ID_RE = re.compile(r"^[a-z0-9-]{1,64}$")
POST_PATH = re.compile(r"/([A-Za-z0-9_]{1,15})/status/([0-9]+)(?:/.*)?")
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
PROMPT_HEADER = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?(?:prompt(?:[ \t]+(?:below|here))?|提示[词詞]|プロンプト)"
    r"[ \t]*(?:\*\*)?(?:[👇⬇↓️：:]+[ \t]*(?:\*\*)?[ \t]*|$)"
)
PROMPT_START = re.compile(r"(?im)^(?:create|generate|use (?:the|this|@)|animate|make a)\s+")
WEB_LINK = re.compile(r"(?i)(?:https?://\S+|(?<![A-Za-z0-9_])www\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
COMPETITOR_AD = re.compile(
    r"(?i)\b(?:runway\s*gen|kling\s*(?:ai|\d)|sora\s*\d|seedance|veo\s*\d|pika\s*(?:labs|art|\d)"
    r"|luma\s*(?:dream|ray)|hailuo|minimax|higgsfield|pollo\.ai|krea\.ai|openart|midjourney"
    r"|use\s+code\s+[a-z0-9]+|promo\s+code|referral\s+link|sign\s+up\s+(?:at|on|with))\b"
)
UI_PLACEHOLDER = re.compile(
    r"(?i)^(?:describe\s+(?:how|the|what|your)|enter\s+(?:a|your)|type\s+(?:a|your)|a\s+text\s+prompt)"
)
REFS = re.compile(
    r"(?i)@\s*(?:ref\d*|image|图|画像|video|audio|character)|[<\[]+(?:image|video|audio)[ _]*\d"
    r"|\b(?:first|second|reference|uploaded|provided)\s+(?:images?|video|audio|frame)\b"
)
LANGUAGES = {"zh": "zh-CN", "zh-cn": "zh-CN"}
MODES = {"t2v": "t2v", "i2v": "i2v", "reference": "reference", "transition": "transition", "extend": "extend"}
RATIOS = {(21, 9): "21:9", (16, 9): "16:9", (4, 3): "4:3", (1, 1): "1:1", (3, 4): "3:4", (9, 16): "9:16"}

CATEGORIES = {
    "dance-music": ("dance-music", "dance", "music-video", "music-videos", "performance"),
    "cinematic": ("cinematic", "short-film", "short-films", "action", "drama", "film"),
    "character-dialogue": ("character-dialogue", "character", "dialogue", "portrait", "comedy", "lip-sync"),
    "effects-transformations": (
        "effects-transformations", "effects", "transition", "vfx", "camera-effects", "transformation", "style-transfer",
    ),
    "anime": ("anime", "animation", "cartoon", "3d-animation", "stop-motion"),
    "product-ads": ("product-ads", "ads", "advertising", "commercial", "product", "fashion", "ecommerce"),
    "nature-drone": ("nature-drone", "nature", "drone", "aerial", "wildlife", "landscape"),
    "horror-fantasy": ("horror-fantasy", "horror", "fantasy", "sci-fi", "cyberpunk", "monster", "supernatural"),
    "more": (),
}
CATEGORY_BY_SOURCE = {source: category for category, keys in CATEGORIES.items() for source in keys}

REPLICATE_MODELS = (
    ("pixverse-v6-max", "PixVerse V6 Max"),
    ("pixverse-v6", "PixVerse V6"),
    ("pixverse-v5.6", "PixVerse V5.6"),
    ("pixverse-v5", "PixVerse V5"),
)

RUNWARE_MODELS = (
    ("pixverse-v6-max", "PixVerse V6 Max"),
    ("pixverse-v6", "PixVerse V6"),
    ("pixverse-v5-6", "PixVerse V5.6"),
    ("pixverse-v5-5", "PixVerse V5.5"),
    ("pixverse-v5", "PixVerse V5"),
)

WAVESPEED_MODELS = (
    ("pixverse-v6-max/text-to-video", "PixVerse V6 Max", "t2v"),
    ("pixverse-v6-max/image-to-video", "PixVerse V6 Max", "i2v"),
    ("pixverse-v6/text-to-video", "PixVerse V6", "t2v"),
    ("pixverse-v6/image-to-video", "PixVerse V6", "i2v"),
    ("pixverse-v6/transition", "PixVerse V6", "transition"),
    ("pixverse-v6/extend", "PixVerse V6", "extend"),
    ("pixverse-c1/text-to-video", "PixVerse C1", "t2v"),
    ("pixverse-c1/image-to-video", "PixVerse C1", "i2v"),
    ("pixverse-c1/transition", "PixVerse C1", "transition"),
    ("pixverse-v5.6/text-to-video", "PixVerse V5.6", "t2v"),
    ("pixverse-v5.6/image-to-video", "PixVerse V5.6", "i2v"),
    ("pixverse-v5.5/text-to-video", "PixVerse V5.5", "t2v"),
    ("pixverse-v5.5/image-to-video", "PixVerse V5.5", "i2v"),
    ("pixverse-v5.5-transition", "PixVerse V5.5", "transition"),
    ("pixverse-v5-t2v", "PixVerse V5", "t2v"),
    ("pixverse-v5-i2v", "PixVerse V5", "i2v"),
    ("pixverse-v5-transition", "PixVerse V5", "transition"),
)

FAL_MODELS = (
    ("pixverse/v6/max/text-to-video", "PixVerse V6 Max", "t2v"),
    ("pixverse/v6/max/image-to-video", "PixVerse V6 Max", "i2v"),
    ("fal-ai/pixverse/v6/text-to-video", "PixVerse V6", "t2v"),
    ("fal-ai/pixverse/v6/image-to-video", "PixVerse V6", "i2v"),
    ("fal-ai/pixverse/v6/transition", "PixVerse V6", "transition"),
    ("fal-ai/pixverse/c1/text-to-video", "PixVerse C1", "t2v"),
    ("fal-ai/pixverse/c1/image-to-video", "PixVerse C1", "i2v"),
    ("fal-ai/pixverse/c1/reference-to-video", "PixVerse C1", "reference"),
    ("fal-ai/pixverse/c1/transition", "PixVerse C1", "transition"),
    ("fal-ai/pixverse/v5.6/text-to-video", "PixVerse V5.6", "t2v"),
    ("fal-ai/pixverse/v5.6/image-to-video", "PixVerse V5.6", "i2v"),
    ("fal-ai/pixverse/v5.5/text-to-video", "PixVerse V5.5", "t2v"),
    ("fal-ai/pixverse/v5.5/image-to-video", "PixVerse V5.5", "i2v"),
    ("fal-ai/pixverse/v5/text-to-video", "PixVerse V5", "t2v"),
    ("fal-ai/pixverse/v5/image-to-video", "PixVerse V5", "i2v"),
)

PIXVERSE_BLOG_PAGES = (
    ("/en/blog/pixverse-v6-ai-video-generator-review", "PixVerse V6"),
    ("/en/blog/pixverse-c1-cinematic-ai-video-model-review", "PixVerse C1"),
    ("/en/blog/how-to-create-consistent-characters-with-ai", "PixVerse V6"),
)

PRMPTBIO_URL = "https://prmpt.bio/prmptbio/1XJzTL"
PIXELDOJO_URL = "https://pixeldojo.ai/guides/pixverse-v6-prompting-guide"


@dataclass(frozen=True)
class Candidate:
    id: str
    post_url: str
    creator: str
    title: str
    category: str
    model_version: str
    prompt: str = ""
    mode: str = "t2v"
    language: str = ""
    media_url: str = ""
    thumbnail_url: str = ""
    duration: float | None = None
    aspect_ratio: str | None = None
    likes: int = 0
    priority: int = 50
    source_name: str = ""
    prompt_verified_in_source: bool = True


def request_bytes(url, limit=25_000_000):
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Encoding": "gzip",
    }
    last_error = None
    for attempt in range(2):
        try:
            req = Request(url, headers=headers)
            with urlopen(req, timeout=20) as response:
                raw = response.read(limit)
                if response.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                    try:
                        raw = gzip.decompress(raw)[:limit]
                    except OSError:
                        pass
                if raw:
                    return raw
        except HTTPError as error:
            if error.code in {404, 410}:
                raise
            last_error = error
        except (OSError, URLError, TimeoutError) as error:
            last_error = error
        time.sleep(0.4 * (attempt + 1))

    proc = subprocess.run(
        ["curl", "-fsSL", "--compressed", "--retry", "2", "--max-time", "30", "-A", headers["User-Agent"], url],
        capture_output=True,
    )
    if proc.returncode == 0 and proc.stdout:
        return proc.stdout[:limit]
    raise OSError(f"Failed to fetch {url}: {last_error or proc.stderr.decode('utf-8', 'ignore')[:200]}")


def request_text(url):
    return request_bytes(url, limit=5_000_000).decode("utf-8", "ignore")


def read_json(url):
    return json.loads(request_bytes(url, limit=5_000_000))


def sanitize_id(raw):
    slug = re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:64].strip("-")


def post_address(url):
    parts = urlsplit(url)
    match = POST_PATH.fullmatch(parts.path)
    if parts.scheme == "https" and parts.hostname in {"x.com", "twitter.com", "www.x.com", "www.twitter.com"} and match:
        return match.groups()
    return None


def full_prompt(text):
    if not isinstance(text, str):
        return ""
    cleaned = re.sub(r"[ \t]+\n", "\n", text.replace("\r\n", "\n")).strip()
    if len(cleaned) < 40 or UI_PLACEHOLDER.search(cleaned):
        return ""
    return cleaned


def prompt_has_web_link(text):
    return bool(isinstance(text, str) and WEB_LINK.search(text))


def prompt_has_competitor_ad(text):
    return bool(isinstance(text, str) and COMPETITOR_AD.search(text))


def normalize_prompt(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def prompt_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_from_caption(text):
    marker = PROMPT_HEADER.search(text)
    start = PROMPT_START.search(text)
    if not marker and not start:
        return ""
    offset = marker.end() if marker else start.start()
    return full_prompt(re.sub(r"(?:\s+https://t\.co/\S+)+\s*$", "", text[offset:]))


def prompt_language(prompt, declared="", post_language="en"):
    if declared:
        return LANGUAGES.get(declared.lower(), declared)
    east_asian = EAST_ASIAN.findall(prompt)
    if len(east_asian) >= sum(c.isascii() and c.isalpha() for c in prompt) / 3 and east_asian:
        return "ja" if re.search(r"[\u3040-\u30ff]", prompt) else "zh-CN"
    normalized = LANGUAGES.get((post_language or "en").lower(), post_language or "en")
    return normalized if normalized not in {"zh-CN", "ja", "und", "qme", "zxx"} else "en"


def ratio_from_dims(width, height):
    if width and height:
        nearest = min(RATIOS, key=lambda r: abs(width / height - r[0] / r[1]))
        if abs(width / height - nearest[0] / nearest[1]) < 0.08:
            return RATIOS[nearest]
    return None


def normalize_ratio(value):
    if not value:
        return None
    val = str(value).strip()
    if val in RATIOS.values():
        return val
    m = re.fullmatch(r"(\d+)\s*[:xX/]\s*(\d+)", val)
    if m:
        return ratio_from_dims(int(m.group(1)), int(m.group(2)))
    return None


def prompt_mode(declared, prompt):
    if declared in MODES:
        return MODES[declared]
    if REFS.search(prompt):
        return "reference"
    return "t2v"


def classify_category(source_category, prompt, mode=""):
    if source_category in CATEGORY_BY_SOURCE:
        return CATEGORY_BY_SOURCE[source_category]
    text = prompt.lower()
    if re.search(
        r"\b(anime|cel[- ]shad|ghibli|manga|2d animation|3d animation|cartoon|stop[- ]motion|claymation|pixar|chibi|illustrated|watercolor|fox demon)\b",
        text,
    ):
        return "anime"
    if re.search(
        r"\b(e-commerce|ecommerce|commercial|product|packaging|perfume|sneaker|loungewear|cosmetic|beverage|brand|lookbook|fashion|runway|skincare|lipstick|jewelry|luxury bag|shirt1|wear this)\b",
        text,
    ):
        return "product-ads"
    if re.search(
        r"\b(dancer|flamenco|ballet|choreograph|music[- ]video|singer|concert|guitar|violin|piano|cabaret|stage performance|classical dance|percussion|ballerina|dj|rave|singing)\b",
        text,
    ):
        return "dance-music"
    if re.search(
        r"\b(horror|ghost|zombie|monster|demon|haunted|dragon|wizard|sorcerer|magic|spell|portal|alien|martian|astronaut|sci-fi|cyberpunk|futuristic|steampunk|mecha|robot|apocalyp|dungeon|mythical|elf|vampire|castle in the sky|floating island|spaceship|holographic)\b",
        text,
    ):
        return "horror-fantasy"
    if re.search(
        r"\b(drone|aerial|mountain|glacier|fjord|ocean|waterfall|forest|redwood|hummingbird|wildlife|savannah|volcano|aurora|arctic fox|snow leopard|lion|sunset over|canyon|desert|eagle|whale|butterfly|blooming|meadow|alpine|river|valley|cat's ears)\b",
        text,
    ):
        return "nature-drone"
    if mode in {"transition", "extend"} or re.search(
        r"\b(morph|transform|style[- ]transfer|time[- ]lapse|hyperlapse|vfx|particle|explosion|shatter|dissolve|glitch|macro lens|water drop|slow motion|fpv|bee pov|set[- ]extension|location[- ]replacement|camera orbits|bullet time|warp)\b",
        text,
    ):
        return "effects-transformations"
    if re.search(
        r"\b(dialogue|speaks|says|whisper|headshot|close-up of (?:a|the) (?:woman|man|girl|boy)|portrait|furrows|tears|crying|smiling|laughing|interview|conversation|two characters|expression|talking|monologue)\b",
        text,
    ):
        return "character-dialogue"
    if re.search(
        r"\b(shot|camera|cinematic|film|noir|detective|street|alley|train|locomotive|rally car|chase|brawl|fight|martial|samurai|knight|warrior|rooftop|rain|night market|cathedral|library|workshop|kitchen|potter|ferry|horse)\b",
        text,
    ):
        return "cinematic"
    return "more"


def derive_title(prompt, fallback=""):
    if fallback and not EAST_ASIAN.search(fallback) and len(fallback.strip()) >= 6:
        clean = re.sub(r"\s+", " ", fallback).strip(" .,:;-—")
        if len(clean) <= 72:
            return clean
    first = re.split(r"(?<=[.!?])\s+|\n", prompt.strip())[0]
    first = re.sub(r"^(?:Create|Generate|Produce|Make|Animate|Transform|A multi-shot sequence (?:at|on|in)|Short drama,?\s*)\s*", "", first, flags=re.I)
    first = re.sub(r"^(?:a|an|the)\s+(?:cinematic|polished|premium|finished|coherent|wide|close-up|medium|low-angle|high-speed)\s+", "", first, flags=re.I)
    first = re.sub(r"\s+", " ", first).strip(" .,:;-—\"'")
    if len(first) > 64:
        cut = first[:64].rsplit(" ", 1)[0]
        first = cut.rstrip(" ,;:-—")
    return (first[:1].upper() + first[1:]) if first else "PixVerse video scene"


def decode_json_array(text, key):
    match = re.search(rf'"{re.escape(key)}"\s*:\s*(\[)', text)
    if not match:
        return []
    try:
        arr, _ = json.JSONDecoder().raw_decode(text, match.start(1))
        return arr if isinstance(arr, list) else []
    except json.JSONDecodeError:
        return []


def read_pixverse_official():
    candidates = []
    for path, model_version in PIXVERSE_BLOG_PAGES:
        url = f"https://pixverse.ai{path}"
        body = request_text(url)
        clean = re.sub(r"<script.*?</script>|<style.*?</style>", "", body, flags=re.S)
        seen_videos = set()
        for idx, match in enumerate(re.finditer(r'<video[^>]+src="(https://media\.pixverse\.ai/[^"]+\.mp4)"', clean), 1):
            video_url = match.group(1)
            if video_url in seen_videos:
                continue
            if any(bad in video_url.lower() for bad in ("seedance", "kling", "veo", "sora", "minimax", "flux", "grok")):
                continue
            seen_videos.add(video_url)
            before = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", clean[max(0, match.start() - 1500):match.start()]))).strip()
            after = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", clean[match.end():match.end() + 1400]))).strip()
            prompt = ""
            if "consistent-characters" in path:
                matches_before = re.findall(r"Prompt:\s*(.+?)(?=\s+(?:What we|Why|Lesson|Output|Result|Without the|We still|Consistent|$))", before)
                if matches_before:
                    prompt = matches_before[-1].strip()
            if not prompt:
                m_after = re.search(r"Prompt(?:\s+focus)?\s*:?\s*(.+?)(?:\s+(?:Why|What|Test|Result|Lesson|Note|Output|Our |The result|The output|This test|FAQ|Step \d)|\s*$)", after)
                if m_after and len(m_after.group(1).strip()) >= 40:
                    prompt = m_after.group(1).strip()
            if not prompt:
                m_before = re.search(r"(?:Prompt|single line|demo scenarios?)\s*:\s*(.+)$", before)
                if m_before and len(m_before.group(1).strip()) >= 40:
                    prompt = m_before.group(1).strip()
            if not prompt:
                m_c1 = re.search(r"(?:Thunder, ice, and fire|A paper airplane speeds|Rain-soaked street brawl).+$", before)
                if m_c1 and len(m_c1.group(0).strip()) >= 40:
                    prompt = m_c1.group(0).strip()
            prompt = full_prompt(prompt)
            if not prompt:
                continue
            slug = sanitize_id(video_url.rsplit("/", 1)[-1].removesuffix(".mp4"))
            entry_id = sanitize_id(f"pv-{slug[-40:]}" if len(slug) > 40 else f"pv-{slug}")
            candidates.append(
                Candidate(
                    id=entry_id,
                    post_url=url,
                    creator="PixVerse_",
                    title="",
                    category="",
                    model_version=model_version,
                    prompt=prompt,
                    mode="i2v" if "reference frame" in before.lower() or "still frame" in after.lower() else "t2v",
                    media_url=video_url,
                    likes=220 - idx * 5,
                    priority=10,
                    source_name="PixVerse Official Blog",
                )
            )
    return candidates


def read_replicate():
    candidates = []
    for slug, model_version in REPLICATE_MODELS:
        url = f"https://replicate.com/pixverse/{slug}/examples"
        body = request_text(url)
        seen = set()
        for script in re.findall(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', body, re.S):
            try:
                obj = json.loads(script)
            except json.JSONDecodeError:
                continue

            def walk(node):
                if isinstance(node, dict):
                    inp = node.get("input")
                    out = node.get("output")
                    pid = node.get("id")
                    if isinstance(inp, dict) and isinstance(inp.get("prompt"), str) and out and pid and pid not in seen:
                        seen.add(pid)
                        out_url = out if isinstance(out, str) else (out[0] if isinstance(out, list) and out else "")
                        prompt = full_prompt(inp["prompt"])
                        if prompt and ".mp4" in out_url:
                            mode = "i2v" if inp.get("image") else ("transition" if inp.get("last_frame_image") else "t2v")
                            candidates.append(
                                Candidate(
                                    id=sanitize_id(f"rep-{pid[:16]}"),
                                    post_url=f"https://replicate.com/p/{pid}",
                                    creator="pixverse",
                                    title="",
                                    category="",
                                    model_version=model_version,
                                    prompt=prompt,
                                    mode=mode,
                                    media_url=out_url,
                                    duration=inp.get("duration") if isinstance(inp.get("duration"), (int, float)) else None,
                                    aspect_ratio=normalize_ratio(inp.get("aspect_ratio")),
                                    likes=180 if "v6-max" in slug else (150 if "v6" in slug else 110),
                                    priority=15,
                                    source_name="Replicate Official PixVerse",
                                )
                            )
                    for value in node.values():
                        walk(value)
                elif isinstance(node, list):
                    for value in node:
                        walk(value)

            walk(obj)
    return candidates


def read_prmptbio():
    body = request_text(PRMPTBIO_URL)
    clean = re.sub(r"<script.*?</script>|<style.*?</style>", "", body, flags=re.S)
    prompt_texts = []
    seen_p = set()
    for m in re.finditer(r'<p[^>]*whitespace-pre-line[^>]*>(.*?)</p>', clean, re.S):
        text = full_prompt(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))))
        if text and text not in seen_p:
            seen_p.add(text)
            prompt_texts.append(text)

    still_prefix = re.compile(r"(?i)^(?:a\s+(?:cinematic|wide\s+landscape|close)?\s*photograph(?:\s+of|:)|make\s+it\s+deep\s+winter\s+in\s*:)")
    candidates = []
    seen_ids = set()
    for idx, img_m in enumerate(
        re.finditer(
            r'<img[^>]+src="(https://cdn\.prmpt\.media/derivatives/([a-f0-9-]+)/v1/1280\.webp)"[^>]+alt="([^"]*)"',
            clean,
        ),
        1,
    ):
        img_url, uid, alt = img_m.group(1), img_m.group(2), html.unescape(img_m.group(3)).strip()
        if uid in seen_ids or not alt:
            continue
        alt_norm = re.sub(r"\s+", " ", alt).lower()
        matched_prompt = next(
            (p for p in prompt_texts if re.sub(r"\s+", " ", p).lower().startswith(alt_norm)),
            "",
        )
        if not matched_prompt or still_prefix.search(matched_prompt):
            continue
        seen_ids.add(uid)
        low = matched_prompt.lower()
        mode = "transition" if "first frame" in low and "last" in low else (
            "reference" if "person in the first image" in low else (
                "i2v" if "first frame" in low or "starting frame" in low else "t2v"
            )
        )
        candidates.append(
            Candidate(
                id=sanitize_id(f"prmpt-{uid[:12]}"),
                post_url=PRMPTBIO_URL,
                creator="prmptbio",
                title="",
                category="",
                model_version="PixVerse V6",
                prompt=matched_prompt,
                mode=mode,
                thumbnail_url=img_url,
                media_url=img_url,
                aspect_ratio="16:9",
                likes=170 - idx * 2,
                priority=20,
                source_name="prmpt.bio PixVerse V6 Showcase",
            )
        )
    return candidates


def read_runware():
    candidates = []
    for slug, model_version in RUNWARE_MODELS:
        url = f"https://runware.ai/docs/models/{slug}/examples"
        body = request_text(url)
        sections = re.split(r"<h[23][^>]*>", body)
        for sec in sections[1:]:
            heading = html.unescape(re.sub(r"<[^>]+>", "", sec.split("</h")[0])).strip()
            mp4s = list(dict.fromkeys(re.findall(r"https://(?:assets|vm)\.runware\.ai/[^\s\"'<>\\]+\.mp4", sec.replace("\\/", "/"))))
            plain = html.unescape(re.sub(r"<[^>]+>", "", sec))
            pm = re.search(r'"positivePrompt"\s*:\s*"((?:[^"\\]|\\.){35,3000})"', plain)
            if not (mp4s and pm):
                continue
            try:
                prompt_text = json.loads(f'"{pm.group(1)}"')
            except json.JSONDecodeError:
                prompt_text = pm.group(1)
            prompt_text = full_prompt(prompt_text)
            if not prompt_text:
                continue
            dur_m = re.search(r'"duration"\s*:\s*(\d+(?:\.\d+)?)', plain)
            w_m = re.search(r'"width"\s*:\s*(\d+)', plain)
            h_m = re.search(r'"height"\s*:\s*(\d+)', plain)
            sec_slug = sanitize_id(heading) or "clip"
            mode = "t2v"
            h_low = heading.lower()
            if "first-last" in h_low or "transition" in h_low:
                mode = "transition"
            elif "first-frame" in h_low or "image" in h_low:
                mode = "i2v"
            elif "reference" in h_low or "edit" in h_low:
                mode = "reference"
            candidates.append(
                Candidate(
                    id=sanitize_id(f"rw-{slug.replace('pixverse-', '')}-{sec_slug}"),
                    post_url=f"{url}#{sec_slug}",
                    creator="runware",
                    title="",
                    category="",
                    model_version=model_version,
                    prompt=prompt_text,
                    mode=mode,
                    media_url=mp4s[0],
                    duration=float(dur_m.group(1)) if dur_m else None,
                    aspect_ratio=ratio_from_dims(int(w_m.group(1)), int(h_m.group(1))) if (w_m and h_m) else None,
                    likes=145 if "v6-max" in slug else (135 if "v6" in slug else 95),
                    priority=25,
                    source_name="Runware PixVerse Docs",
                )
            )
    return candidates


def read_pixeldojo():
    body = request_text(PIXELDOJO_URL)
    section = body.split("Example Videos", 1)[-1]
    section = re.sub(r"<script.*?</script>|<style.*?</style>", "", section, flags=re.S)
    candidates = []
    for idx, art in enumerate(re.findall(r"<article[^>]*>(.*?)</article>", section, re.S), 1):
        vm = re.search(r'<video[^>]+src="(https://cdn\.pixeldojo\.ai/pixeldojo/generated-videos/([a-z0-9-]+)\.mp4)"[^>]+poster="([^"]+)"', art)
        if not vm or "Copy Prompt" not in art:
            continue
        video_url, vid_id, poster_url = vm.group(1), vm.group(2), vm.group(3)
        h_m = re.search(r"<h[34][^>]*>(.*?)</h[34]>", art, re.S)
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h_m.group(1)))).strip() if h_m else ""
        # Extract exact prompt block before "Copy Prompt"
        before_btn = art.split("Copy Prompt", 1)[0]
        p_blocks = [
            re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", blk))).strip()
            for blk in re.findall(r"<(?:p|pre|code|blockquote)[^>]*>(.*?)</(?:p|pre|code|blockquote)>", before_btn, re.S)
        ]
        p_blocks = [p for p in p_blocks if len(p) >= 40]
        if not p_blocks:
            continue
        prompt_text = full_prompt(p_blocks[0])
        if not prompt_text:
            continue
        plain_art = re.sub(r"<[^>]+>", " ", art)
        ratio_m = re.search(r"\b(16:9|9:16|1:1|4:3|3:4|21:9)\b", plain_art)
        dur_m = re.search(r"\b(\d+)s\b", plain_art)
        mode = "transition" if "first and last frame" in plain_art.lower() else "t2v"
        candidates.append(
            Candidate(
                id=sanitize_id(f"pd-{vid_id[-12:]}"),
                post_url=PIXELDOJO_URL,
                creator="pixeldojo",
                title=title,
                category="",
                model_version="PixVerse V6",
                prompt=prompt_text,
                mode=mode,
                media_url=video_url,
                thumbnail_url=poster_url,
                duration=float(dur_m.group(1)) if dur_m else None,
                aspect_ratio=ratio_m.group(1) if ratio_m else None,
                likes=142 - idx * 2,
                priority=28,
                source_name="PixelDojo PixVerse V6 Guide",
            )
        )
    return candidates


def read_wavespeed():
    candidates = []
    for path, model_version, mode in WAVESPEED_MODELS:
        url = f"https://wavespeed.ai/models/pixverse/{path}"
        try:
            body = request_text(url)
        except OSError:
            continue
        examples = []
        for chunk in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', body):
            if "examples" not in chunk:
                continue
            try:
                decoded = json.loads(f'"{chunk}"')
            except json.JSONDecodeError:
                continue
            found = decode_json_array(decoded, "examples")
            if found:
                examples = found
                break
        if not examples:
            examples = decode_json_array(body.replace('\\"', '"').replace("\\/", "/"), "examples")
        for ex in examples:
            if not isinstance(ex, dict):
                continue
            uuid = str(ex.get("uuid") or "").strip()
            inp = ex.get("input") or {}
            prompt_text = full_prompt(inp.get("prompt") if isinstance(inp, dict) else "")
            if not (uuid and prompt_text):
                continue
            outputs = (ex.get("outputs") or {}).get("outputs")
            video_url = ""
            if isinstance(outputs, list) and outputs and isinstance(outputs[0], str) and outputs[0].startswith("https://"):
                video_url = outputs[0]
            elif isinstance(outputs, str) and outputs.startswith("https://"):
                video_url = outputs
            else:
                video_url = f"https://static.wavespeed.ai/examples/{uuid}/1.mp4"
            poster_url = f"https://img.wavespeed.ai/poster/640x0/examples/{uuid}/1.mp4"
            candidates.append(
                Candidate(
                    id=sanitize_id(f"ws-{uuid[:12]}"),
                    post_url=url,
                    creator="wavespeedai",
                    title="",
                    category="",
                    model_version=model_version,
                    prompt=prompt_text,
                    mode=mode,
                    media_url=video_url,
                    thumbnail_url=poster_url,
                    duration=inp.get("duration") if isinstance(inp.get("duration"), (int, float)) else None,
                    aspect_ratio=normalize_ratio(inp.get("aspect_ratio")),
                    likes=125 if "v6" in path or "c1" in path else 85,
                    priority=40,
                    source_name="WaveSpeed PixVerse Gallery",
                )
            )
    return candidates


def read_fal():
    candidates = []
    for path, model_version, mode in FAL_MODELS:
        url = f"https://fal.ai/models/{path}"
        try:
            body = request_text(url).replace('\\"', '"').replace("\\/", "/")
        except OSError:
            continue
        mp4s = [
            m for m in dict.fromkeys(re.findall(r"https://v3[a-z]?\.fal\.media/[^\s\"'<>\\]+\.mp4", body))
        ]
        prompts = [full_prompt(p) for p in dict.fromkeys(re.findall(r'"prompt"\s*:\s*"([^"]{40,1500})"', body))]
        prompts = [p for p in prompts if p]
        if not (prompts and mp4s):
            continue
        slug = path.replace("fal-ai/pixverse/", "").replace("pixverse/", "").replace("/", "-").replace(".", "-")
        candidates.append(
            Candidate(
                id=sanitize_id(f"fal-{slug}"),
                post_url=url,
                creator="fal",
                title="",
                category="",
                model_version=model_version,
                prompt=prompts[0],
                mode=mode,
                media_url=mp4s[0],
                likes=145 if "max" in path else (125 if "v6" in path or "c1" in path else 85),
                priority=32,
                source_name="fal.ai PixVerse Showcase",
            )
        )
    return candidates


def verify_x_post(post_id):
    try:
        result = read_json(FX + post_id)
    except HTTPError as error:
        if error.code in {404, 410}:
            return {"status": "missing post"}
        raise
    if result.get("code") in {404, 410}:
        return {"status": "missing post"}
    tweet = result["tweet"]
    if str(tweet["id"]) != post_id:
        raise ValueError(f"FxTwitter returned a different post for {post_id}")
    videos = []
    for video in (tweet.get("media") or {}).get("videos", []):
        thumbnail = urlsplit(video.get("thumbnail_url") or "")
        url = urlsplit(video.get("url") or "")
        if (thumbnail.scheme, thumbnail.hostname, url.scheme, url.hostname) != (
            "https", "pbs.twimg.com", "https", "video.twimg.com",
        ) or video.get("type") != "video":
            continue
        videos.append({
            "thumbnail": video["thumbnail_url"], "url": video["url"],
            "duration": video.get("duration"), "width": video.get("width"), "height": video.get("height"),
        })
    return {
        "status": "found", "creator": tweet["author"]["screen_name"],
        "videos": videos, "language": tweet.get("lang") or "und",
        "prompt": prompt_from_caption(tweet["text"]),
        "likes": tweet.get("likes") or 0,
    }


def read_x_seeds(root=ROOT):
    seeds = read_local(root / "data/x-seeds.json", [])
    candidates = []
    for row in seeds:
        address = post_address(row.get("post_url", ""))
        if not address:
            continue
        post_id = address[1]
        verified = verify_x_post(post_id)
        if verified.get("status") != "found" or not verified.get("videos"):
            continue
        creator = verified["creator"]
        if creator.lower() != address[0].lower():
            continue
        prompt_text = full_prompt(row.get("prompt") or verified.get("prompt") or "")
        if not prompt_text:
            continue
        video = verified["videos"][0]
        candidates.append(
            Candidate(
                id=sanitize_id(f"x-{post_id}"),
                post_url=f"https://x.com/{creator}/status/{post_id}",
                creator=creator,
                title=row.get("title", ""),
                category=row.get("category", ""),
                model_version=row.get("model_version", "PixVerse V6"),
                prompt=prompt_text,
                mode=row.get("mode", "t2v"),
                language=row.get("language", verified.get("language", "en")),
                media_url=video["url"],
                thumbnail_url=video["thumbnail"],
                duration=video.get("duration"),
                aspect_ratio=ratio_from_dims(video.get("width"), video.get("height")),
                likes=verified.get("likes", 0),
                priority=5,
                source_name="X Creator Post",
            )
        )
    return candidates


SOURCES = (
    ("PixVerse Official Blog", read_pixverse_official),
    ("Replicate Official PixVerse", read_replicate),
    ("prmpt.bio PixVerse V6", read_prmptbio),
    ("Runware PixVerse Docs", read_runware),
    ("PixelDojo PixVerse V6", read_pixeldojo),
    ("fal.ai PixVerse", read_fal),
    ("WaveSpeed PixVerse", read_wavespeed),
)


def discover(sources, root=ROOT):
    candidates = []
    loaded = 0
    for name, reader in sources:
        try:
            found = list(reader())
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Source skipped {name}: {error}", flush=True)
            continue
        loaded += 1
        candidates.extend(found)
        print(f"Source loaded {name}: {len(found)} candidates", flush=True)
    if (root / "data/x-seeds.json").exists():
        try:
            x_found = read_x_seeds(root)
            candidates.extend(x_found)
            print(f"Source loaded X seeds: {len(x_found)} candidates", flush=True)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Source skipped X seeds: {error}", flush=True)
    return loaded, candidates


def transcode_image_to_jpg(raw, tmp):
    if len(raw) < MAX_PREVIEW_BYTES and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
        return raw
    in_file = tmp / "in.img"
    out_jpg = tmp / "preview.jpg"
    in_file.write_bytes(raw)
    for width, quality in ((640, 5), (540, 7), (480, 9), (400, 12)):
        try:
            proc = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(in_file),
                 "-vf", f"scale='min({width},iw)':-2", "-q:v", str(quality), str(out_jpg)],
                capture_output=True,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if proc.returncode == 0 and out_jpg.exists():
            data = out_jpg.read_bytes()
            if len(data) < MAX_PREVIEW_BYTES and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
                return data
    return None


def download_preview(candidate):
    # 1. Direct X thumbnail if present
    if candidate.thumbnail_url and "pbs.twimg.com" in candidate.thumbnail_url:
        parts = urlsplit(candidate.thumbnail_url)
        path = parts.path.rsplit(".", 1)[0]
        for size in ("small", "360x360", "240x240"):
            url = urlunsplit((parts.scheme, parts.netloc, path, urlencode({"format": "jpg", "name": size}), ""))
            try:
                image = request_bytes(url, MAX_PREVIEW_BYTES)
            except OSError:
                continue
            if len(image) < MAX_PREVIEW_BYTES and image.startswith(b"\xff\xd8") and image.endswith(b"\xff\xd9"):
                return image

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        # 2. Fast direct thumbnail/poster URL (e.g. prmpt.bio 1280.webp or WaveSpeed poster)
        if candidate.thumbnail_url:
            try:
                raw = request_bytes(candidate.thumbnail_url, 10_000_000)
                jpg = transcode_image_to_jpg(raw, tmp)
                if jpg:
                    return jpg
            except OSError:
                pass

        # 3. Video URL: download once locally, then extract crisp JPEG frame with local ffmpeg
        video_url = candidate.media_url
        if not video_url:
            return None
        if not video_url.lower().split("?", 1)[0].endswith((".mp4", ".webm", ".mov")):
            try:
                raw = request_bytes(video_url, 10_000_000)
                return transcode_image_to_jpg(raw, tmp)
            except OSError:
                return None

        in_vid = tmp / "in.mp4"
        out_jpg = tmp / "preview.jpg"
        try:
            raw_vid = request_bytes(video_url, 30_000_000)
            in_vid.write_bytes(raw_vid)
        except OSError:
            return None

        for seek in ("1.5", "0.3", "0"):
            for width, quality in ((640, 5), (520, 8), (440, 11)):
                try:
                    proc = subprocess.run(
                        [
                            "ffmpeg", "-y", "-loglevel", "error",
                            "-ss", seek, "-i", str(in_vid),
                            "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2",
                            "-q:v", str(quality), str(out_jpg),
                        ],
                        capture_output=True,
                        timeout=15,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    continue
                if proc.returncode == 0 and out_jpg.exists():
                    data = out_jpg.read_bytes()
                    if len(data) < MAX_PREVIEW_BYTES and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
                        return data
        return None


def choose_entry(candidate, titles, added):
    entry_id = sanitize_id(candidate.id)
    if not entry_id or not ID_RE.fullmatch(entry_id):
        return "invalid id", None
    prompt = full_prompt(candidate.prompt)
    if not prompt:
        return "no full prompt", None
    if prompt_has_web_link(prompt):
        return "prompt contains web link", None
    if prompt_has_competitor_ad(prompt):
        return "prompt advertises another product", None
    if not candidate.post_url.startswith("https://"):
        return "invalid source URL", None
    if not (candidate.media_url or candidate.thumbnail_url):
        return "no preview media", None

    title = titles.get(entry_id) or derive_title(prompt, candidate.title)
    if not title or EAST_ASIAN.search(title):
        return "no English title", None

    mode = prompt_mode(candidate.mode, prompt)
    category = classify_category(candidate.category, prompt, mode)
    return "ready", {
        "id": entry_id,
        "title": title,
        "category": category,
        "model_version": candidate.model_version,
        "mode": mode,
        "duration": candidate.duration,
        "aspect_ratio": candidate.aspect_ratio,
        "language": prompt_language(prompt, candidate.language),
        "prompt": prompt,
        "creator": candidate.creator,
        "post_url": candidate.post_url,
        "thumbnail": candidate.thumbnail_url or candidate.media_url,
        "video_url": candidate.media_url if candidate.media_url.endswith(".mp4") else "",
        "date_added": added,
        "likes": candidate.likes,
    }


def read_local(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def write_if_changed(path, content):
    if path.exists() and path.read_bytes() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temp = Path(staged.name)
        try:
            staged.write(content)
            staged.close()
            temp.chmod(0o644)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sync(root=ROOT, sources=None):
    loaded, candidates = discover(SOURCES if sources is None else sources, root=root)
    if not loaded:
        print("No source loaded. No files changed.")
        return 1

    data = root / "data"
    existing = read_local(data / "prompts.json", [])
    verification = read_local(data / "verification.json", {})
    titles = read_local(data / "english-titles.json", {})
    published_ids = {entry["id"] for entry in existing}
    published_prompts = {normalize_prompt(entry["prompt"]) for entry in existing}

    # Sort by source priority (official PixVerse & Replicate first) then deterministic ID
    ordered = sorted(candidates, key=lambda c: (c.priority, c.id))
    seen_ids = set(published_ids)
    seen_prompts = set(published_prompts)
    results = Counter()
    ready = []
    added = datetime.now(timezone.utc).date().isoformat()

    for cand in ordered:
        cid = sanitize_id(cand.id)
        norm_p = normalize_prompt(cand.prompt) if cand.prompt else ""
        if cid in seen_ids:
            results["already published or duplicate id"] += 1
            continue
        if norm_p and norm_p in seen_prompts:
            results["duplicate prompt"] += 1
            continue
        status, entry = choose_entry(cand, titles, added)
        if not entry:
            results[status] += 1
            verification[cid or cand.id] = {
                "status": status,
                "post_url": cand.post_url,
                "creator": cand.creator,
                "model_version": cand.model_version,
                "checked_at": added,
            }
            continue
        seen_ids.add(entry["id"])
        seen_prompts.add(norm_p)
        ready.append((cand, entry))

    new_entries = []
    new_previews = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        previews = list(pool.map(download_preview, (cand for cand, _ in ready)))
    for (cand, entry), preview in zip(ready, previews):
        if preview:
            new_entries.append(entry)
            new_previews[entry["id"]] = preview
            verification[entry["id"]] = {
                "status": "found",
                "post_url": entry["post_url"],
                "creator": entry["creator"],
                "model_version": entry["model_version"],
                "source": cand.source_name or entry["creator"],
                "prompt_sha256": prompt_sha256(entry["prompt"]),
                "prompt_matched": cand.prompt_verified_in_source,
                "media_url": cand.thumbnail_url or cand.media_url,
                "preview_bytes": len(preview),
                "checked_at": added,
            }
        else:
            results["no preview under 60 KB"] += 1
            verification[entry["id"]] = {
                "status": "no preview under 60 KB",
                "post_url": entry["post_url"],
                "creator": entry["creator"],
                "model_version": entry["model_version"],
                "checked_at": added,
            }

    entries = existing + new_entries
    for entry in entries:
        write_if_changed(data / "prompts" / f"{entry['id']}.txt", entry["prompt"].encode("utf-8"))
    for entry_id, preview in new_previews.items():
        write_if_changed(root / "previews" / f"{entry_id}.jpg", preview)
    write_if_changed(data / "verification.json", json_bytes(verification))
    write_if_changed(data / "prompts.json", json_bytes(entries))

    print(f"Candidates discovered: {len(candidates)}")
    print(f"Published: {len(new_entries)} new, {len(entries)} total, "
          f"{len({entry['creator'].lower() for entry in entries})} creators")
    for reason, count in sorted(results.items()):
        print(f"{reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(sync())
