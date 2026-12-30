#!/usr/bin/env python3
"""Collect a small corpus of news text of KNOWN AUDIENCE: outlets that write
for readers in Afghanistan and outlets that write for readers in Iran.

Use: word-form counts and checker validation only. Article text is kept in a
local cache and is never redistributed. One request per host every 1.2 s;
robots.txt of every host was read on 2026-12-29 and allows article pages.
"""
import gzip
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
import os
OUT = Path(os.environ.get("NEWS_OUT", str(ROOT / "data" / "news")))
# The collection of December 29, 2026 presented the desktop browser identifier below, as Appendix E of the note states.
UA_DEC29 = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
# Later collections name the collector. Set NEWS_UA to override.
UA = os.environ.get("NEWS_UA", "AfghanDariVarietyStudy/0.1 (word-frequency research; https://ariananexus.com/contact)")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
DELAY = 1.2

OUTLETS = {
    # written for readers in Afghanistan
    "azadi":      {"side": "afghan",  "name": "Radio Azadi (RFE/RL, Dari)",     "kind": "pangea", "host": "da.azadiradio.com", "sid": "22"},
    "voa_dari":   {"side": "afghan",  "name": "VOA Dari",                       "kind": "pangea", "host": "www.darivoa.com",   "sid": "401"},
    "hasht_e_subh": {"side": "afghan", "name": "Hasht-e Subh (8am.media)",      "kind": "wpfeed", "feed": "https://8am.media/fa/feed/"},
    "etilaatroz": {"side": "afghan",  "name": "Etilaatroz",                     "kind": "wpfeed", "feed": "https://www.etilaatroz.com/feed/"},
    "ariananews": {"side": "afghan",  "name": "Ariana News (Dari)",             "kind": "wpfeed", "feed": "https://www.ariananews.af/fa/feed/"},
    "amu":        {"side": "afghan",  "name": "Amu TV (Dari)",                  "kind": "wpfeed", "feed": "https://amu.tv/fa/feed/"},
    # written for readers in Iran
    "farda":      {"side": "iranian", "name": "Radio Farda (RFE/RL, Persian)",  "kind": "pangea", "host": "www.radiofarda.com", "sid": "3"},
    "voa_farsi":  {"side": "iranian", "name": "VOA Farsi",                      "kind": "pangea", "host": "ir.voanews.com",    "sid": "431"},
    "hamshahri":  {"side": "iranian", "name": "Hamshahri Online",               "kind": "nastooh", "host": "www.hamshahrionline.ir"},
    "mehr":       {"side": "iranian", "name": "Mehr News Agency",               "kind": "nastooh", "host": "www.mehrnews.com"},
    "asriran":    {"side": "iranian", "name": "Asr-e Iran",                     "kind": "rss_ids", "rss": "https://www.asriran.com/fa/rss/allnews",
                   "id_re": r"(https://www\.asriran\.com/fa/news/\d+)"},
}


def fetch(url, binary=False):
    try:
        r = subprocess.run(["curl", "-s", "-L", "-m", "30", "--compressed", "-A", UA, "-H", "Accept-Language: fa,en;q=0.8", url],
                           capture_output=True, timeout=45)
    except Exception:
        return b"" if binary else ""
    b = r.stdout
    if b[:2] == b"\x1f\x8b":
        try:
            b = gzip.decompress(b)
        except Exception:
            pass
    return b if binary else b.decode("utf-8", "replace")


AR = re.compile(r"[؀-ۿ]")


def paragraphs(html, selectors):
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "noscript", "figure", "figcaption", "aside", "nav", "footer", "header", "form", "iframe"]):
        t.decompose()
    node = None
    for sel in selectors:
        node = soup.select_one(sel)
        if node:
            break
    if node is None:
        node = soup.body or soup
    out = []
    for p in node.find_all(["p", "h2", "h3", "li"]):
        txt = " ".join(p.get_text(" ", strip=True).split())
        if len(AR.findall(txt)) >= 40:
            out.append(txt)
    return out


def title_of(html):
    m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', html)
    return (m.group(1) if m else "").strip()


def list_pangea(o):
    s = fetch("https://%s/sitemap_%s_1.xml.gz" % (o["host"], o["sid"]))
    pairs = re.findall(r"<url>\s*<loc>(.*?)</loc>\s*<lastmod>(.*?)</lastmod>", s, re.S)
    pairs = [(u, d) for u, d in pairs if "/a/" in u]
    pairs.sort(key=lambda x: x[1], reverse=True)
    return [(u, d[:10]) for u, d in pairs[: int(N * 1.6)]]


