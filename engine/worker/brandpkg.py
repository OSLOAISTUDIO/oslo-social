"""Monta a pasta de marca de uma empresa (brand.json, assets/, knowledge/, fontes de pesquisa) a partir do banco.
Tudo que vem do usuário é conferido aqui: cores e nomes de fonte entram em CSS, links entram na pesquisa."""
from __future__ import annotations

import json
import re
from pathlib import Path

HEX = re.compile(r"#[0-9a-fA-F]{6}")
INSTAGRAM = ("foto-cheia", "tipografico", "split")
LINKEDIN = ("infografico-doc", "infografico", "documento", "destaque", "texto")
FOLDERS = {"logo_light": "logo/logo-light", "logo_dark": "logo/logo-dark", "font_regular": "fonts/regular",
           "font_medium": "fonts/medium", "font_display": "fonts/display", "style": "style/illustration-reference"}
STYLE = """Premium editorial isometric illustration.
- Thin flat planes arranged in depth, each with a subtle side edge, and a very soft diffuse shadow.
- Precise 1.5-2px strokes in {accent} on off-white surfaces, with solid {accent} blocks as accent.
- Small charts and thin lines when they help the story. Short side labels in sentence case with thin leader lines, never uppercase, never numbered.
- Background: solid flat white edge to edge, generous empty margin (at least 7% on every side), nothing cropped.
Strictly NO: people, faces, robots, brains, circuit boards, glow, neon, background gradients, photo-realism,
cartoon style, emojis, logos, watermarks, titles or captions, and no text other than the exact labels listed."""


def text(v, limit: int = 4000) -> str:
    return str(v or "").strip()[:limit]


def lines(v, n: int = 20, limit: int = 300) -> list[str]:
    return [t for x in (v if isinstance(v, list) else [])[:n] if (t := text(x, limit))]


def color(v, default: str) -> str:
    return v if isinstance(v, str) and HEX.fullmatch(v) else default


def font(v) -> str:
    return re.sub(r"[^\w \-]", "", text(v, 60)) or "Inter"


def pick(v, allowed: tuple, default: list[str]) -> list[str]:
    return [x for x in (v if isinstance(v, list) else []) if x in allowed] or default


def models(v) -> list[dict]:
    """Até 5 modelos de post, cada um com nome próprio: é pelo nome que o rodízio e os pedidos acham o modelo."""
    out: dict[str, dict] = {}
    for m in (v if isinstance(v, list) else [])[:5]:
        if not isinstance(m, dict) or not (name := text(m.get("name"), 60)):
            continue
        colors = {k: c for k in ("paper", "ink", "accent", "surface") if (c := color((m.get("colors") or {}).get(k), ""))}
        out[name] = {"name": name, "instagram": pick([m.get("instagram")], INSTAGRAM, ["foto-cheia"])[0],
                     "linkedin": pick([m.get("linkedin")], LINKEDIN, ["infografico-doc"])[0], "colors": colors,
                     "notes": text(m.get("notes"), 1000)}
    return list(out.values())


def asset_path(a: dict) -> str:
    """Caminho dentro de assets/ (ou knowledge/ para documentos). O nome original nunca vira caminho."""
    ext = Path(a["name"]).suffix.lower()
    ext = ext if re.fullmatch(r"\.\w{2,5}", ext) else ""
    if a["kind"] == "photo":
        return f"photos/{a['id']}{ext}"
    if a["kind"] == "document":
        return f"{a['id']}{ext}"
    return FOLDERS[a["kind"]] + ext


