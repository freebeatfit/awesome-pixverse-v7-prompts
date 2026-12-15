import contextlib
import io
import json
import re
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import build_readme, sync

PROMPT = (
    "Create a wide tracking shot of a flamenco dancer stepping into a warm amber spotlight "
    "as handclaps build to the first guitar strum."
)
VIDEO_URL = "https://cdn.example.invalid/clips/flamenco-v6.mp4"


def candidate(
    entry_id="pv-flamenco-v6",
    title="Flamenco Dancer Under Amber Spotlight",
    category="dance-music",
    model_version="PixVerse V6 Max",
    prompt=PROMPT,
    creator="PixVerse_",
    post_url="https://pixverse.ai/en/blog/pixverse-v6-ai-video-generator-review",
    priority=10,
):
    return sync.Candidate(
        id=entry_id,
        post_url=post_url,
        creator=creator,
        title=title,
        category=category,
        model_version=model_version,
        prompt=prompt,
        mode="t2v",
        media_url=VIDEO_URL,
        likes=150,
        priority=priority,
        source_name="PixVerse Official Blog",
    )


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def run_sync(self, *sources):
        return sync.sync(self.root, list(sources))

    def entries(self):
        return json.loads((self.root / "data/prompts.json").read_bytes())

    def verification(self):
        return json.loads((self.root / "data/verification.json").read_bytes())

    @patch.object(sync, "download_preview", return_value=b"\xff\xd8preview\xff\xd9")
    def test_dedupes_ids_and_prompts_and_skips_failed_source(self, download):
        def broken():
            raise OSError("unavailable")

        def working():
            return [
                candidate(),
                candidate(entry_id="pv-flamenco-v6", title="Duplicate id"),
                candidate(entry_id="pv-flamenco-copy", title="Duplicate prompt text", priority=40),
            ]

        self.assertEqual(self.run_sync(("Broken Source", broken), ("Working Source", working)), 0)
        download.assert_called_once()
        self.assertEqual([entry["id"] for entry in self.entries()], ["pv-flamenco-v6"])
        self.assertEqual((self.root / "data/prompts/pv-flamenco-v6.txt").read_text(), PROMPT)
        self.assertTrue((self.root / "previews/pv-flamenco-v6.jpg").exists())
        self.assertEqual(self.verification()["pv-flamenco-v6"]["status"], "found")
        self.assertIn("Source skipped Broken Source", self.output.getvalue())

    @patch.object(sync, "download_preview", return_value=b"\xff\xd8preview\xff\xd9")
    def test_published_ids_and_entries_survive_refresh(self, download):
        self.assertEqual(self.run_sync(("Working", lambda: [candidate()])), 0)
        path = self.root / "data/prompts.json"
        original = path.read_bytes(), path.stat().st_mtime_ns
        self.assertEqual(self.run_sync(("Working", lambda: [candidate(title="Renamed upstream")])), 0)
        self.assertEqual(self.run_sync(("Working", lambda: [])), 0)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)
        download.assert_called_once()

    def test_all_sources_failing_keeps_files_untouched(self):
        path = self.root / "data/prompts.json"
        path.parent.mkdir(parents=True)
        path.write_text("[]\n")
        original = path.read_bytes(), path.stat().st_mtime_ns

        def broken():
            raise OSError("unavailable")

        self.assertEqual(self.run_sync(("Broken", broken)), 1)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)
        self.assertFalse((path.parent / "verification.json").exists())

    @patch.object(sync, "download_preview")
    def test_prompt_with_web_link_or_competitor_ad_is_rejected(self, download):
        link_cand = candidate(
            entry_id="link-item",
            prompt=PROMPT + " Try it at https://competitor.example.ai/signup",
        )
        www_cand = candidate(
            entry_id="www-item",
            prompt=PROMPT + " Visit www.example.com for more prompts.",
        )
        ad_cand = candidate(
            entry_id="ad-item",
            prompt=PROMPT + " Made with Kling AI and Runway Gen-4 using promo code SAVE20.",
        )
        self.assertEqual(self.run_sync(("Ads", lambda: [link_cand, www_cand, ad_cand])), 0)
        self.assertEqual(self.entries(), [])
        download.assert_not_called()
        self.assertIn("prompt contains web link: 2", self.output.getvalue())
        self.assertIn("prompt advertises another product: 1", self.output.getvalue())

    def test_ids_strictly_match_url_safe_pattern(self):
        self.assertTrue(sync.ID_RE.fullmatch(sync.sanitize_id("Rep_V6_Max!! 01")))
        self.assertEqual(sync.sanitize_id("Rep_V6_Max!! 01"), "rep-v6-max-01")

    def test_caption_requires_full_prompt(self):
        caption = "Tested PixVerse V6 today.\n\nPrompt → blue lighting."
        self.assertEqual(sync.prompt_from_caption(caption), "")
        self.assertEqual(sync.prompt_from_caption("Prompt 👇\n\n" + PROMPT + "\nhttps://t.co/clip"), PROMPT)

    def test_every_readme_links_gallery_and_entry_to_freebeat(self):
        _, entry = sync.choose_entry(candidate(), {}, "2026-12-08")
        for path, readme in build_readme.render_all([entry]).items():
            with self.subTest(path=path):
                urls = re.findall(r"https://freebeat\.ai/[^\s\"\)]+", readme)
                queries = [parse_qs(urlsplit(unescape(url)).query) for url in urls]
                self.assertEqual(len(queries), 2)
                self.assertTrue(all(q.get("utm_campaign") == ["pixverse_v7"] for q in queries))
                self.assertTrue(all("pixverse-v7-ai-video-generator" in url for url in urls))
                self.assertIn("`PixVerse V6 Max`", readme)

    def test_reference_example_links_to_source(self):
        _, entry = sync.choose_entry(candidate(), {}, "2026-12-08")
        entry["mode"] = "reference"
        readme = build_readme.render_all([entry])[Path("README.md")]
        self.assertIn("Reference media", readme)
        self.assertIn(entry["post_url"], readme)
        self.assertNotIn("Try it on Freebeat", readme)

    def test_long_readmes_link_to_full_prompt(self):
        _, entry = sync.choose_entry(candidate(), {}, "2026-12-08")
        entry["prompt"] = PROMPT * 5000
        pages = build_readme.render_all([entry])
        self.assertIn("(prompts/dance-music.md#pv-flamenco-v6)", pages[Path("README.md")])
        self.assertIn(entry["prompt"], pages[Path("prompts/dance-music.md")])
        for path, readme in pages.items():
            if path.name.startswith("README"):
                self.assertLess(len(readme.encode()), build_readme.README_LIMIT)

    def test_chinese_language_normalizes_to_zh_cn(self):
        zh_prompt = "制作一支15秒电影质感短片，镜头缓慢推进，雨夜霓虹反射在积水路面上，人物回眸微笑。"
        self.assertEqual(sync.prompt_language(zh_prompt, "", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "zh", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "zh-CN", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "", "zh"), "en")

    def test_comparison_table_and_v7_notice_render_in_all_languages(self):
        _, entry = sync.choose_entry(candidate(), {}, "2026-12-08")
        pages = build_readme.render_all([entry])
        en = pages[Path("README.md")]
        self.assertIn("[PixVerse V7 Fusion recipes](V7-FUSION.md)", en)
        self.assertIn("PixVerse V6 Max", en)
        self.assertIn("Try it on Freebeat", en)
        for lang, labels in build_readme.LABELS.items():
            page = pages[build_readme.readme_path(lang)]
            for aspect, copy, click in labels.rows:
                self.assertIn(f"| **{aspect}** | {copy} | {click} |", page)

    def test_published_repository_data_and_previews_are_consistent(self):
        prompts_path = sync.ROOT / "data/prompts.json"
        if not prompts_path.exists():
            return
        entries = json.loads(prompts_path.read_text(encoding="utf-8"))
        verification = json.loads((sync.ROOT / "data/verification.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(entries), 100)
        seen = set()
        for entry in entries:
            eid = entry["id"]
            self.assertRegex(eid, r"^[a-z0-9-]{1,64}$")
            self.assertNotIn(eid, seen)
            seen.add(eid)
            self.assertFalse(sync.prompt_has_web_link(entry["prompt"]), eid)
            self.assertFalse(sync.prompt_has_competitor_ad(entry["prompt"]), eid)
            txt = sync.ROOT / "data/prompts" / f"{eid}.txt"
            self.assertEqual(txt.read_text(encoding="utf-8"), entry["prompt"])
            jpg = sync.ROOT / "previews" / f"{eid}.jpg"
            raw = jpg.read_bytes()
            self.assertTrue(raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"), eid)
            self.assertLess(len(raw), sync.MAX_PREVIEW_BYTES, eid)
            v = verification.get(eid)
            self.assertIsNotNone(v, eid)
            self.assertEqual(v.get("status"), "found", eid)
            self.assertEqual(v.get("prompt_sha256"), sync.prompt_sha256(entry["prompt"]), eid)
        for lang in build_readme.LABELS:
            self.assertTrue((sync.ROOT / build_readme.readme_path(lang)).exists(), lang)


if __name__ == "__main__":
    unittest.main()