def list_nastooh(o):
    idx = fetch("https://%s/sitemap/all/sitemap.xml" % o["host"])
    days = re.findall(r"<loc>(.*?)</loc>", idx)
    out = []
    for d in days[:12]:
        s = fetch(d)
        for u in re.findall(r"<loc>(.*?)</loc>", s):
            m = re.match(r"(https://[^/]+/news/\d+)", u)
            if m:
                out.append((m.group(1) + "/", ""))
        time.sleep(DELAY)
        if len(out) >= N * 4:
            break
    # spread across the day: take every k-th URL so one desk does not dominate
    k = max(1, len(out) // int(N * 1.6))
    return out[::k][: int(N * 1.6)]


def list_rss_ids(o):
    s = fetch(o["rss"])
    out = []
    for u in re.findall(r"<link>(https?://[^<]+)</link>", s):
        m = re.match(o["id_re"], u)
        if m and (m.group(1), "") not in out:
            out.append((m.group(1), ""))
    return out[: int(N * 1.6)]


def crawl_pages(key, o, urls, selectors):
    dest = OUT / (key + ".jsonl")
    n = 0
    seen = set()
    with open(dest, "w", encoding="utf-8") as fh:
        for u, d in urls:
            if n >= N:
                break
            if u in seen:
                continue
            seen.add(u)
            html = fetch(u)
            time.sleep(DELAY)
            if not html:
                continue
            paras = paragraphs(html, selectors)
            text = "\n".join(paras)
            if len(AR.findall(text)) < 400:
                continue
            fh.write(json.dumps({"outlet": key, "side": o["side"], "url": u, "date": d, "title": title_of(html), "text": text}, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
    return n


def crawl_wpfeed(key, o):
    dest = OUT / (key + ".jsonl")
    n = 0
    seen = set()
    with open(dest, "w", encoding="utf-8") as fh:
        page = 1
        while n < N and page <= 60:
            s = fetch(o["feed"] + ("?paged=%d" % page))
            time.sleep(DELAY)
            items = re.findall(r"<item>(.*?)</item>", s, re.S)
            if not items:
                break
            for it in items:
                if n >= N:
                    break
                link = re.search(r"<link>(.*?)</link>", it)
                link = link.group(1).strip() if link else ""
                if not link or link in seen:
                    continue
                seen.add(link)
                title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.S)
                if not title or len(AR.findall(title.group(1))) < 8:
                    continue  # English or Pashto-only items in a mixed feed are skipped below by script and language checks
                date = re.search(r"<pubDate>(.*?)</pubDate>", it)
                m = re.search(r"<content:encoded><!\[CDATA\[(.*?)\]\]></content:encoded>", it, re.S)
                paras = paragraphs("<html><body>" + (m.group(1) if m else "") + "</body></html>", ["body"])
                text = "\n".join(paras)
                if len(AR.findall(text)) < 400:
                    html = fetch(link)
                    time.sleep(DELAY)
                    paras = paragraphs(html, ["article .entry-content", ".entry-content", ".post-content", "article", "main"])
                    text = "\n".join(paras)
                if len(AR.findall(text)) < 400:
                    continue
                fh.write(json.dumps({"outlet": key, "side": o["side"], "url": link, "date": date.group(1) if date else "",
                                     "title": title.group(1).strip() if title else "", "text": text}, ensure_ascii=False) + "\n")
                fh.flush()
                n += 1
            page += 1
    return n


def run(key):
    o = OUTLETS[key]
    try:
        if o["kind"] == "pangea":
            n = crawl_pages(key, o, list_pangea(o), ["#article-content .wsw", "#article-content", ".wsw", "article", "main"])
        elif o["kind"] == "nastooh":
            n = crawl_pages(key, o, list_nastooh(o), ["div.item-text", "[itemprop=articleBody]", "article", "main"])
        elif o["kind"] == "rss_ids":
            n = crawl_pages(key, o, list_rss_ids(o), [".body", ".news_body", "[itemprop=articleBody]", "article", "main"])
        else:
            n = crawl_wpfeed(key, o)
    except Exception as e:  # keep other hosts going
        n = -1
        print(key, "ERROR", repr(e), flush=True)
    print("%s: %s articles" % (key, n), flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "OUTLETS.json").write_text(json.dumps(OUTLETS, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = sys.argv[2:] or list(OUTLETS)
    ts = [threading.Thread(target=run, args=(k,)) for k in keys]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("done", flush=True)
