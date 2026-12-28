#!/usr/bin/env python3
"""Coleta as vagas publicadas no grupo de vagas a partir das paginas publicas do Telegram."""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
DATA = os.path.join(ROOT, "data", "vagas.json")

UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Mobile Safari/537.36")

CARGO_RULES = [
    ("sap", ["sap"]),
    ("design", ["product designer", "designer", "ux", "ui ", "design ops", "design system"]),
    ("agile", ["scrum master", "agile coach", "agilista", "product owner", "po ", "kanban"]),
    ("dados", ["dados", "data engineer", "data scientist", "analista de dados", "business intelligence", "bi "]),
    ("dev", ["engenheir", "desenvolvedor", "developer", "software", "full stack", "backend", "frontend", "front-end", "back-end", "qa "]),
    ("projetos", ["projetos", "project manager", "pmo", "gestor de projeto"]),
    ("produto", ["product manager", "product lead", "gerente de produto", "analista de produto", "product", "produto"]),
]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "ignore")


def text_of(page):
    m = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', page, re.S)
    if not m:
        return None
    raw = m.group(1)
    raw = re.sub(r"<br\s*/?>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    return html.unescape(raw).strip()


def posted_at(page):
    m = re.search(r'<time[^>]*datetime="([^"]+)"', page)
    return m.group(1) if m else ""


def parse_post(text):
    if "\U0001F4BC" not in text:
        return None
    body = text.split("\U0001F4BC", 1)[1]
    url = ""
    m = re.search(r"https?://\S+", body)
    if m:
        url = m.group(0).rstrip(").,")
        body = body[: m.start()]
    place = ""
    if "\U0001F4CD" in body:
        body, place = body.split("\U0001F4CD", 1)
    place = place.split("\U0001F517")[0].strip(" \n\t\u00b7")
    body = body.split("\U0001F517")[0].strip(" \n\t\u00b7\u2014\u2013-")
    title, company = body, ""
    for sep in (" \u2014 ", " \u2013 ", " - "):
        if sep in body:
            title, company = body.split(sep, 1)
            break
    return {"title": title.strip(), "company": company.strip(), "place": place, "url": url}


def classify(title, company):
    t = title.lower()
    first = re.split(r"[|\u2013\u2014]|\s-\s", t)[0].strip()
    for slug, keys in CARGO_RULES:
        if any(k in first for k in keys):
            return slug
    for slug, keys in CARGO_RULES:
        if any(k in t for k in keys):
            return slug
    return ""


def mode_of(place):
    p = place.lower()
    if "remoto" in p or "remote" in p or "home office" in p:
        return "remoto"
    if "h\u00edbrido" in p or "hibrido" in p or "hybrid" in p:
        return "hibrido"
    if "presencial" in p:
        return "presencial"
    return ""


def slugify(s):
    s = s.lower()
    for a, b in [("\u00e1","a"),("\u00e0","a"),("\u00e3","a"),("\u00e2","a"),("\u00e4","a"),
                 ("\u00e9","e"),("\u00e8","e"),("\u00ea","e"),("\u00eb","e"),
                 ("\u00ed","i"),("\u00ec","i"),("\u00ee","i"),("\u00ef","i"),
                 ("\u00f3","o"),("\u00f2","o"),("\u00f5","o"),("\u00f4","o"),("\u00f6","o"),
                 ("\u00fa","u"),("\u00f9","u"),("\u00fb","u"),("\u00fc","u"),("\u00e7","c")]:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")[:70]


def load():
    if os.path.exists(DATA):
        return json.load(open(DATA, encoding="utf-8"))
    return {"jobs": [], "last_id": 0}


def save(state):
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    json.dump(state, open(DATA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def fetch_pages(ids, workers=6):
    out = {}
    def one(i):
        try:
            return i, fetch(f"https://t.me/{CFG['jobs_chat']}/{i}?embed=1")
        except Exception:
            return i, None
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, page in ex.map(one, ids):
            out[i] = page
    return out


def add(state, msg_id, page=None):
    if page is None:
        page = fetch(f"https://t.me/{CFG['jobs_chat']}/{msg_id}?embed=1")
    text = text_of(page)
    if not text:
        return False
    parsed = parse_post(text)
    if not parsed:
        return False
    cargo = classify(parsed["title"], parsed["company"])
    if not cargo:
        return False
    if msg_id in {j["msg_id"] for j in state["jobs"]}:
        return False
    state["jobs"].append({
        "msg_id": msg_id,
        "title": parsed["title"],
        "company": parsed["company"],
        "place": parsed["place"],
        "mode": mode_of(parsed["place"]),
        "cargo": cargo,
        "url": parsed["url"],
        "posted_at": posted_at(page),
        "slug": f"{slugify(parsed['title'])}-{msg_id}",
        "blurb": "",
    })
    state["last_id"] = max(state["last_id"], msg_id)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", nargs="*", type=int, default=[])
    ap.add_argument("--scan", type=int, default=300)
    args = ap.parse_args()
    state = load()
    added = 0
    for msg_id in args.seed:
        try:
            if add(state, msg_id):
                added += 1
        except Exception as e:
            print(f"id {msg_id}: {e}", file=sys.stderr)
        time.sleep(0.4)
    if args.scan:
        nxt = state["last_id"] + 1
        ids = list(range(nxt, nxt + args.scan))
        pages = fetch_pages(ids)
        for msg_id in ids:
            try:
                if add(state, msg_id, pages.get(msg_id)):
                    added += 1
            except Exception as e:
                print(f"id {msg_id}: {e}", file=sys.stderr)
    state["jobs"].sort(key=lambda j: j["msg_id"])
    save(state)
    print(f"novas: {added} | total: {len(state['jobs'])} | ultimo id: {state['last_id']}")
    for j in state["jobs"][-5:]:
        print(f"  {j['msg_id']} [{j['cargo']}] {j['title']} - {j['company']} | {j['place']} | {j['url'][:40]}")


if __name__ == "__main__":
    main()
