#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera o site estático do Produteiros de Plantão.

Entradas:  config.json, data/vagas.json, content/guias/*.md, content/noticias.json
Saida:     public/ (HTML, sitemap.xml, robots.txt, assets/style.css)
"""
import html
import json
import re
import shutil
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "public"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
BASE_PATH = CFG.get("base_path", "").rstrip("/")
BASE_URL_RAW = CFG["base_url"].rstrip("/")
BASE_URL = BASE_URL_RAW[: -len(BASE_PATH)] if BASE_PATH and BASE_URL_RAW.endswith(BASE_PATH) else BASE_URL_RAW
SITE = CFG["site_name"]
TAGLINE = CFG["tagline"]
GROUP = CFG["telegram_group"]
JOBS_CH = CFG["telegram_jobs"]
NEWS_CH = CFG["telegram_news"]
INSTAGRAM = CFG.get("instagram", "")
TZ = timezone(timedelta(hours=-3))
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
NOW = datetime.now(TZ)
CARGO_BY_SLUG = {c["slug"]: c for c in CFG["cargos"]}


# ---------------------------------------------------------------- helpers
def esc(text):
    return html.escape(text or "", quote=False)


def page_link(path=""):
    p = (path or "").strip("/")
    return f"{BASE_PATH}/{p}/" if p else f"{BASE_PATH}/"


def asset_link(path):
    return f"{BASE_PATH}/{path.lstrip('/')}"


def canonical(path):
    return BASE_URL + page_link(path)


def data_br(iso):
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)
    except Exception:
        return ""
    return f"{dt.day:02d} {MESES[dt.month - 1]} {dt.year}"


SMALL_WORDS = {"de", "da", "do", "das", "dos", "e", "em", "no", "na", "nos", "nas", "para", "com", "a", "o", "por", "ao", "pessoa"}
ACRONYMS = {"sap", "ux", "ui", "ti", "po", "pm", "sr", "jr", "pl", "bi", "qa", "ia", "api", "aws", "otc", "ams", "n2"}


def fix_word(word):
    parts = re.split(r"([/|·-])", word)
    out = []
    for part in parts:
        if re.fullmatch(r"[A-ZÀ-Ü]+", part) and len(part) > 2:
            out.append(part[0] + part[1:].lower())
        else:
            out.append(part)
    return "".join(out)


def nice_title(text):
    """Titulos em CAIXA ALTA do anuncio viram Caixa Normal, mantendo siglas."""
    text = (text or "").strip()
    if any(c.islower() for c in text):
        return text
    out = []
    for i, word in enumerate(text.split()):
        low = word.lower()
        if low in ACRONYMS:
            out.append(word.upper())
        elif low in SMALL_WORDS and i > 0:
            out.append(low)
        else:
            out.append(fix_word(word))
    return " ".join(out)


def clip(text, limit=160):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:")
    return cut + "…"


def br_date(value):
    """ISO ou AAAA-MM-DD -> dd/mm/aaaa."""
    if not value:
        return ""
    v = value.strip()
    try:
        if "T" in v or v.endswith("Z") or "+" in v[10:]:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(TZ)
        else:
            dt = datetime.strptime(v[:10], "%Y-%m-%d")
    except Exception:
        return ""
    return f"{dt.day:02d}/{dt.month:02d}/{dt.year}"


def anchor(text):
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")
    return t or "secao"


def inline(text):
    t = esc(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\[([^\]]+)\]\((/[^)\s]*)\)", lambda m: f'<a href="{page_link(m.group(2))}">{m.group(1)}</a>', t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"(?<![\"'>])(https?://[^\s<]+)", r'<a href="\1">\1</a>', t)
    return t


def render_md(md):
    lines = md.split("\n")
    out, i = [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith("## "):
            title = s[3:].strip()
            out.append(f'<h2 id="{anchor(title)}">{inline(title)}</h2>')
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(cells)
                i += 1
            body = [r for r in rows[1:] if not re.fullmatch(r"[-: ]*", "".join(r))]
            thead = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
            tbody = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body
            )
            out.append(
                '<div class="tbl"><table><thead><tr>'
                + thead
                + "</tr></thead><tbody>"
                + tbody
                + "</tbody></table></div>"
            )
            continue
        if re.match(r"^\d+\.\s", s):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>")
            continue
        if s.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:])
                i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            continue
        buf = []
        while i < len(lines):
            cur = lines[i].strip()
            if not cur or cur.startswith(("#", "- ", "|")) or re.match(r"^\d+\.\s", cur):
                break
            buf.append(cur)
            i += 1
        out.append("<p>" + inline(" ".join(buf)) + "</p>")
    return "\n".join(out)


# ---------------------------------------------------------------- guias
def parse_guide(path):
    raw = path.read_text(encoding="utf-8")
    if "\n---\n" in raw:
        head, body = raw.split("\n---\n", 1)
    else:
        head, body = "", raw
    meta = {}
    for line in head.splitlines():
        line = line.strip()
        if line.startswith("#"):
            continue
        m = re.match(r"^(slug|title|meta description|H1)\b[^:]*:\s*(.+)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip()
    slug = meta.get("slug", "/" + path.stem).strip("/").split("/")[-1]
    title = meta.get("title") or meta.get("H1") or slug
    h1 = meta.get("H1") or title
    desc = meta.get("meta description", "")
    faq, body_wo_faq = [], body
    m = re.search(r"^##\s+Perguntas frequentes\s*$", body, re.M)
    if m:
        after = body[m.end():]
        nxt = re.search(r"^##\s+", after, re.M)
        faq_block = after[: nxt.start()] if nxt else after
        body_wo_faq = body[: m.start()] + (after[nxt.start():] if nxt else "")
        for para in [p.strip() for p in faq_block.split("\n\n") if p.strip()]:
            qm = re.match(r"^\*\*(.+?)\*\*\s*(.+)$", para, re.S)
            if qm:
                faq.append((qm.group(1).strip(), " ".join(qm.group(2).split())))
    invite, main_body = "", body_wo_faq
    m = re.search(r"^##\s+Para continuar\s*$", body_wo_faq, re.M)
    if m:
        invite = body_wo_faq[m.end():].strip()
        main_body = body_wo_faq[: m.start()]
    invite = re.sub(r"^👉.*$", "", invite, flags=re.M).strip()
    return {
        "slug": slug,
        "title": title,
        "h1": h1,
        "desc": desc,
        "body_html": render_md(main_body),
        "faq": faq,
        "invite_html": render_md(invite) if invite else "",
    }


def load_guias():
    folder = ROOT / "content" / "guias"
    meta_path = folder / "_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    guias = []
    for p in sorted(folder.glob("*.md")):
        if p.name.startswith("_"):
            continue
        g = parse_guide(p)
        m = meta.get(g["slug"], {})
        if isinstance(m, list):
            m = {"cargos": m}
        g["cargos"] = m.get("cargos", [])
        g["published"] = m.get("published", "")
        g["updated"] = m.get("updated", "") or g["published"]
        g["principal"] = bool(m.get("principal"))
        guias.append(g)
    return guias


# ---------------------------------------------------------------- layout
def layout(path, title, desc, body, jsonld=None, noindex=False, active="", og_type="website", published="", main_class=""):
    full_title = title if title.endswith(SITE) else f"{title} · {SITE}"
    robots = (
        '<meta name="robots" content="noindex,follow">'
        if noindex
        else '<meta name="robots" content="index,follow,max-image-preview:large">'
    )
    ld = ""
    if jsonld:
        payload = jsonld if isinstance(jsonld, list) else [jsonld]
        for item in payload:
            ld += (
                '<script type="application/ld+json">'
                + json.dumps(item, ensure_ascii=False)
                + "</script>\n"
            )
    nav_items = [
        ("Vagas", "vagas", "vagas"),
        ("Guias", "guias", "guias"),
        ("Começando", "comecando", "comecando"),
        ("Notícias", "noticias", "noticias"),
        ("Sobre", "sobre", "sobre"),
    ]
    nav_parts = []
    for label, p, key in nav_items:
        cur = ' aria-current="page"' if key == active else ""
        nav_parts.append(f'<a href="{page_link(p)}"{cur}>{esc(label)}</a>')
    nav = "".join(nav_parts)
    article_meta = (f'\n<meta property="article:published_time" content="{published}">' if published else "")
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="google-site-verification" content="-SpYlI8AQgYjTOFXcn_qZrx6L-jFMVd4Gln_F60W6sE">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canonical(path)}">
{robots}
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(SITE)}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical(path)}">
<meta property="og:locale" content="pt_BR">
<meta property="og:image" content="{BASE_URL}{asset_link('assets/brand/og.jpg')}">
<meta property="og:image:width" content="1120">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(SITE)}">
<meta name="twitter:card" content="summary_large_image">{article_meta}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;600;700;800&display=swap" rel="stylesheet">
<link rel="icon" href="{asset_link('assets/brand/favicon.png')}" type="image/png">
<link rel="apple-touch-icon" href="{asset_link('assets/brand/apple-touch-icon.png')}">
<link rel="stylesheet" href="{asset_link('assets/style.css')}">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE)}" href="{canonical('')}feed.xml">
<script data-goatcounter="https://produteiros.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
{ld}</head>
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="{page_link()}">
      <img src="{asset_link('assets/brand/logo-icone.webp')}" alt="" width="28" height="28">
      <span>Produteiros<small>de Plantão</small></span>
    </a>
    <a class="cta-top" href="{GROUP}" data-goatcounter-click="grupo-topo">
      <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M21.9 4.3 19 19.4c-.2 1-.8 1.2-1.6.8l-4.4-3.3-2.1 2c-.2.2-.4.4-.9.4l.3-4.5 8.2-7.4c.4-.3-.1-.5-.6-.2L7.7 12.4l-4.3-1.3c-.9-.3-.9-.9.2-1.3l16.7-6.4c.8-.3 1.5.2 1.6.9z"/></svg>
      Entrar no grupo
    </a>
    <nav class="nav" aria-label="Paginas">{nav}</nav>
  </div>
</header>
<main class="wrap{(" " + main_class) if main_class else ""}">
{body}
</main>
<footer class="foot">
  <div class="wrap">
    <p class="foot-links">
      <a href="{GROUP}" data-goatcounter-click="grupo-rodape">Grupo no Telegram</a>
      <a href="{JOBS_CH}" data-goatcounter-click="canal-vagas">Canal de vagas</a>
      <a href="{NEWS_CH}" data-goatcounter-click="canal-noticias">Canal de notícias</a>
      <a href="{INSTAGRAM}" target="_blank" rel="noopener" data-goatcounter-click="instagram">Instagram</a>
      <a href="{page_link('weszitu')}" data-goatcounter-click="quem-faz">Quem faz</a>
    </p>
    <p class="foot-note">{esc(SITE)} · vagas e guias de carreira em produto. Atualizado em {NOW.day:02d} {MESES[NOW.month - 1]} {NOW.year}.</p>
  </div>
</footer>
</body>
</html>
"""


def write(path, text):
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def job_rows(jobs, show_cargo=True):
    if not jobs:
        return '<p class="empty">Ainda não há vaga publicada neste cargo hoje.</p>'
    out = ['<ul class="jobs">']
    for j in jobs:
        cargo = CARGO_BY_SLUG.get(j.get("cargo", ""), {}).get("name", "")
        parts = [j.get("company", ""), j.get("place", ""), cargo if show_cargo else "", br_date(j.get("posted_at", ""))]
        meta = " · ".join(x for x in parts if x)
        out.append(
            f'<li><a class="job" href="{page_link("vaga/" + j["slug"])}">'
            f'<span class="job-title">{esc(nice_title(j["title"]))}</span>'
            f'<span class="job-meta">{esc(meta)}</span></a></li>'
        )
    out.append("</ul>")
    return "".join(out)


def invite_block():
    return f"""<section class="box invite">
  <img class="mascot" src="{asset_link('assets/brand/produtezinho.webp')}" alt="" width="68" height="68" decoding="async">
  <div class="invite-body">
    <h2>Para continuar</h2>
    <p>O Produteiros de Plantão é a comunidade de PM, PO, design e agile no Telegram. As vagas abertas saem no canal de vagas, e o dia a dia também aparece no <a href="{INSTAGRAM}" target="_blank" rel="noopener" data-goatcounter-click="instagram">Instagram</a>.</p>
    <p><a class="btn" href="{GROUP}" data-goatcounter-click="grupo-convite">Entrar no grupo</a></p>
  </div>
</section>"""


def fontes_block(items, extra=""):
    """items: lista de (rotulo, url). Renderiza bloco Fontes com links."""
    if not items:
        return ""
    lis = "".join(
        f'<li><a href="{u}" rel="nofollow noopener" target="_blank">{esc(l)}</a></li>'
        for l, u in items
    )
    nota = f'<p class="note">{extra}</p>' if extra else ""
    return f'<section class="box"><h2>Fontes</h2><ul class="plain">{lis}</ul>{nota}</section>'


def share_row(path, title):
    from urllib.parse import quote
    url = canonical(path)
    t = quote(title)
    u = quote(url, safe="")
    return (
        '<div class="share"><span class="share-label">Compartilhar</span>'
        f'<a class="btn-2" href="https://wa.me/?text={t}%20{u}" target="_blank" rel="noopener" data-goatcounter-click="share-whatsapp">WhatsApp</a>'
        f'<a class="btn-2" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" target="_blank" rel="noopener" data-goatcounter-click="share-linkedin">LinkedIn</a>'
        f'<a class="btn-2" href="https://t.me/share/url?url={u}&text={t}" target="_blank" rel="noopener" data-goatcounter-click="share-telegram">Telegram</a>'
        '</div>'
    )


def breadcrumb(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": canonical(p)}
            for i, (name, p) in enumerate(items)
        ],
    }


# ---------------------------------------------------------------- paginas
def build_home(jobs, guias, noticias):
    by_cargo = {}
    for j in jobs:
        by_cargo.setdefault(j.get("cargo", ""), []).append(j)
    chips = "".join(
        f'<a class="chip" href="{page_link("cargo/" + c["slug"])}">{esc(c["name"])} <span>{len(by_cargo.get(c["slug"], []))}</span></a>'
        for c in CFG["cargos"]
    )
    guia_cards = "".join(
        f'<li><a class="job" href="{page_link("guia/" + g["slug"])}">'
        f'<span class="job-title">{esc(g["h1"])}</span>'
        f'<span class="job-meta">{esc(clip(g["desc"]))}</span></a></li>'
        for g in guias
    )
    news = ""
    if noticias:
        items = "".join(
            f'<li><a class="job" href="{page_link("noticia/" + n["slug"])}">'
            f'<span class="job-title">{esc(n["title"])}</span>'
            f'<span class="job-meta">{esc(n.get("source", ""))} · {esc(n.get("date_br", ""))}</span></a></li>'
            for n in noticias[:3]
        )
        news = (f'<section class="box"><h2>Notícias</h2><ul class="jobs">{items}</ul>'
                f'<p class="more"><a href="{page_link("noticias")}">Todas as notícias</a></p></section>')
    body = f"""
<section class="hero">
  <h1>Vagas de produto, design e agile, todo dia</h1>
  <div class="bar"></div>
  <p class="lead">{esc(TAGLINE)} As vagas vêm do canal de vagas da comunidade, e cada uma tem uma página própria com o link direto para o anúncio na empresa.</p>
  <p class="hero-meta">{len(jobs)} vagas abertas hoje · atualizado em {NOW.day:02d} {MESES[NOW.month - 1]} {NOW.year} às {NOW.hour:02d}h{NOW.minute:02d}</p>
</section>
<section class="box">
  <h2>Vagas de hoje</h2>
  <div class="chips">{chips}</div>
  {job_rows(jobs[:12])}
  <p class="more"><a href="{page_link('vagas')}">Ver a lista completa ({len(jobs)} vagas)</a> · <a href="{page_link('semana')}">Vagas da semana</a></p>
</section>
<div class="cards2">
<section class="box">
  <h2>Salários em produto</h2>
  <p>Quanto ganha Product Manager, Product Owner e outros cargos, com a fonte e a data de cada número.</p>
  <p class="more"><a href="{page_link('salarios')}">Salários em produto</a></p>
</section>
<section class="box">
  <h2>Começando em produto</h2>
  <p>Quer entrar na área? Veja o que cada papel faz, os guias de entrada e as vagas júnior e de estágio.</p>
  <p class="more"><a href="{page_link('comecando')}">Começando em produto</a></p>
</section>
<section class="box">
  <h2>Guias de carreira</h2>
  <ul class="jobs">{guia_cards}</ul>
  <p class="more"><a href="{page_link('guias')}">Todos os guias</a></p>
</section>
{news}
</div>
{fontes_block([("Canal de vagas da comunidade (origem da lista de vagas)", JOBS_CH), ("Canal de notícias (origem das notícias)", NEWS_CH), ("Guias de carreira do site", canonical("guias"))])}
{invite_block()}
"""
    ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": SITE,
            "url": canonical(""),
            "inLanguage": "pt-BR",
            "description": TAGLINE,
        },
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": SITE,
            "url": canonical(""),
            "sameAs": [GROUP, JOBS_CH, NEWS_CH, INSTAGRAM],
        },
    ]
    write(
        "index.html",
        layout("", f"Vagas de produto hoje: Product Manager, PO, design e agile", "Vagas de Product Manager, Product Owner, Product Designer, Scrum Master e outras áreas de produto, atualizadas todo dia com link direto para o anúncio. Mais guias de carreira e notícias de produto.", body, ld, active="site", main_class="home"),
    )


def build_vagas(jobs):
    body = f"""
<section class="hero small">
  <h1>Todas as vagas de hoje</h1>
  <div class="bar"></div>
  <p class="lead">Lista completa do que foi publicado no canal de vagas. Atualizada {NOW.day:02d} {MESES[NOW.month - 1]} {NOW.year}.</p>
</section>
<section class="box">
{job_rows(jobs)}
<p class="more"><a href="{page_link('semana')}">Ver as vagas da semana</a></p>
</section>
{invite_block()}
"""
    write(
        "vagas/index.html",
        layout("vagas", f"Todas as vagas · {SITE}", "Lista completa das vagas publicadas hoje no canal de vagas da comunidade.", body, None, noindex=True, active="vagas", main_class="lista"),
    )


def build_cargo(cargo, jobs):
    listing = [j for j in jobs if j.get("cargo") == cargo["slug"]]
    intro = "".join(f"<p>{esc(p)}</p>" for p in cargo.get("intro", []))
    guias = [g for g in GUIAS if cargo["slug"] in (g.get("cargos") or [])]
    rel = "".join(
        f'<li><a href="{page_link("guia/" + g["slug"])}">{esc(g["h1"])}</a></li>' for g in guias
    )
    body = f"""
<section class="hero small">
  <h1>{esc(cargo["title"])}</h1>
  <div class="bar"></div>
  <p class="lead">{esc(cargo["desc"])}</p>
</section>
<section class="box">
{intro}
</section>
<section class="box">
  <h2>Vagas abertas em {esc(cargo["name"].lower())}</h2>
  {job_rows(listing, show_cargo=False)}
</section>
{"<section class='box'><h2>Guias que ajudam nesta área</h2><ul class='plain'>" + rel + "</ul></section>" if rel else ""}
{fontes_block([("Canal de vagas da comunidade (origem das vagas desta página)", JOBS_CH)] + [(g["h1"], canonical("guia/" + g["slug"])) for g in guias], "Cada vaga tem o link do anúncio original na página dela.")}
{invite_block()}
"""
    ld = [
        breadcrumb([("Início", ""), (cargo["name"], "cargo/" + cargo["slug"])]),
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": cargo["title"],
            "description": cargo["desc"],
            "url": canonical("cargo/" + cargo["slug"]),
            "inLanguage": "pt-BR",
        },
    ]
    write(
        f"cargo/{cargo['slug']}/index.html",
        layout("cargo/" + cargo["slug"], f'{cargo.get("seo_title", cargo["title"])} | {SITE}', cargo.get("seo_desc", cargo["desc"]), body, ld),
    )


def build_job(job, jobs):
    from datetime import timedelta
    cargo = CARGO_BY_SLUG.get(job.get("cargo", ""), {})
    try:
        _post = datetime.fromisoformat((job.get("posted_at") or "").replace("Z", "+00:00"))
    except Exception:
        _post = NOW
    expira = (_post + timedelta(days=45)).strftime("%Y-%m-%d")
    expirada = expira < NOW.strftime("%Y-%m-%d")
    # prazo real de candidatura, quando o anuncio informa (ficha.prazo em dd/mm/aaaa)
    _prazo = ((job.get("ficha") or {}).get("prazo") or "").strip()
    import re as _re
    _m = _re.match(r"^(\d{2})/(\d{2})/(\d{4})$", _prazo)
    valid_through = f"{_m.group(3)}-{_m.group(2)}-{_m.group(1)}" if _m else ""
    aviso_exp = ('<p class="note"><strong>Esta vaga pode ter encerrado.</strong> O anúncio foi publicado em '
                 + data_br(job.get("posted_at", "")) + ' e já passou do prazo usual de 45 dias. Confira no site da empresa antes de se candidatar; as vagas parecidas estão no fim da página.</p>') if expirada else ""
    _g = [g for g in GUIAS if job.get("cargo", "") in (g.get("cargos") or [])]
    guias_area = ""
    if _g:
        _lis = "".join(f'<li><a href="{page_link("guia/" + g["slug"])}">{esc(g["h1"])}</a></li>' for g in _g)
        guias_area = (f'<section class="box"><h2>Entenda a função antes de se candidatar</h2>'
                      f'<ul class="plain">{_lis}</ul>'
                      f'<p class="more"><a href="{page_link("cargo/" + job.get("cargo", ""))}">Mais vagas em {esc(cargo.get("name", "").lower())}</a></p></section>')
    blurb = (job.get("blurb") or "").strip()
    indexed = bool(blurb)
    ficha = job.get("ficha") or {}
    facts = [
        ("Empresa", job.get("company", "")),
        ("Local", job.get("place", "")),
        ("Modelo", {"remoto": "Remoto", "hibrido": "Híbrido", "presencial": "Presencial"}.get(job.get("mode", ""), job.get("mode", ""))),
        ("Área", cargo.get("name", "")),
        ("Nível", ficha.get("nivel", "")),
        ("Contrato", ficha.get("contrato", "")),
        ("Candidaturas até", ficha.get("prazo", "")),
        ("Afirmativa", ficha.get("afirmativa", "")),
        ("Publicada em", br_date(job.get("posted_at", ""))),
    ]
    facts_html = "".join(
        f'<div class="fact"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in facts if v
    )
    related = [j for j in jobs if j.get("cargo") == job.get("cargo") and j["slug"] != job["slug"]][:6]
    blurb_html = f'<section class="box"><h2>Sobre a vaga</h2><p>{esc(blurb)}</p></section>' if blurb else ""
    body = f"""
<div class="col-main">
<p class="crumb"><a href="{page_link()}">Início</a> / <a href="{page_link('cargo/' + job.get('cargo', ''))}">{esc(cargo.get("name", "Vagas"))}</a> / vaga</p>
<section class="hero small">
  <h1>{esc(nice_title(job["title"]))}</h1>
  <div class="bar"></div>
  <p class="lead">{esc(job.get("company", ""))}{" · " + esc(job.get("place", "")) if job.get("place") else ""}</p>
</section>
<section class="box">
  {aviso_exp}
  <dl class="facts">{facts_html}</dl>
  <p><a class="btn" href="{job["url"]}" rel="nofollow noopener" target="_blank">Ver a vaga na empresa</a></p>
  <p class="note">Fonte: <a href="{job.get("url", "")}" rel="nofollow noopener" target="_blank">anúncio original em {esc(job.get("company", ""))}</a>. A candidatura acontece no site da empresa, e a vaga fica no ar enquanto o anúncio estiver publicado.</p>
</section>
{blurb_html}
</div>
<div class="col-side">
<section class="box">
  <h2>Outras vagas de {esc(cargo.get("name", "produto").lower())}</h2>
  {job_rows(related, show_cargo=False)}
</section>
{guias_area}
{share_row("vaga/" + job["slug"], nice_title(job["title"]))}
{invite_block()}
</div>
"""
    ld = [breadcrumb([("Início", ""), (cargo.get("name", "Vagas"), "cargo/" + job.get("cargo", "")), (nice_title(job["title"]), "vaga/" + job["slug"])])]
    if indexed and not expirada:
        ld.append(
            {
                "@context": "https://schema.org",
                "@type": "JobPosting",
                "title": nice_title(job["title"]),
                "description": f"{blurb} Vaga em {job.get('company', '')}, {job.get('place', '')}. A candidatura acontece no site da empresa.",
                "datePosted": job.get("posted_at", "")[:10],
                "employmentType": "FULL_TIME",
                "hiringOrganization": {"@type": "Organization", "name": job.get("company", "")},
                "jobLocation": {
                    "@type": "Place",
                    "address": {"@type": "PostalAddress", "addressCountry": "BR", "addressLocality": job.get("place", "").split("·")[-1].strip()},
                },
                "url": canonical("vaga/" + job["slug"]),
                "directApply": False,
            }
        )
        if valid_through:
            ld[-1]["validThrough"] = valid_through
        if job.get("mode") == "remoto":
            ld[-1]["jobLocationType"] = "TELECOMMUTE"
    write(
        f"vaga/{job['slug']}/index.html",
        layout("vaga/" + job["slug"], f'Vaga: {nice_title(job["title"])} na {job.get("company", "")}', (blurb or f'Vaga de {nice_title(job["title"])} em {job.get("company", "")}. {job.get("place", "")}. Link direto para o anúncio original.')[:155], body, ld, noindex=not indexed, main_class="split"),
    )


def build_guia(g, guias):
    others = [x for x in guias if x["slug"] != g["slug"]]
    faq_html = ""
    if g["faq"]:
        faq_html = (
            '<section class="box"><h2 id="faq">Perguntas frequentes</h2><dl class="faq">'
            + "".join(f"<dt>{inline(q)}</dt><dd>{inline(a)}</dd>" for q, a in g["faq"])
            + "</dl></section>"
        )
    invite = g["invite_html"] or ""
    principal = next((x for x in guias if x.get("principal")), None)
    comeco = ""
    if principal and principal["slug"] != g["slug"]:
        comeco = (f'<section class="box"><h2>Comece por aqui</h2>'
                  f'<p>Se você está chegando agora em produto, leia primeiro o guia do papel:</p>'
                  f'<p class="more"><a href="{page_link("guia/" + principal["slug"])}">{esc(principal["h1"])}</a></p></section>')
    _cargos = [c for c in CFG["cargos"] if c["slug"] in (g.get("cargos") or [])]
    cargos_block = ""
    if _cargos:
        _lis = "".join(
            f'<li><a href="{page_link("cargo/" + c["slug"])}">{esc(c["title"])}</a> — {esc(c["name"])} hoje</li>'
            for c in _cargos
        )
        cargos_block = (f'<section class="box"><h2>Vagas abertas nessa área</h2><ul class="plain">{_lis}</ul>'
                        f'<p class="more"><a href="{page_link("vagas")}">Todas as vagas de hoje</a></p></section>')
    body = f"""
<div class="col-main">
<p class="crumb"><a href="{page_link()}">Início</a> / <a href="{page_link('guias')}">Guias</a></p>
<section class="hero small">
  <h1>{esc(g["h1"])}</h1>
  <div class="bar"></div>
  <p class="lead">{esc(g["desc"])}</p>
  <p class="hero-meta">Publicado em {br_date(g["published"]) or br_date(NOW.strftime("%Y-%m-%d"))}{" · atualizado em " + br_date(g["updated"]) if g["updated"] and g["updated"] != g["published"] else ""}</p>
</section>
<section class="box article">
{g["body_html"]}
</section>
{faq_html}
</div>
<div class="col-side">
{comeco}
{share_row("guia/" + g["slug"], g["h1"])}
<section class="box invite">
  <h2>Para continuar</h2>
  {invite}
  <p><a class="btn" href="{GROUP}" data-goatcounter-click="grupo">Entrar no grupo</a></p>
</section>
{cargos_block}
<section class="box">
  <h2>Outros guias</h2>
  <ul class="plain">{"".join(f'<li><a href="{page_link("guia/" + o["slug"])}">{esc(o["h1"])}</a></li>' for o in others)}</ul>
</section>
</div>
"""
    ld = [
        breadcrumb([("Início", ""), ("Guias", "guias"), (g["h1"], "guia/" + g["slug"])]),
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": g["title"],
            "description": g["desc"],
            "inLanguage": "pt-BR",
            "mainEntityOfPage": canonical("guia/" + g["slug"]),
            "author": {"@type": "Organization", "name": SITE},
            "publisher": {"@type": "Organization", "name": SITE},
            "datePublished": g["published"] or NOW.strftime("%Y-%m-%d"),
            "dateModified": g["updated"] or g["published"] or NOW.strftime("%Y-%m-%d"),
        },
    ]
    if g["faq"]:
        ld.append(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in g["faq"]
                ],
            }
        )
    write(
        f"guia/{g['slug']}/index.html",
        layout("guia/" + g["slug"], g["title"], g["desc"], body, ld, main_class="split"),
    )


def build_guias_index(guias):
    items = "".join(
        f'<li><a class="job" href="{page_link("guia/" + g["slug"])}"><span class="job-title">{esc(g["h1"])}</span>'
        f'<span class="job-meta">{esc(clip(g["desc"]))}</span></a></li>'
        for g in guias
    )
    body = f"""
<section class="hero small">
  <h1>Guias de carreira em produto</h1>
  <div class="bar"></div>
  <p class="lead">O que cada papel faz na prática, quanto paga e como entrar na área. Um guia novo por semana.</p>
  <p class="more"><a href="{page_link('salarios')}">Ver todos os salários com fonte</a></p>
</section>
<section class="box"><ul class="jobs">{items}</ul></section>
{invite_block()}
"""
    write(
        "guias/index.html",
        layout("guias", f"Guias de carreira em produto | {SITE}", "Guias sobre o que faz cada papel de produto, salários e como entrar na área.", body, breadcrumb([("Início", ""), ("Guias", "guias")]), active="guias"),
    )


def build_noticias_index(noticias):
    items = "".join(
        f'<li><a class="job" href="{page_link("noticia/" + n["slug"])}"><span class="job-title">{esc(n["title"])}</span>'
        f'<span class="job-meta">{esc(n.get("source", ""))} · {esc(n.get("date_br", ""))}</span></a></li>'
        for n in noticias
    )
    body = f"""
<section class="hero small">
  <h1>Notícias de produto</h1>
  <div class="bar"></div>
  <p class="lead">O que sai na imprensa e muda o dia a dia de quem trabalha com produto, com um resumo próprio e o link da fonte.</p>
</section>
<section class="box"><ul class="jobs">{items}</ul></section>
{invite_block()}
"""
    write(
        "noticias/index.html",
        layout("noticias", f"Notícias de produto | {SITE}", "Notícias de produto e tecnologia com resumo próprio, data e link da fonte, atualizadas todo dia.", body, breadcrumb([("Início", ""), ("Notícias", "noticias")]), active="noticias"),
    )


def build_noticia(n, todas=None):
    outras = [x for x in (todas or []) if x["slug"] != n["slug"]][:3]
    leia_mais = ""
    if outras:
        itens = "".join(
            f'<li><a class="job" href="{page_link("noticia/" + o["slug"])}">'
            f'<span class="job-title">{esc(o["title"])}</span>'
            f'<span class="job-meta">{esc(o.get("source", ""))} · {esc(o.get("date_br", ""))}</span></a></li>'
            for o in outras
        )
        leia_mais = (f'<section class="box"><h2>Leia também</h2><ul class="jobs">{itens}</ul>'
                     f'<p class="more"><a href="{page_link("noticias")}">Todas as notícias</a></p></section>')
    post_btn = (f'<a class="btn-2" href="{n["channel_url"]}" target="_blank" rel="noopener" data-goatcounter-click="post-canal">Ver o post no canal</a>'
                if n.get("channel_url") else "")
    body = f"""
<div class="col-main">
<p class="crumb"><a href="{page_link()}">Início</a> / <a href="{page_link("noticias")}">Notícias</a></p>
<section class="hero small">
  <h1>{esc(n["title"])}</h1>
  <p class="lead">{esc(n.get("source", ""))} · {esc(n.get("date_br", ""))}</p>
</section>
<section class="box article">
{render_md(n.get("body_md", "")) if n.get("body_md") else n.get("body_html", "")}
<p class="note">Fonte: <a href="{n["url"]}" rel="nofollow noopener" target="_blank">{esc(n.get("source", ""))}</a>{(" · publicada em " + esc(n.get("date_br", ""))) if n.get("date_br") else ""}</p>
<div class="noticia-acoes">{post_btn}<a class="btn-2" href="{NEWS_CH}" target="_blank" rel="noopener" data-goatcounter-click="canal-noticias">Seguir o canal de notícias</a></div>
</section>
</div>
</div>
<div class="col-side">
{share_row("noticia/" + n["slug"], n["title"])}
{leia_mais}
{invite_block()}
</div>
"""
    write(
        f"noticia/{n['slug']}/index.html",
        layout("noticia/" + n["slug"], n["title"], n.get("summary", "")[:155], body, None,
               og_type="article", published=(n.get("date", "") + "T09:00:00-03:00") if n.get("date") else "", main_class="split"),
    )


def build_sobre():
    body = f"""
<section class="hero small">
  <h1>Sobre o site</h1>
  <div class="bar"></div>
  <p class="lead">O {esc(SITE)} reúne as vagas publicadas no canal de vagas e os guias de carreira em produto.</p>
</section>
<section class="box article">
<h2>De onde vem o conteúdo</h2>
<p>As vagas são as mesmas publicadas no canal de vagas da comunidade. O site não reescreve o anúncio: mostra título, empresa, cidade e modelo de trabalho como estão no original, e leva para a candidatura no site da empresa. Vaga que sai do ar sai do site na rodada seguinte.</p>
<p>Os guias são escritos para o site, com fonte e data em cada número.</p>
<h2>Como o site se atualiza</h2>
<p>A lista de vagas é gerada automaticamente a partir do canal, várias vezes por dia. Guias entram quando ficam prontos. Não existe cobrança, assinatura ou anúncio: o site roda em hospedagem gratuita e o código é público.</p>
<h2>Onde fica a comunidade</h2>
<p>O grupo no Telegram é a comunidade. O site é a porta de entrada de quem ainda não está lá.</p>
<p>O dia a dia também sai no Instagram: <a href="{INSTAGRAM}" target="_blank" rel="noopener" data-goatcounter-click="instagram">@produteirosdeplantao</a>.</p>
<p><a class="btn" href="{GROUP}" data-goatcounter-click="grupo">Entrar no grupo</a></p>
</section>
{fontes_block([("Canal de vagas da comunidade", JOBS_CH), ("Canal de notícias", NEWS_CH), ("Guias de carreira do site", canonical("guias"))])}
"""
    write("sobre/index.html", layout("sobre", f"Sobre o site | {SITE}", "Como o site do Produteiros de Plantão funciona, de onde vêm as vagas e como ele se atualiza.", body, None, active="sobre"))


def build_404():
    body = f"""
<section class="hero small"><h1>Página não encontrada</h1>
<p class="lead">O endereço pode ter mudado. As vagas ficam no ar enquanto o anúncio original existir.</p>
<p><a class="btn" href="{page_link()}">Ir para a home</a></p></section>
"""
    write("404.html", layout("404", f"Página não encontrada | {SITE}", "Página não encontrada.", body, None, noindex=True))


def rfc822(d):
    try:
        y, m, dd = d[:10].split("-")
        meses = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
        return f"{int(dd):02d} {meses[int(m)-1]} {y} 09:00:00 -0300"
    except Exception:
        return ""


def build_feed(noticias, guias):
    itens = []
    for n in noticias:
        itens.append((n.get("date", ""), n["title"], canonical("noticia/" + n["slug"]), n.get("summary", ""), n.get("source", "")))
    for g in guias:
        itens.append(((g.get("updated") or g.get("published") or ""), g["h1"], canonical("guia/" + g["slug"]), g.get("desc", ""), "Guia"))
    itens.sort(key=lambda x: x[0], reverse=True)
    parts = []
    for d, title, link, desc, src in itens[:40]:
        parts.append(
            "<item>"
            f"<title>{html.escape(title)}</title>"
            f"<link>{link}</link>"
            f"<guid isPermaLink=\"true\">{link}</guid>"
            f"<pubDate>{rfc822(d)}</pubDate>"
            f"<description>{html.escape(desc)}</description>"
            f"<category>{html.escape(src)}</category>"
            "</item>"
        )
    feed = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>{html.escape(SITE)}</title>"
        f"<link>{canonical('')}</link>"
        f"<description>{html.escape(TAGLINE)}</description>"
        "<language>pt-BR</language>"
        f"<atom:link href=\"{canonical('')}feed.xml\" rel=\"self\" type=\"application/rss+xml\"/>"
        f"<lastBuildDate>{rfc822(NOW.strftime('%Y-%m-%d'))}</lastBuildDate>"
        + "".join(parts)
        + "</channel></rss>\n"
    )
    write("feed.xml", feed)


JR_TERMOS = ("júnior", "junior", "estágio", "estagio", "estagiár", "estagiari", "trainee", "aprendiz", "entry level")


def is_junior(job):
    t = (job.get("title", "") + " " + job.get("place", "")).lower()
    return any(k in t for k in JR_TERMOS)


def build_comecando(jobs, guias):
    jr = [j for j in jobs if is_junior(j)]
    jr.sort(key=lambda j: j.get("posted_at", ""), reverse=True)
    linhas = "".join(
        f'<li><a class="job" href="{page_link("vaga/" + j["slug"])}">'
        f'<span class="job-title">{esc(nice_title(j["title"]))}</span>'
        f'<span class="job-meta">{esc(j.get("company", ""))} · {esc(j.get("place", ""))} · {esc(data_br(j.get("posted_at", "")))}</span></a></li>'
        for j in jr[:20]
    )
    guias_li = "".join(
        f'<li><a class="job" href="{page_link("guia/" + g["slug"])}"><span class="job-title">{esc(g["h1"])}</span>'
        f'<span class="job-meta">{esc(clip(g["desc"]))}</span></a></li>'
        for g in guias
    )
    corpo_jr = (f'<ul class="jobs">{linhas}</ul>' if jr else
                '<p>Ainda não há vaga júnior ou de estágio aberta no canal. Assim que aparecer, ela entra aqui automaticamente.</p>')
    body = f"""
<p class="crumb"><a href="{page_link()}">Início</a> / Começando em produto</p>
<section class="hero small">
  <h1>Começando em produto</h1>
  <div class="bar"></div>
  <p class="lead">Para quem quer entrar em produto, design ou agile: o que cada papel faz, por onde estudar e as vagas júnior e de estágio que aparecem no canal de vagas da comunidade.</p>
</section>
<section class="box">
  <h2>O que fazer primeiro</h2>
  <p>Antes de se candidatar, vale entender o que a vaga pede de verdade. Product Manager decide o quê e por quê; Product Owner cuida do backlog e do time; Product Designer desenha o fluxo e a interface. Ler as três descrições evita mandar currículo para a vaga errada.</p>
  <p>Depois disso, o caminho mais curto costuma ser: um projeto próprio pequeno, publicado e explicado em duas páginas, mais a leitura dos guias abaixo. É o que a maioria dos recrutadores de produto pede na primeira conversa.</p>
</section>
<section class="box">
  <h2>Guias para entrar na área</h2>
  <ul class="jobs">{guias_li}</ul>
  <p class="more"><a href="{page_link('guias')}">Todos os guias</a></p>
</section>
<section class="box">
  <h2>Vagas júnior e estágio</h2>
  {corpo_jr}
  <p class="more"><a href="{page_link('vagas')}">Ver todas as vagas de hoje</a></p>
</section>
{fontes_block([(g["h1"], canonical("guia/" + g["slug"])) for g in guias] + [("Canal de vagas da comunidade (origem das vagas júnior e de estágio)", JOBS_CH)], "Cada vaga tem o link do anúncio original na página dela.")}
{share_row("comecando", "Começando em produto: vagas júnior e guias")}
{invite_block()}
"""
    write(
        "comecando/index.html",
        layout("comecando", f"Começando em produto: vagas júnior, estágio e guias | {SITE}",
               "Como entrar em produto, design ou agile: guias de carreira e vagas júnior e de estágio do canal de vagas da comunidade.",
               body, breadcrumb([("Início", ""), ("Começando em produto", "comecando")]), active="comecando"),
    )
    return len(jr)


PUBLICAR_CREATOR = True


def build_creator():
    if not PUBLICAR_CREATOR:
        return
    body = f"""
<p class="crumb"><a href="{page_link()}">Início</a> / Wesley Santos</p>
<section class="hero small">
  <h1>Wesley Santos</h1>
  <div class="bar"></div>
  <p class="lead">Lead PM no Nubank de dia, produteiro de plantão sempre.</p>
</section>
<section class="box article">
<p>E aí! Sou engenheiro de computação de formação e PM por escolha (e teimosia). Comecei a trabalhar em 2012, em suporte comercial, e desde então são mais de 14 anos entre consultoria, startup e produto digital.</p>

<p>Tô no Nubank desde julho de 2022, hoje como Lead Product Manager da plataforma de AI Services, mexendo com IA, plataforma e dados. Antes disso passei por iFood, Sorte Online, Escale, Atos e por duas startups que ajudei a fundar.</p>

<p>Meu rolê favorito é a descoberta: entender o problema antes de sair discutindo solução. E como venho de CX e dados, prefiro número na mesa a opinião gritada na sala.</p>

<p>O Produteiros nasceu em 2021 porque comunidade me ajudou muito no começo, e eu quis devolver. Hoje é grupo, canal de vagas, canal de notícias e este site. Chega mais, pergunta, compartilha, acha sua vaga.</p>

<p><strong>Da comunidade, pra comunidade.</strong></p>

<h2>Trajetória</h2>

<h3>Nubank <span>jul/2022 até hoje · produto de plataforma e IA</span></h3>
<p>Entrei em julho de 2022 como o primeiro PM da área de engenharia de TI, para montar a estratégia de produto de uma estrutura com mais de 200 pessoas e 8 mil usuários internos.</p>
<p>Hoje lidero duas squads na plataforma de AI Services. Levei o AskNu, assistente interno de IA, do conceito a 5 mil pessoas e 280 mil mensagens em seis meses, com 96% de deflexão de chamado e resposta em 9 segundos onde antes era meia hora de busca ou 8 horas de ticket. O que me interessa ali é a governança de precisão e recall junto com a entrega: IA que ninguém consegue auditar não serve.</p>

<h3>iFood <span>out/2020 a jun/2022 · produto digital de experiência do cliente</span></h3>
<p>Cuidei da plataforma de métricas de experiência (NPS, CES, CR, CSAT) e da evolução de Zendesk e Salesforce. Foi onde aprendi a tratar atendimento como produto, com dono e roadmap, e não como centro de custo.</p>

<h3>Produteiros de Plantão <span>abr/2021 até hoje · comunidade</span></h3>
<p>Comecei em 2021 para devolver o que a comunidade me deu no início da carreira. Hoje é grupo, canal de vagas, canal de notícias e este site, com um critério fixo: vaga fantasma não passa, notícia sem fonte não passa, número sem data não passa.</p>

<h3>Sorte Online (LottoCap) <span>ago/2019 a out/2020 · PM do LottoCap</span></h3>
<p>Fui o PM do LottoCap, o título de capitalização digital do grupo, no começo do produto: e-commerce com regra legal em cima, equilibrando ativação e retenção. Aprendi que produto regulado não é produto pior, é produto com menos espaço para improviso.</p>

<h3>Escale <span>abr/2018 a ago/2019 · de implementação a produto de dados</span></h3>
<p>Comecei implementando sistemas e terminei como analista de produto de dados. Foi onde entendi que painel não é relatório, é produto: fiz o painel de comissão usado por cerca de 250 pessoas por dia e o que sustentava decisão de headcount da operação.</p>

<h3>Atos <span>jul/2015 a abr/2018 · de trainee a Bid Manager &amp; PMO</span></h3>
<p>Entrei como trainee e saí como Bid Manager &amp; PMO, estruturando o PMO de uma linha de serviço e controlando mais de 120 profissionais. Foi a escola de transformar processo bagunçado em rotina que outra pessoa consegue seguir.</p>

<h3>BeAR Tech e plim <span>2017 a 2018 · co-fundador das duas</span></h3>
<p>Fui co-fundador das duas em 2017 e 2018, ao mesmo tempo em que trabalhava. A escola mais rápida e a mais desconfortável que tive.</p>

<h3>Assist Card <span>jun/2012 a jul/2015 · onde comecei</span></h3>
<p>Comecei em 2012 em suporte comercial e depois vendas diretas, entre planilha de venda, relatório e chargeback. Foi onde aprendi a olhar o número antes de opinar.</p>

<p class="note">A versão com cargo e data em cada linha está no <a href="https://www.linkedin.com/in/weszitu" rel="nofollow noopener" target="_blank">LinkedIn</a>. Aqui é como cada frente me formou.</p>

<h2>Formação</h2>
<ul class="plain">
  <li><strong>FIAP</strong> — Engenharia de Computação, 2015 a 2019.</li>
  <li><strong>Reforge</strong> — Product Strategy Program, janeiro a junho de 2022.</li>
  <li><strong>Tera</strong> — Digital Product Leadership, 2021.</li>
  <li><strong>Product School</strong> — Product Masterclass: Managing Culture in Product Teams (2021) e How to Build Digital Products (2020).</li>
  <li><strong>One Way Línguas</strong> — inglês, 2008 a 2013.</li>
</ul>

<h2>Certificações</h2>
<ul class="plain">
  <li><strong>Product Manifesto</strong> — Product School, outubro de 2021.</li>
  <li><strong>Scrum Foundation Professional Certificate (SFPC)</strong> — Certiprof, junho de 2020.</li>
  <li><strong>How to Build Digital Products</strong> — Product School, maio de 2020.</li>
</ul>

<h2>O que eu faço hoje</h2>
<p>Produto técnico com IA e plataforma: times que constroem soluções em cima de modelos de linguagem, infraestrutura e dados. O trabalho é decidir o que vale a pena construir, traduzir isso para a engenharia e garantir que a entrega resolva o problema de quem usa — sem prometer o que a tecnologia não entrega.</p>

<h2>Temas que eu persigo</h2>
<ul class="plain">
  <li><strong>IA e LLM em produto</strong> — do caso de uso ao custo por resposta.</li>
  <li><strong>Plataforma</strong> — produto que outros times usam para construir.</li>
  <li><strong>Dados</strong> — decisão com número, não com opinião.</li>
  <li><strong>CX</strong> — experiência do cliente como ponto de partida, não como acabamento.</li>
  <li><strong>Descoberta</strong> — entender o problema antes da solução.</li>
</ul>

<h2>Com o que eu trabalho</h2>
<p>SQL, BigQuery, Looker, Tableau, Amplitude, Google Analytics e Google Tag Manager. Ferramenta é meio; o que importa é a pergunta que você faz para o dado.</p>

<h2>Números</h2>
<ul class="plain">
  <li><strong>Mais de 14 anos</strong> de carreira desde 2012, somando consultoria, startups e produto.</li>
  <li><strong>Desde abril de 2021</strong> à frente do Produteiros de Plantão.</li>
  <li><strong>4 mil seguidores</strong> no LinkedIn.</li>
</ul>

<h2>O que tem aqui no site</h2>
<ul class="plain">
  <li><strong>Vagas</strong> — conferidas no anúncio original, com link direto para a empresa. Sem vaga fantasma.</li>
  <li><strong>Guias de carreira</strong> — o que cada papel faz, quanto paga e como entrar na área, com fonte em cada número.</li>
  <li><strong>Notícias de produto</strong> — resumo próprio, com data e link para a matéria.</li>
  <li><strong>Salários</strong> — quanto ganha cada cargo, com a fonte e a data de cada número.</li>
</ul>

<h2>Onde me achar</h2>
<ul class="plain">
  <li><a href="https://www.linkedin.com/in/weszitu" rel="nofollow noopener" target="_blank">LinkedIn — /in/weszitu</a></li>
  <li><a href="https://www.instagram.com/weszitu" rel="nofollow noopener" target="_blank">Instagram — @weszitu</a></li>
  <li><a href="https://t.me/weszitu" rel="nofollow noopener" target="_blank">Telegram — @weszitu</a></li>
  <li><a href="{GROUP}" target="_blank" rel="noopener" data-goatcounter-click="grupo">Grupo Produteiros de Plantão</a></li>
  <li><a href="{JOBS_CH}" target="_blank" rel="noopener" data-goatcounter-click="canal-vagas">Canal de vagas</a></li>
  <li><a href="{NEWS_CH}" target="_blank" rel="noopener" data-goatcounter-click="canal-noticias">Canal de notícias</a></li>
</ul>
</section>
{fontes_block([("Perfil no LinkedIn (consultado em 28/12/2026)", "https://www.linkedin.com/in/weszitu")], "Trajetória, formação, certificações, ferramentas e números vêm do perfil no LinkedIn, consultado em 28/12/2026. Números de salário e de mercado ficam nos guias e na página de salários, cada um com a fonte.")}
{share_row("weszitu", "Wesley Santos, criador do Produteiros de Plantão")}
{invite_block()}
"""
    ld = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": "Wesley Santos",
        "jobTitle": "Lead Product Manager, AI Services Platform",
        "worksFor": {"@type": "Organization", "name": "Nubank"},
        "alumniOf": {"@type": "CollegeOrUniversity", "name": "FIAP"},
        "url": canonical("weszitu"),
        "sameAs": ["https://www.linkedin.com/in/weszitu", "https://www.instagram.com/weszitu", "https://t.me/weszitu", GROUP],
    }
    write(
        "weszitu/index.html",
        layout("weszitu", "Wesley Santos: quem faz o Produteiros de Plantão", "Wesley Santos, Lead Product Manager no Nubank e criador do Produteiros de Plantão: trajetória, formação, certificações, temas, ferramentas e contato.", body, ld),
    )


    # redirect da URL antiga /wesley/ para a nova /weszitu/
    _dest = canonical("weszitu")
    write(
        "wesley/index.html",
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<title>Wesley Santos</title>'
        f'<link rel="canonical" href="{_dest}">'
        '<meta name="robots" content="noindex,follow">'
        f'<meta http-equiv="refresh" content="0; url={_dest}">'
        f'<script>location.replace("{_dest}")</script>'
        '</head><body>'
        f'<p>Esta pagina mudou de endereco. <a href="{_dest}">Ir para a pagina do Wesley Santos</a>.</p>'
        '</body></html>',
    )

MODOS = {
    "remoto": ("Vagas remotas de produto e tecnologia hoje", "Vagas de produto, design, agile e dados para trabalho remoto, com link direto para o anúncio na empresa."),
    "presencial": ("Vagas presenciais de produto e tecnologia hoje", "Vagas de produto, design, agile e dados presenciais, por cidade, com link direto para o anúncio."),
    "hibrido": ("Vagas híbridas de produto e tecnologia hoje", "Vagas de produto, design, agile e dados em modelo híbrido, com link direto para o anúncio."),
}


def build_modo_pages(jobs):
    feitas = 0
    for modo, (titulo, desc) in MODOS.items():
        lista = [j for j in jobs if (j.get("mode") or "").lower() == modo]
        if len(lista) < 5:
            continue
        linhas = "".join(
            f'<li><a class="job" href="{page_link("vaga/" + j["slug"])}">'
            f'<span class="job-title">{esc(nice_title(j["title"]))}</span>'
            f'<span class="job-meta">{esc(" · ".join(x for x in [j.get("company",""), j.get("place",""), data_br(j.get("posted_at",""))] if x))}</span></a></li>'
            for j in lista
        )
        body = f"""
<p class="crumb"><a href="{page_link()}">Início</a> / <a href="{page_link('vagas')}">Vagas</a> / {esc(modo)}</p>
<section class="hero small">
  <h1>{esc(titulo)}</h1>
  <div class="bar"></div>
  <p class="lead">{esc(desc)} São {len(lista)} vagas hoje.</p>
</section>
<section class="box"><ul class="jobs">{linhas}</ul>
<p class="more"><a href="{page_link('vagas')}">Todas as vagas de hoje</a> · <a href="{page_link('semana')}">Vagas da semana</a></p></section>
{fontes_block([("Canal de vagas da comunidade (origem das vagas)", JOBS_CH)], "Cada vaga tem o link do anúncio original na página dela.")}
{share_row("vagas/" + modo, titulo)}
{invite_block()}
"""
        write(
            f"vagas/{modo}/index.html",
            layout("vagas/" + modo, f"{titulo} ({len(lista)})", desc, body,
                   breadcrumb([("Início", ""), ("Vagas", "vagas"), (modo, "vagas/" + modo)]), active="vagas", noindex=True),
        )
        feitas += 1
    return feitas


SALARIOS = [
    ("Product Manager (geral)", "R$ 17.885", "mediana, 371 salários informados", "https://salariotransparente.com.br/salarios/product-manager"),
    ("Product Manager sênior (CLT)", "R$ 18.885", "mediana", "https://salariotransparente.com.br/salarios/product-manager"),
    ("Product Manager sênior (PJ)", "R$ 13.000", "mediana, 31% abaixo do CLT", "https://salariotransparente.com.br/salarios/product-manager"),
    ("Product Manager júnior", "R$ 6.422 a R$ 8.901", "25 registros, 2 a 3 anos de experiência", "https://salariotransparente.com.br/salarios/product-manager"),
    ("Product Owner", "R$ 10.553", "mediana, 130 salários", "https://salariotransparente.com.br/salarios/product-owner"),
    ("Product Owner sênior (CLT)", "R$ 13.995", "mediana", "https://salariotransparente.com.br/salarios/product-owner"),
    ("Média oficial de PM (CAGED)", "R$ 11.207", "21.026 vínculos CLT, mediana R$ 7.430", "https://www.salario.com.br/profissao/product-manager-cbo-142315/"),
    ("Média do Panorama PM3", "R$ 13.011", "pesquisa com mais de 2 mil respostas", "https://panoramas.pm3.com.br/"),
]


def build_salarios(guias):
    linhas = "".join(
        f'<tr><td>{esc(c)}</td><td><strong>{esc(v)}</strong></td><td>{esc(n)}</td>'
        f'<td><a href="{u}" rel="nofollow noopener" target="_blank">fonte</a></td></tr>'
        for c, v, n, u in SALARIOS
    )
    guia_pm = next((g for g in guias if g["slug"] == "salario-product-manager"), None)
    link_guia = (f'<p class="more"><a href="{page_link("guia/salario-product-manager")}">O guia completo do salário de Product Manager</a></p>'
                 if guia_pm else "")
    body = f"""
<p class="crumb"><a href="{page_link()}">Início</a> / Salários</p>
<section class="hero small">
  <h1>Salários em produto</h1>
  <div class="bar"></div>
  <p class="lead">Quanto ganha quem trabalha com produto no Brasil, com a fonte de cada número e a data da coleta. Todos os valores são de dezembro de 2026.</p>
</section>
<section class="box">
  <h2>Os números, com fonte</h2>
  <table class="tabela">
    <thead><tr><th>Cargo e nível</th><th>Valor por mês</th><th>O que é</th><th>Fonte</th></tr></thead>
    <tbody>{linhas}</tbody>
  </table>
  {link_guia}
</section>
<section class="box">
  <h2>Por que os números divergem tanto</h2>
  <p>São três bases diferentes. O CAGED é registro oficial de vínculo CLT: entra todo mundo com aquele CBO, inclusive quem tem o título de PM e faz outra coisa, e por isso a mediana fica baixa. O Panorama da PM3 é pesquisa com profissionais de produto, com viés de quem responde. O Salário Transparente é autodeclarado e pesa mais para empresa grande de tecnologia, então é o mais alto dos três.</p>
  <p>Nenhum deles é o salário certo. Servem para ordem de grandeza e para você chegar numa negociação com faixa, não com número solto.</p>
</section>
<section class="box">
  <h2>O que ainda não tem número aqui</h2>
  <p>Product Designer, analista de produto e cargos de agile entram nesta página quando eu tiver fonte com data para eles. Preferi deixar de fora a chutar faixa.</p>
</section>
{fontes_block([("Salário Transparente, Product Manager (recalculado em 27/12/2026)", "https://salariotransparente.com.br/salarios/product-manager"), ("Salário Transparente, Product Owner (recalculado em 25/12/2026)", "https://salariotransparente.com.br/salarios/product-owner"), ("Portal Salário, dados do CAGED, página de 03/12/2026", "https://www.salario.com.br/profissao/product-manager-cbo-142315/"), ("PM3, Panorama do Mercado de Produto 2026-2027", "https://panoramas.pm3.com.br/")], "Números conferidos em 28/12/2026. Salário muda: confira a data antes de usar.")}
{share_row("salarios", "Salários em produto no Brasil, com fonte")}
{invite_block()}
"""
    write(
        "salarios/index.html",
        layout("salarios", "Salários em produto no Brasil (2026), com fonte", "Quanto ganha Product Manager, Product Owner e outros cargos de produto no Brasil em 2026, com a fonte e a data de cada número.", body, breadcrumb([("Início", ""), ("Salários", "salarios")])),
    )


def build_semana(jobs, guias):
    from datetime import timedelta
    corte = (NOW - timedelta(days=7)).strftime("%Y-%m-%d")
    semana = [j for j in jobs if (j.get("posted_at") or "") >= corte]
    blocos = []
    for c in CFG["cargos"]:
        lista = [j for j in semana if j.get("cargo") == c["slug"]]
        if not lista:
            continue
        linhas = "".join(
            f'<li><a class="job" href="{page_link("vaga/" + j["slug"])}">'
            f'<span class="job-title">{esc(nice_title(j["title"]))}</span>'
            f'<span class="job-meta">{esc(" · ".join(x for x in [j.get("company",""), j.get("place",""), data_br(j.get("posted_at",""))] if x))}</span></a></li>'
            for j in lista
        )
        blocos.append(f'<section class="box"><h2>{esc(c["name"])} <span class="count">{len(lista)}</span></h2><ul class="jobs">{linhas}</ul></section>')
    ini = (NOW - timedelta(days=7)).strftime("%d/%m")
    fim = NOW.strftime("%d/%m/%Y")
    body = f"""
<p class="crumb"><a href="{page_link()}">Início</a> / <a href="{page_link('vagas')}">Vagas</a></p>
<section class="hero small">
  <h1>Vagas da semana</h1>
  <div class="bar"></div>
  <p class="lead">As {len(semana)} vagas publicadas no canal de vagas da comunidade entre {ini} e {fim}, separadas por área. Cada uma com link direto para o anúncio na empresa.</p>
</section>
{''.join(blocos) if blocos else '<section class="box"><p>Nenhuma vaga nova nesta semana.</p></section>'}
{fontes_block([("Canal de vagas da comunidade (origem das vagas desta semana)", JOBS_CH)], "Cada vaga tem o link do anúncio original na página dela.")}
{share_row("semana", "Vagas da semana no Produteiros de Plantão")}
{invite_block()}
"""
    write(
        "semana/index.html",
        layout("semana", f"Vagas da semana ({ini} a {fim}) | {SITE}",
               f"As {len(semana)} vagas de produto, design e agile publicadas entre {ini} e {fim}, com link direto para o anúncio.",
               body, breadcrumb([("Início", ""), ("Vagas", "vagas"), ("Vagas da semana", "semana")]), active="vagas"),
    )
    return len(semana)


def build_sitemap(guias, jobs, noticias):
    today = NOW.strftime("%Y-%m-%d")
    urls = [("", "1.0", "daily", today), ("salarios", "0.9", "weekly", today), ("semana", "0.9", "weekly", today), ("comecando", "0.9", "weekly", today), ("guias", "0.8", "weekly", today), ("noticias", "0.7", "daily", today), ("sobre", "0.3", "monthly", today), ("weszitu", "0.6", "monthly", today)]
    urls += [(f"guia/{g['slug']}", "0.9", "monthly", (g.get("updated") or g.get("published") or today)) for g in guias]
    urls += [(f"cargo/{c['slug']}", "0.7", "daily", today) for c in CFG["cargos"]]
    urls += [(f"noticia/{n['slug']}", "0.6", "monthly", n.get("date", today)[:10]) for n in noticias]
    urls += [(f"vaga/{j['slug']}", "0.6", "daily", j.get("posted_at", today)[:10]) for j in jobs if (j.get("blurb") or "").strip()]
    items = "".join(
        f"<url><loc>{canonical(p)}</loc><lastmod>{lm[:10]}</lastmod><changefreq>{cf}</changefreq><priority>{pr}</priority></url>"
        for p, pr, cf, lm in urls
    )
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>\n')
    write("sitemap.txt", "\n".join(canonical(p) for p, _pr, _cf, _lm in urls) + "\n")
    write(
        "sitemap-index.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f'<sitemap><loc>{canonical("")}sitemap.xml</loc><lastmod>{today}</lastmod></sitemap>'
        '</sitemapindex>\n',
    )
    write(
        "robots.txt",
        f"User-agent: *\nAllow: /\nDisallow: {BASE_PATH}/vagas/\n\nSitemap: {canonical('')}sitemap.xml\n",
    )


# ---------------------------------------------------------------- main
def main():
    global GUIAS
    jobs = json.loads((ROOT / "data" / "vagas.json").read_text(encoding="utf-8")).get("jobs", [])
    blurbs = {}
    bpath = ROOT / "content" / "blurbs.json"
    if bpath.exists():
        blurbs = json.loads(bpath.read_text(encoding="utf-8"))
    fichas = {}
    fpath = ROOT / "content" / "vagas_ficha.json"
    if fpath.exists():
        fichas = json.loads(fpath.read_text(encoding="utf-8"))
    for j in jobs:
        b = blurbs.get(str(j.get("msg_id", "")))
        if b:
            j["blurb"] = b
        f = fichas.get(str(j.get("msg_id", "")))
        if f:
            j["ficha"] = f
        j["place"] = (j.get("place") or "").replace("\n🔗", "").replace("🔗", "").strip().replace("Brazil", "Brasil").replace("(Remote)", "(remoto)")
    guias = load_guias()
    guias.sort(key=lambda g: (0 if g.get("principal") else 1, g.get("published", ""), g["slug"]))
    GUIAS = guias
    noticias = []
    npath = ROOT / "content" / "noticias.json"
    if npath.exists():
        noticias = json.loads(npath.read_text(encoding="utf-8"))
        for n in noticias:
            n["date_br"] = br_date(n.get("date", ""))
        noticias.sort(key=lambda n: n.get("date", ""), reverse=True)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets").mkdir(parents=True, exist_ok=True)
    src_static = ROOT / "static"
    if src_static.exists():
        for p in src_static.glob("*"):
            if p.is_file():
                shutil.copy2(p, OUT / p.name)
    src_assets = ROOT / "assets"
    for p in src_assets.rglob("*"):
        if p.is_file():
            dest = OUT / "assets" / p.relative_to(src_assets)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)

    build_home(jobs, guias, noticias)
    build_vagas(jobs)
    n_semana = build_semana(jobs, guias)
    n_jr = build_comecando(jobs, guias)
    n_modo = build_modo_pages(jobs)
    build_salarios(guias)
    build_creator()
    for c in CFG["cargos"]:
        build_cargo(c, jobs)
    for j in jobs:
        build_job(j, jobs)
    build_guias_index(guias)
    for g in guias:
        build_guia(g, guias)
    build_noticias_index(noticias)
    for n in noticias:
        build_noticia(n, noticias)
    build_sobre()
    build_404()
    build_sitemap(guias, jobs, noticias)
    build_feed(noticias, guias)
    print(f"ok: {len(jobs)} vagas, {len(guias)} guias, {len(noticias)} noticias, {n_semana} na semana -> {OUT}")


GUIAS = []


if __name__ == "__main__":
    main()
