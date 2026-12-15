#!/usr/bin/env python3
import argparse
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path
from urllib.parse import urlencode

try:
    from .sync import CATEGORIES, ROOT, read_local, write_if_changed
except ImportError:
    from sync import CATEGORIES, ROOT, read_local, write_if_changed

TOOL = "https://freebeat.ai/pixverse-v7-ai-video-generator"
REPO = "https://github.com/freebeatfit/awesome-pixverse-v7-prompts"
STAND_IN_MODES = {"t2v", "i2v"}
MODE_NAMES = {
    "t2v": "Text → video",
    "i2v": "Image → video",
    "reference": "Reference media",
    "transition": "First/last frame",
    "extend": "Extend a clip",
}
README_LIMIT = 512_000
PUBLIC_SOURCES = {
    "PixVerse Blog": "https://pixverse.ai/en/blog",
    "Replicate PixVerse": "https://replicate.com/pixverse",
    "prmpt.bio": "https://prmpt.bio/prmptbio/1XJzTL",
    "Runware Docs": "https://runware.ai/docs/models/pixverse-v6/examples",
    "PixelDojo": "https://pixeldojo.ai/guides/pixverse-v6-prompting-guide",
    "fal.ai": "https://fal.ai/explore/pixverse",
    "WaveSpeed": "https://wavespeed.ai/en/collections/pixverse",
}


@dataclass(frozen=True)
class Labels:
    language: str
    counts: str
    make: str
    intro: str
    comparison: str
    columns: tuple
    rows: tuple
    contents: str
    categories: tuple
    prompt: str
    full_prompt: str
    try_it: str
    skill: str
    skill_text: str
    add: str
    issue: str
    pull_request: str
    star: str
    credits: str
    credit_text: str