def brand(company: dict, assets: list[dict]) -> dict:
    b = company["brand"] or {}
    i, v, r, c, vis = (b.get(k) or {} for k in ("identity", "voice", "research", "content", "visual"))
    name = text(company["name"], 120)
    subject = text(r.get("subject"), 300) or "tema da empresa"
    files = {a["kind"]: asset_path(a) for a in assets}
    logo = files.get("logo_dark") or files.get("logo_light") or ""
    ink, accent = color(vis.get("ink"), "#121212"), color(vis.get("accent"), "#1C1C1C")
    src = company["sources"] or {}
    pillars = [{"name": text(p.get("name"), 80), "desc": text(p.get("desc"), 300)}
               for p in (b.get("pillars") or [])[:6] if isinstance(p, dict) and text(p.get("name"))]
    ms = models(b.get("models"))
    ig, li = ([*dict.fromkeys(m[n] for m in ms)] for n in ("instagram", "linkedin"))
    return {
        "models": ms,
        "identity": {"name": name, "category": text(i.get("category"), 200) or "empresa", "city": text(i.get("city"), 120) or "Brasil",
                     "site": text(i.get("site"), 200), "instagram": text(i.get("instagram"), 80),
                     "cta_button": text(i.get("cta_button"), 80) or f"Fale com a {name} no link da bio →",
                     "editorial_standard": text(i.get("editorial_standard"), 300) or "dados verificáveis e linguagem simples"},
        "voice": {"language_label": f"tom de voz da {name}", "audience": text(v.get("audience")) or "o público da marca",
                  "tone": text(v.get("tone")) or "claro, direto e útil",
                  "cover_example": text(v.get("cover_example"), 200) or "O benefício principal em uma frase.",
                  "style_rules": text(v.get("style_rules"), 1000),
                  "rules": [f"Nome da marca sempre '{name}'.", "Nunca cite cliente, contrato, valor ou métrica interna que não seja pública.",
                            *lines(v.get("rules"))]},
        "pillars": pillars or [{"name": subject[:80], "desc": ""}],
        "research": {"subject": subject, "short": subject, "hn_queries": [],
                     "news_br": [subject, *lines(src.get("terms"), 6, 100)], "news_us": []},
        "content": {"copy": text(c.get("copy")), "captions": text(c.get("captions"))},
        "visual": {"paper": color(vis.get("paper"), "#F7F6F3"), "ink": ink, "accent": accent,
                   "surface": color(vis.get("surface"), "#ECEAE5"),
                   "overlay": ",".join(str(int(ink[k:k + 2], 16)) for k in (1, 3, 5)),
                   "font_family": font(vis.get("font_family")), "font_regular": files.get("font_regular", ""),
                   "font_medium": files.get("font_medium", ""),
                   **({"font_display": "Marca Display", "font_display_file": files["font_display"]} if "font_display" in files else {}),
                   "logo_light": files.get("logo_light") or logo, "logo_dark": logo,
                   "photo_mood": text(vis.get("photo_mood"), 400) or "fotografia editorial, luz natural"},
        "instagram": {"rotation": pick(ig or b.get("instagram_layouts"), INSTAGRAM, list(INSTAGRAM))},
        "linkedin": {"rotation": pick(li or b.get("linkedin_layouts"), LINKEDIN, ["infografico-doc", "infografico"])},
        "photos": {"source": "search_then_library", "avoid": lines(vis.get("photo_avoid"), 10, 100) or ["aperto de mão", "pessoas sorrindo para a câmera"]},
        "illustration": {"reference": files.get("style", "style/none.png"), "style": STYLE.format(accent=accent)},
        "language": {"checks": [], "banned": lines(b.get("banned"), 50, 60), "brand_regex": "", "brand_regex_msg": ""},
        "knowledge": {"root": "knowledge", "core": ["marca.md"], "skip_dirs": [], "files_description": "documentos enviados pela empresa"},
    }


def sources(company: dict) -> tuple[dict, dict]:
    """(apify_sources, reference_sources) no formato do motor."""
    s = company["sources"] or {}
    subject = text(((company["brand"] or {}).get("research") or {}).get("subject"), 300)
    terms = list(dict.fromkeys([*lines(s.get("terms"), 5, 80), subject[:80]]))
    terms = [t for t in terms if t]
    apify = [{"name": "Google Trends", "actor": "apify/google-trends-scraper", "format": "google_trends",
              "input": {"searchTerms": terms, "timeRange": "now 7-d", "geo": "BR", "skipDebugScreen": True}},
             {"name": "X (Twitter)", "actor": "apidojo/tweet-scraper", "format": "x",
              "input": {"searchTerms": [f'"{t}" min_faves:100 -filter:replies' for t in terms], "sort": "Top", "maxItems": 60}}]
    yt = [{"name": c, "channel_id": c} for c in lines(s.get("youtube"), 10, 40) if re.fullmatch(r"UC[\w-]{22}", c)]
    ig = [{"name": u, "username": u, "limit": 8} for x in lines(s.get("instagram"), 10, 60)
          if re.fullmatch(r"[\w.]{1,30}", u := x.lstrip("@"))]
    return {"sources": apify if terms else []}, {"days": 14, "youtube": yt, "instagram": ig}


def _pdf(path: Path) -> str:
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages[:100])[:400_000]


def write(company: dict, assets: list[dict], root: Path, fetch) -> None:
    """fetch(caminho no armazenamento, destino): baixa um arquivo da empresa."""
    for a in assets:
        dest = root / ("knowledge" if a["kind"] == "document" else "assets") / asset_path(a)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fetch(a["path"], dest)
        if dest.suffix == ".pdf":
            try:
                dest.with_suffix(".txt").write_text(f"{a['name']}\n\n{_pdf(dest)}", encoding="utf-8")
            except Exception as ex:  # PDF protegido ou quebrado não pode travar os posts
                print(f"PDF {a['id']} não lido: {type(ex).__name__}")
    (root / "knowledge").mkdir(parents=True, exist_ok=True)
    (root / "assets").mkdir(exist_ok=True)
    b = brand(company, assets)
    about = text((company["brand"] or {}).get("about"), 20000)
    sites = lines((company["sources"] or {}).get("sites"), 20, 300)
    (root / "knowledge" / "marca.md").write_text(
        f"# {b['identity']['name']}\n\n{about}\n" + ("\nSites de referência: " + ", ".join(sites) + "\n" if sites else ""), encoding="utf-8")
    (root / "brand.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    ap, ref = sources(company)
    (root / "apify_sources.json").write_text(json.dumps(ap, ensure_ascii=False))
    (root / "reference_sources.json").write_text(json.dumps(ref, ensure_ascii=False))
