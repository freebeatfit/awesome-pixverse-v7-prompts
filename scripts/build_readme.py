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
        "{prompts} verified PixVerse prompts across {creators} sources, updated daily",
        "Make one now",
        "PixVerse V7 is announced as coming (not yet released) and is reported to bring "
        "**up to 60-second single-pass video with native audio**. Every prompt here runs today "
        "on Freebeat with **PixVerse V6 Max** — and automatically switches to **PixVerse V7** the day it launches.",
        "README vs. one click on Freebeat",
        ("Copy from README", "One click on Freebeat"),
        (
            ("Prompt", "Copy, paste, adjust", "Already filled in, press create"),
            ("Model", "Switch V5 / C1 / V6 tools manually", "Runs on **PixVerse V6 Max** today, **V7** on launch day"),
            ("References", "Find a tool that takes them", "Text, image, video and audio"),
            ("Frame", "Set it yourself", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 in one tap"),
            ("Start", "New account at every tool", "Up to **1,300 free credits**"),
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
        "{prompts} prompts verificados do PixVerse de {creators} fontes, atualizados diariamente",
        "Crie um vídeo agora",
        "O PixVerse V7 foi anunciado como próximo lançamento (ainda não disponível) e promete "
        "**vídeos em passagem única de até 60 segundos com áudio nativo**. Todos os prompts aqui rodam hoje "
        "no Freebeat com **PixVerse V6 Max** — e no **PixVerse V7** no dia em que for lançado.",
        "README vs. um clique no Freebeat",
        ("Copiar do README", "Um clique no Freebeat"),
        (
            ("Prompt", "Copie, cole e ajuste", "Já preenchido, é só clicar em criar"),
            ("Modelo", "Alterne entre V5 / C1 / V6 manualmente", "Roda no **PixVerse V6 Max** hoje e no **V7** no lançamento"),
            ("Referências", "Procure uma ferramenta compatível", "Texto, imagem, vídeo e áudio"),
            ("Formato", "Configure manualmente", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 em um toque"),
            ("Início", "Uma conta nova em cada ferramenta", "Até **1.300 créditos grátis**"),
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
        "{prompts} prompts verificados de PixVerse de {creators} fuentes, actualizados a diario",
        "Crea un vídeo ahora",
        "PixVerse V7 está anunciado pero aún no se ha lanzado; se espera que ofrezca "
        "**vídeos de hasta 60 segundos en una sola pasada con audio nativo**. Cada prompt aquí funciona hoy "
        "en Freebeat con **PixVerse V6 Max** — y en **PixVerse V7** el día de su lanzamiento.",
        "README vs. un clic en Freebeat",
        ("Copiar del README", "Un clic en Freebeat"),
        (
            ("Prompt", "Copia, pega y ajusta", "Ya rellenado, pulsa crear"),
            ("Modelo", "Cambia entre V5 / C1 / V6 manualmente", "Funciona hoy con **PixVerse V6 Max** y con **V7** al lanzarse"),
            ("Referencias", "Busca una herramienta compatible", "Texto, imagen, vídeo y audio"),
            ("Formato", "Ajústalo tú mismo", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 en un toque"),
            ("Inicio", "Cuenta nueva en cada herramienta", "Hasta **1.300 créditos gratis**"),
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
        "{creators} の公開ソースから検証済み PixVerse プロンプト {prompts} 件を毎日更新",
        "今すぐ動画を作る",
        "PixVerse V7 は近日公開予定（未リリース）と発表されており、**ネイティブ音声付きで最長 60 秒の一括生成**に対応すると報じられています。"
        "掲載されているすべてのプロンプトは、今日から Freebeat で **PixVerse V6 Max** を使ってすぐ実行でき、**PixVerse V7** 公開当日から V7 で動きます。",
        "README からコピー vs. Freebeat でワンクリック",
        ("README からコピー", "Freebeat でワンクリック"),
        (
            ("プロンプト", "コピーして貼り付け、微調整", "入力済み、作成を押すだけ"),
            ("モデル", "V5 / C1 / V6 を手動で切り替え", "今日は **PixVerse V6 Max**、公開当日から **V7** に対応"),
            ("参照素材", "対応ツールを自分で探す", "テキスト・画像・動画・音声"),
            ("画面比率", "手動で設定", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 をワンタップ"),
            ("始め方", "ツールごとに新規登録", "最大 **1,300 無料クレジット**"),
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
        "{creators}개 출처에서 검증된 PixVerse 프롬프트 {prompts}개, 매일 업데이트",
        "지금 영상 만들기",
        "PixVerse V7은 출시 예고 단계(미출시)로, **네이티브 오디오와 함께 최대 60초 단일 패스 생성**을 지원할 것으로 알려져 있습니다. "
        "여기의 모든 프롬프트는 지금 Freebeat에서 **PixVerse V6 Max**로 바로 실행되며, **PixVerse V7** 출시 당일부터 V7로 실행됩니다.",
        "README 복사 vs. Freebeat 원클릭",
        ("README에서 복사", "Freebeat 원클릭"),
        (
            ("프롬프트", "복사, 붙여넣기, 직접 수정", "이미 입력됨, 생성만 클릭"),
            ("모델", "V5 / C1 / V6 도구를 직접 전환", "오늘은 **PixVerse V6 Max**, 출시 당일부터 **V7** 실행"),
            ("참조 자료", "지원 도구를 직접 찾기", "텍스트, 이미지, 영상, 오디오"),
            ("화면 비율", "직접 설정", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 한 번의 탭으로"),
            ("시작", "도구마다 새 계정 가입", "최대 **1,300 무료 크레딧**"),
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
        "{prompts} verifizierte PixVerse-Prompts aus {creators} Quellen, täglich aktualisiert",
        "Jetzt ein Video erstellen",
        "PixVerse V7 ist angekündigt (noch nicht veröffentlicht) und soll **bis zu 60 Sekunden Video "
        "in einem Durchgang mit nativem Ton** bringen. Jeder Prompt hier läuft heute auf Freebeat mit "
        "**PixVerse V6 Max** — und ab dem Starttag direkt auf **PixVerse V7**.",
        "README vs. ein Klick in Freebeat",
        ("Aus README kopieren", "Ein Klick in Freebeat"),
        (
            ("Prompt", "Kopieren, einfügen, anpassen", "Schon ausgefüllt, auf Erstellen klicken"),
            ("Modell", "Zwischen V5 / C1 / V6 selbst wechseln", "Läuft heute mit **PixVerse V6 Max**, ab Launch mit **V7**"),
            ("Referenzen", "Passendes Tool selbst suchen", "Text, Bild, Video und Audio"),
            ("Format", "Selbst einstellen", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 mit einem Klick"),
            ("Start", "Neues Konto bei jedem Tool", "Bis zu **1.300 Gratis-Credits**"),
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
        "{prompts} prompts PixVerse vérifiés issus de {creators} sources, mis à jour chaque jour",
        "Créez une vidéo maintenant",
        "PixVerse V7 est annoncé mais pas encore sorti : il devrait apporter **jusqu’à 60 secondes de vidéo "
        "en une seule passe avec audio natif**. Chaque prompt ici tourne dès aujourd’hui sur Freebeat avec "
        "**PixVerse V6 Max** — et sur **PixVerse V7** dès le jour de sa sortie.",
        "README vs. un clic dans Freebeat",
        ("Copier depuis le README", "Un clic dans Freebeat"),
        (
            ("Prompt", "Copiez, collez, ajustez", "Déjà rempli, cliquez sur créer"),
            ("Modèle", "Jonglez entre V5 / C1 / V6", "Tourne sur **PixVerse V6 Max** aujourd’hui, **V7** dès la sortie"),
            ("Références", "Trouvez un outil compatible", "Texte, image, vidéo et audio"),
            ("Format", "Réglez-le vous-même", "21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16 en un clic"),
            ("Départ", "Un nouveau compte sur chaque outil", "Jusqu’à **1 300 crédits gratuits**"),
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
        "收录来自 {creators} 个公开来源的 {prompts} 条实测验证 PixVerse 提示词，每日更新",
        "现在就做一支视频",
        "PixVerse V7 已预告即将发布（尚未正式上线），据称将支持**单次直出最长 60 秒视频与原生音频**。"
        "本仓库里的每一条提示词，今天即可在 Freebeat 上用 **PixVerse V6 Max** 一键生成，**PixVerse V7** 发布当天即无缝切换至 V7 运行。",
        "复制 README 提示词，还是一键打开 Freebeat",
        ("从 README 复制", "在 Freebeat 一键打开"),
        (
            ("提示词", "复制、粘贴、手动调整", "已自动填入，直接点生成"),
            ("模型版本", "自己找 V5 / C1 / V6 入口", "今天跑 **PixVerse V6 Max**，上线当天直连 **V7**"),
            ("参考素材", "自己找支持多参考的工具", "文字、图片、视频与音频"),
            ("画面比例", "每次手动设置", "一键切换 21:9 · 16:9 · 4:3 · 1:1 · 3:4 · 9:16"),
            ("上手门槛", "每个平台都要重注册", "最高领 **1,300 免费积分**"),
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


def freebeat_url(prompt_id=None):
    query = {"prompt_id": prompt_id} if prompt_id else {}
    query.update(utm_source="github", utm_medium="awesome_repo", utm_campaign="pixverse_v7")
    return f"{TOOL}?{urlencode(query)}"


def readme_path(language):
    return Path("README.md" if language == "en" else f"README.{language}.md")


def code_block(prompt):
    longest = max((len(run) for run in re.findall(r"`+", prompt)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{prompt}\n{fence}"


def image_link(entry, width, prefix=""):
    url = escape(freebeat_url(entry["id"]), quote=True)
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
    lines = [
        f'<a id="{entry_id}"></a>',
        f"### {escape(entry['title'])}",
        "",
        image_link(entry, 260, prefix),
        "",
        f"[@{entry['creator']}]({entry['post_url']}) · `{model}` · **[{labels.try_it} →]({freebeat_url(entry_id)})**",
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
        cells = " ".join(image_link(entry, 240) for entry in images[start:start + 3])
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