LABELS = {
    "en": Labels(
        "English",
        "{prompts} creator-credited PixVerse prompts across {creators} sources, updated daily",
        "Make one now",
        "Start with the [PixVerse V7 Fusion recipes](V7-FUSION.md) for music videos, dance and lyric clips. The gallery below credits the model used for each preview. On Freebeat, the V7 page currently uses **PixVerse V6 Max** for text-to-video and image-to-video.",
        "Using these prompts on Freebeat",
        ("Copy from the gallery", "Create on Freebeat"),
        (
            ("Prompt", "Open the prompt and copy its text", "Paste it into the video generator"),
            ("Inputs", "Read the version and example", "Subscribers can use text or a starting image with V6 Max"),
        ),
        "Contents",
        (
            "Dance & Music Videos",
            "Cinematic & Short Films",
            "Character & Dialogue",
            "Effects & Transformations",
            "Anime & Animation",
            "Product & Ads",
            "Nature & Drone",
            "Horror & Fantasy",
            "More",
        ),
        "Prompt",
        "Read the full prompt",
        "Try it on Freebeat",
        "Install as a skill",
        "Use these PixVerse prompts directly inside Claude Code or Codex.",
        "Add a prompt",
        "Submit an issue",
        "Open a pull request",
        "Star this repo to find it again — or add a verified PixVerse prompt.",
        "Credits",
        "Prompts and previews belong to the creators and showcases linked on each entry. Thanks to the public sources that shared them:",
    ),
    "pt": Labels(
        "Português",
        "{prompts} prompts de PixVerse com créditos aos criadores de {creators} fontes, atualizados diariamente",
        "Crie um vídeo agora",
        "Comece com as [receitas PixVerse V7 Fusion](V7-FUSION.md) para clipes musicais, dança e letras. A galeria indica qual modelo gerou cada prévia. No Freebeat, a página V7 usa **PixVerse V6 Max** para gerar vídeos a partir de texto ou imagem.",
        "Como usar os prompts no Freebeat",
        ("Copiar da galeria", "Criar no Freebeat"),
        (
            ("Prompt", "Abra e copie o texto", "Cole no gerador de vídeo"),
            ("Entradas", "Confira o modelo e o exemplo", "Assinantes podem usar texto ou uma imagem com V6 Max"),
        ),
        "Índice",
        (
            "Dança e videoclipes",
            "Cinema e curtas-metragens",
            "Personagens e diálogo",
            "Efeitos e transformações",
            "Anime e animação",
            "Produtos e anúncios",
            "Natureza e drone",
            "Terror e fantasia",
            "Mais",
        ),
        "Prompt",
        "Leia o prompt completo",
        "Experimente no Freebeat",
        "Instale como skill",
        "Use estes prompts do PixVerse diretamente no Claude Code ou no Codex.",
        "Adicione um prompt",
        "Abra uma issue",
        "Abra um pull request",
        "Dê uma estrela ao repositório para encontrá-lo de novo — ou envie um prompt verificado.",
        "Créditos",
        "Os prompts e prévias pertencem aos criadores e vitrines citados em cada item. Agradecemos às fontes públicas:",
    ),
    "es": Labels(
        "Español",
        "{prompts} prompts de PixVerse con créditos a sus creadores de {creators} fuentes, actualizados a diario",
        "Crea un vídeo ahora",
        "Empieza con las [recetas de PixVerse V7 Fusion](V7-FUSION.md) para videoclips, baile y vídeos con letras. La galería indica qué modelo generó cada vista previa. En Freebeat, la página de V7 usa **PixVerse V6 Max** para generar vídeos a partir de texto o imagen.",
        "Cómo usar los prompts en Freebeat",
        ("Copiar de la galería", "Crear en Freebeat"),
        (
            ("Prompt", "Abre y copia el texto", "Pégalo en el generador de vídeo"),
            ("Entradas", "Consulta el modelo y el ejemplo", "Los suscriptores pueden usar texto o una imagen con V6 Max"),
        ),
        "Índice",
        (
            "Baile y videoclips",
            "Cine y cortometrajes",
            "Personajes y diálogo",
            "Efectos y transformaciones",
            "Anime y animación",
            "Productos y anuncios",
            "Naturaleza y dron",
            "Terror y fantasía",
            "Más",
        ),
        "Prompt",
        "Lee el prompt completo",
        "Pruébalo en Freebeat",
        "Instala la skill",
        "Usa estos prompts de PixVerse directamente en Claude Code o Codex.",
        "Añade un prompt",
        "Abre una issue",
        "Abre un pull request",
        "Dale una estrella al repositorio para volver a encontrarlo — o añade un prompt verificado.",
        "Créditos",
        "Los prompts y vistas previas pertenecen a los creadores y galerías enlazados en cada entrada. Gracias a las fuentes públicas:",
    ),
    "ja": Labels(
        "日本語",
        "{creators} の公開ソースから出典付き PixVerse プロンプト {prompts} 件を毎日更新",
        "今すぐ動画を作る",
        "ミュージックビデオやダンス、リリック動画には [PixVerse V7 Fusion の作例プロンプト](V7-FUSION.md) をご覧ください。各プレビューには生成モデルを記載しています。Freebeat の V7 ページでは、現在 **PixVerse V6 Max** でテキストや画像から動画を作成できます。",
        "Freebeat での使い方",
        ("ギャラリーからコピー", "Freebeat で作成"),
        (
            ("プロンプト", "開いてテキストをコピー", "動画ジェネレーターに貼り付け"),
            ("入力", "モデルと作例を確認", "加入者は V6 Max にテキストか開始画像を入力できます"),
        ),
        "目次",
        (
            "ダンス・ミュージックビデオ",
            "シネマティック・短編映画",
            "キャラクター・会話",
            "エフェクト・トランジション",
            "アニメ・アニメーション",
            "商品・広告",
            "自然・ドローン空撮",
            "ホラー・ファンタジー",
            "その他",
        ),
        "プロンプト",
        "プロンプト全文を見る",
        "Freebeat で試す",
        "スキルとしてインストール",
        "Claude Code や Codex からこれらの PixVerse プロンプトを直接使えます。",
        "プロンプトを追加",
        "Issue を作成",
        "プルリクエストを作成",
        "また見つけられるようにスターを付けるか、検証済みプロンプトを追加してください。",
        "クレジット",
        "プロンプトとプレビューは各項目にリンクされたクリエイターおよび公開ギャラリーに帰属します。",
    ),
    "ko": Labels(
        "한국어",
        "{creators}개 출처에서 출처를 표시한 PixVerse 프롬프트 {prompts}개, 매일 업데이트",
        "지금 영상 만들기",
        "뮤직비디오, 댄스, 가사 영상은 [PixVerse V7 Fusion 프롬프트 예시](V7-FUSION.md)부터 살펴보세요. 각 미리보기에는 사용한 모델을 표시했습니다. 현재 Freebeat의 V7 페이지는 **PixVerse V6 Max**로 텍스트나 이미지에서 영상을 만듭니다.",
        "Freebeat에서 프롬프트 사용하기",
        ("갤러리에서 복사", "Freebeat에서 만들기"),
        (
            ("프롬프트", "열어서 텍스트 복사", "영상 생성기에 붙여넣기"),
            ("입력", "모델과 예시 확인", "구독자는 V6 Max에 텍스트나 시작 이미지를 입력할 수 있습니다"),
        ),
        "목차",
        (
            "댄스 및 뮤직비디오",
            "시네마틱 및 단편 영화",
            "캐릭터 및 대화",
            "효과 및 전환",
            "애니메이션",
            "제품 및 광고",
            "자연 및 드론",
            "호러 및 판타지",
            "기타",
        ),
        "프롬프트",
        "전체 프롬프트 보기",
        "Freebeat에서 사용해 보기",
        "스킬 설치",
        "Claude Code나 Codex에서 이 PixVerse 프롬프트를 바로 사용하세요.",
        "프롬프트 추가",
        "이슈 등록",
        "풀 리퀘스트 열기",
        "다시 찾을 수 있도록 저장소에 별을 남기거나 검증된 프롬프트를 추가해 주세요.",
        "크레딧",
        "프롬프트와 미리보기는 각 항목에 링크된 크리에이터 및 공개 쇼케이스에 귀속됩니다.",
    ),
    "de": Labels(
        "Deutsch",
        "{prompts} PixVerse-Prompts mit Urheberangabe aus {creators} Quellen, täglich aktualisiert",
        "Jetzt ein Video erstellen",
        "Die [PixVerse-V7-Fusion-Vorlagen](V7-FUSION.md) helfen bei Musikvideos, Tanzclips und Lyric-Videos. Zu jeder Vorschau steht das verwendete Modell. Die V7-Seite bei Freebeat nutzt derzeit **PixVerse V6 Max** für Videos aus Text oder Bild.",
        "Prompts bei Freebeat verwenden",
        ("Aus der Galerie kopieren", "Bei Freebeat erstellen"),
        (
            ("Prompt", "Text öffnen und kopieren", "In den Videogenerator einfügen"),
            ("Eingaben", "Modell und Beispiel ansehen", "Abonnenten können Text oder ein Startbild mit V6 Max verwenden"),
        ),
        "Inhalt",
        (
            "Tanz & Musikvideos",
            "Kino & Kurzfilme",
            "Charaktere & Dialog",
            "Effekte & Übergänge",
            "Anime & Animation",
            "Produkt & Werbung",
            "Natur & Drohne",
            "Horror & Fantasy",
            "Mehr",
        ),
        "Prompt",
        "Ganzen Prompt lesen",
        "In Freebeat ausprobieren",
        "Als Skill installieren",
        "Nutze diese PixVerse-Prompts direkt in Claude Code oder Codex.",
        "Prompt hinzufügen",
        "Issue erstellen",
        "Pull Request öffnen",
        "Gib dem Repository einen Stern, damit du es wiederfindest — oder reiche einen Prompt ein.",
        "Danksagung",
        "Prompts und Vorschaubilder gehören den verlinkten Kreativen und Showcases. Danke an die öffentlichen Quellen:",
    ),
    "fr": Labels(
        "Français",
        "{prompts} prompts PixVerse crédités à leurs créateurs issus de {creators} sources, mis à jour chaque jour",
        "Créez une vidéo maintenant",
        "Commencez par les [recettes PixVerse V7 Fusion](V7-FUSION.md) pour clips musicaux, danse et vidéos de paroles. La galerie indique le modèle utilisé pour chaque aperçu. Sur Freebeat, la page V7 utilise actuellement **PixVerse V6 Max** pour créer des vidéos à partir d’un texte ou d’une image.",
        "Utiliser ces prompts sur Freebeat",
        ("Copier depuis la galerie", "Créer sur Freebeat"),
        (
            ("Prompt", "Ouvrir et copier le texte", "Coller dans le générateur vidéo"),
            ("Entrées", "Consulter le modèle et l’exemple", "Les abonnés peuvent utiliser du texte ou une image avec V6 Max"),
        ),
        "Sommaire",
        (
            "Danse et clips musicaux",
            "Cinéma et courts métrages",
            "Personnages et dialogue",
            "Effets et transformations",
            "Anime et animation",
            "Produits et publicités",
            "Nature et drone",
            "Horreur et fantastique",
            "Autres",
        ),
        "Prompt",
        "Lire le prompt complet",
        "Essayer sur Freebeat",
        "Installer comme skill",
        "Utilisez ces prompts PixVerse directement dans Claude Code ou Codex.",
        "Ajouter un prompt",
        "Ouvrir une issue",
        "Ouvrir une pull request",
        "Ajoutez une étoile au dépôt pour le retrouver — ou proposez un prompt vérifié.",
        "Crédits",
        "Les prompts et aperçus appartiennent aux créateurs et galeries cités sur chaque entrée. Merci aux sources publiques :",
    ),
    "zh-CN": Labels(
        "简体中文",
        "收录来自 {creators} 个公开来源的 {prompts} 条 PixVerse 提示词，每日更新",
        "现在就做一支视频",
        "做 MV、舞蹈或歌词视频，先看 [PixVerse V7 Fusion 提示词模板](V7-FUSION.md)。下方图库逐条标注预览所用的模型。目前 Freebeat 的 V7 页面由 **PixVerse V6 Max** 提供文生视频和图生视频。",
        "怎么在 Freebeat 使用这些提示词",
        ("从图库复制", "在 Freebeat 生成"),
        (
            ("提示词", "展开并复制文本", "粘贴进视频生成框"),
            ("素材", "确认预览用的模型", "订阅用户可给 V6 Max 一段描述或一张首帧图"),
        ),
        "目录",
        (
            "舞蹈与音乐视频",
            "电影感与剧情短片",
            "人物表演与对白",
            "特效、运镜与转场",
            "二次元与动画",
            "产品与商业广告",
            "自然风光与航拍",
            "奇幻、科幻与惊悚",
            "更多",
        ),
        "提示词",
        "阅读完整提示词",
        "在 Freebeat 试做",
        "安装为技能",
        "在 Claude Code 或 Codex 中直接调用这些 PixVerse 提示词。",
        "提交提示词",
        "提交 Issue",
        "发起 Pull Request",
        "给仓库点个 Star 下次直接找到，也欢迎提交新的 PixVerse 提示词。",
        "鸣谢",
        "提示词与预览画面归每条所链接的创作者及公开展示页所有，感谢以下公开来源：",
    ),
}


def freebeat_url():
    query = {"utm_source": "github", "utm_medium": "awesome_repo", "utm_campaign": "pixverse_v7"}
    return f"{TOOL}?{urlencode(query)}"


def readme_path(language):
    return Path("README.md" if language == "en" else f"README.{language}.md")


def code_block(prompt):
    longest = max((len(run) for run in re.findall(r"`+", prompt)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{prompt}\n{fence}"


def image_link(entry, width, prefix="", *, href):
    url = escape(href, quote=True)
    title = escape(entry["title"], quote=True)
    path = f"{prefix}previews/{entry['id']}.jpg"
    return f'<a href="{url}"><img src="{path}" width="{width}" alt="{title}" title="{title}"></a>'


def rank(entry):
    ver_order = {
        "PixVerse V7": 0,
        "PixVerse V6 Max": 1,
        "PixVerse V6": 2,
        "PixVerse C1": 3,
        "PixVerse V5.6": 4,
        "PixVerse V5.5": 5,
        "PixVerse V5": 6,
    }
    return -entry.get("likes", 0), ver_order.get(entry.get("model_version", ""), 9), entry["id"]


def hero(grouped):
    dance, *other_groups = grouped.values()
    picks = dance[:3]
    picks.extend(group[0] for group in other_groups if group)
    picked = {entry["id"] for entry in picks}
    extras = sorted(
        (entry for group in grouped.values() for entry in group if entry["id"] not in picked),
        key=rank,
    )
    return (picks + extras)[:9]


def render_entry(entry, labels, compact, prefix=""):
    entry_id = entry["id"]
    text = entry["prompt"]
    model = entry.get("model_version", "PixVerse V6")
    mode = entry["mode"]
    example = MODE_NAMES[mode]
    cta = f" · **[{labels.try_it} →]({freebeat_url()})**" if mode in STAND_IN_MODES else ""
    lines = [
        f'<a id="{entry_id}"></a>',
        f"### {escape(entry['title'])}",
        "",
        image_link(entry, 260, prefix, href=entry["post_url"]),
        "",
        f"[@{entry['creator']}]({entry['post_url']}) · `{model}` · {example}{cta}",
        "",
        "<details>",
        f"<summary>{labels.prompt}</summary>",
        "",
        code_block("\n".join(text.splitlines()[:3])[:250] + "…" if compact else text),
        "",
    ]
    if compact:
        lines += [f"[{labels.full_prompt}](prompts/{entry['category']}.md#{entry_id})", ""]
    lines += ["</details>", ""]
    return "\n".join(lines)


def render_readme(language, grouped, compact):
    labels = LABELS[language]
    entries = [entry for group in grouped.values() for entry in group]
    names = dict(zip(CATEGORIES, labels.categories, strict=True))
    language_row = " | ".join(
        f"**{other.language}**" if code == language else f"[{other.language}]({readme_path(code)})"
        for code, other in LABELS.items()
    )
    counts = labels.counts.format(prompts=len(entries), creators=len({e["creator"].lower() for e in entries}))
    lines = [language_row, "", "# Awesome PixVerse V7 Prompts", ""]
    images = hero(grouped)
    for start in range(0, len(images), 3):
        cells = " ".join(image_link(entry, 240, href=f"#{entry['id']}") for entry in images[start:start + 3])
        lines.append(f'<p align="center">{cells}</p>')
    lines += [
        "",
        f"**{counts}**",
        "",
        f"**[▶ {labels.make} →]({freebeat_url()})**",
        "",
        labels.intro,
        "",
        f"## {labels.comparison}",
        "",
        f"|  | {labels.columns[0]} | {labels.columns[1]} |",
        "| --- | --- | --- |",
    ]
    lines.extend(f"| **{aspect}** | {copy} | {click} |" for aspect, copy, click in labels.rows)
    lines += ["", f"## {labels.contents}", ""]
    lines.extend(f"- [{names[key]}](#{key}) ({len(group)})" for key, group in grouped.items() if group)
    lines += [f"- [{labels.skill}](#install-as-a-skill)", f"- [{labels.add}](#add-a-prompt)", ""]
    for key, group in grouped.items():
        if group:
            lines += [f'<a id="{key}"></a>', f"## {names[key]}", ""]
            lines.extend(render_entry(entry, labels, compact) for entry in group)
    sources = " · ".join(f"[{name}]({url})" for name, url in PUBLIC_SOURCES.items())
    lines += [
        '<a id="install-as-a-skill"></a>',
        f"## {labels.skill}",
        "",
        f"{labels.skill_text} [SKILL.md](SKILL.md)",
        "",
        '<a id="add-a-prompt"></a>',
        f"## {labels.add}",
        "",
        f"[{labels.issue}]({REPO}/issues/new?template=add-a-prompt.yml) · "
        f"[{labels.pull_request}]({REPO}/compare)",
        "",
        f"★ **{labels.star}**",
        "",
        f"## {labels.credits}",
        "",
        labels.credit_text + " " + sources,
        "",
        "[MIT](LICENSE)",
        "",
    ]
    return "\n".join(lines)


def render_all(entries):
    grouped = {category: [] for category in CATEGORIES}
    for entry in sorted(entries, key=rank):
        grouped[entry["category"]].append(entry)
    pages = {readme_path(lang): render_readme(lang, grouped, compact=False) for lang in LABELS}
    if all(len(page.encode("utf-8")) < README_LIMIT for page in pages.values()):
        return pages
    pages = {readme_path(lang): render_readme(lang, grouped, compact=True) for lang in LABELS}
    if any(len(page.encode("utf-8")) >= README_LIMIT for page in pages.values()):
        raise ValueError("README exceeds the 512 KB limit even with prompt excerpts")
    for category, title in zip(CATEGORIES, LABELS["en"].categories, strict=True):
        if grouped[category]:
            rendered = "\n".join(render_entry(entry, LABELS["en"], False, "../") for entry in grouped[category])
            pages[Path("prompts") / f"{category}.md"] = f"# {title}\n\n[Back to the gallery](../README.md#{category})\n\n{rendered}"
    return pages


def main():
    parser = argparse.ArgumentParser(description="Generate the localized PixVerse V7 prompt galleries.")
    parser.add_argument("--check", action="store_true", help="Fail if generated Markdown is stale.")
    args = parser.parse_args()
    entries = read_local(ROOT / "data/prompts.json", None)
    if entries is None:
        parser.error("data/prompts.json is missing; run scripts/sync.py first")
    stale = []
    for name, page in render_all(entries).items():
        path = ROOT / name
        expected = page.encode("utf-8")
        if args.check:
            if not path.exists() or path.read_bytes() != expected:
                stale.append(str(name))
        else:
            write_if_changed(path, expected)
    if stale:
        print("Stale files: " + ", ".join(stale))
        return 1
    print("README and category pages are current." if args.check else "Generated README and category pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
