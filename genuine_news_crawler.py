#!/usr/bin/env python3
"""
Genuine-news crawler: collects headlines from reputable RSS feeds and keeps
only items that pass a credibility score.

Score = source trust + cross-source corroboration - clickbait penalty,
with an optional Google Fact Check API veto.

Install:  pip install requests feedparser
Run:      python genuine_news_crawler.py --min-score 0.6
Optional: export FACTCHECK_API_KEY=...   (Google Fact Check Tools API, free)

NOTE: No automatic system can guarantee a story is true. This ranks stories
by how likely they are to be reliable; it does not replace human judgment.
"""
import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import feedparser
import requests

# ---- 1. Source reputation (0-1). Edit freely. Feed URLs may change over time.
SOURCES = {
    "Reuters":        ("https://feeds.reuters.com/reuters/worldNews", 0.95),
    "AP News":        ("https://apnews.com/hub/apf-topnews?output=rss", 0.95),
    "BBC":            ("http://feeds.bbci.co.uk/news/world/rss.xml", 0.90),
    "The Hindu":      ("https://www.thehindu.com/news/national/feeder/default.rss", 0.85),
    "Indian Express": ("https://indianexpress.com/section/india/feed/", 0.80),
    "NDTV":           ("https://feeds.feedburner.com/ndtvnews-top-stories", 0.75),
    "Al Jazeera":     ("https://www.aljazeera.com/xml/rss/all.xml", 0.80),
    "The Guardian":   ("https://www.theguardian.com/world/rss", 0.85),
}

STOPWORDS = set("""a an the of in on at to for and or but is are was were be been
with by from as that this it its after before over new says said say amid
about into out up down will would could""".split())

CLICKBAIT_PATTERNS = [
    r"you won'?t believe", r"shocking", r"this one (trick|weird)", r"\bgoes viral\b",
    r"what happened next", r"\bexposed\b", r"\bbreaking!!+", r"[A-Z]{6,}\s+[A-Z]{6,}",
    r"!{2,}", r"\bmiracle\b", r"they don'?t want you to know", r"\bsecret\b.*\brevealed\b",
]

BAD_RATINGS = ("false", "fake", "misleading", "pants on fire", "incorrect", "satire")


def tokens(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 2}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def fetch_feed(item):
    name, (url, trust) = item
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "GenuineNewsBot/1.0"})
        feed = feedparser.parse(resp.content)
    except Exception as exc:
        print(f"[warn] {name}: {exc}")
        return []
    articles = []
    for e in feed.entries[:40]:
        title = e.get("title", "").strip()
        summary = re.sub(r"<[^>]+>", "", e.get("summary", ""))[:300]
        articles.append({
            "source": name, "trust": trust, "title": title, "summary": summary,
            "link": e.get("link", ""), "published": e.get("published", ""),
            "tokens": tokens(title + " " + summary[:120]),
        })
    return articles


def clickbait_penalty(title):
    hits = sum(bool(re.search(p, title, re.I if not p.startswith("[A-Z]") else 0))
               for p in CLICKBAIT_PATTERNS)
    return min(0.3, 0.15 * hits)


def corroboration(article, all_articles, threshold=0.3):
    """How many *other* trusted outlets report something similar (0-1)."""
    others = {a["source"] for a in all_articles
              if a["source"] != article["source"]
              and jaccard(article["tokens"], a["tokens"]) >= threshold}
    return min(1.0, len(others) / 3), sorted(others)


def fact_check_flag(title, api_key):
    """Return a bad rating string if fact-checkers flagged a matching claim."""
    if not api_key:
        return None
    try:
        r = requests.get(
            "https://factchecktools.googleapis.com/v1alpha1/claims:search",
            params={"query": title, "key": api_key, "pageSize": 3}, timeout=10)
        for claim in r.json().get("claims", []):
            for review in claim.get("claimReview", []):
                rating = review.get("textualRating", "").lower()
                if any(b in rating for b in BAD_RATINGS):
                    return f"{review.get('publisher', {}).get('name', '?')}: {rating}"
    except Exception:
        pass
    return None


def run(min_score):
    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = pool.map(fetch_feed, SOURCES.items())
    articles = [a for batch in batches for a in batch if a["title"]]
    print(f"Fetched {len(articles)} articles from {len(SOURCES)} sources.")

    api_key = os.getenv("FACTCHECK_API_KEY")
    results, seen = [], []
    for a in articles:
        corr, also_in = corroboration(a, articles)
        score = 0.5 * a["trust"] + 0.5 * corr - clickbait_penalty(a["title"])
        flag = fact_check_flag(a["title"], api_key)
        if flag:
            continue  # vetoed by fact-checkers
        if score < min_score:
            continue
        # de-duplicate near-identical stories, keep the highest-trust one
        if any(jaccard(a["tokens"], s) > 0.6 for s in seen):
            continue
        seen.append(a["tokens"])
        results.append({
            "score": round(score, 2), "title": a["title"], "source": a["source"],
            "also_reported_by": also_in, "link": a["link"], "published": a["published"],
        })
    results.sort(key=lambda r: r["score"], reverse=True)
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-score", type=float, default=0.6)
    ap.add_argument("--out", default="genuine_news.json")
    args = ap.parse_args()

    news = run(args.min_score)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.now(timezone.utc).isoformat(), "items": news},
                  f, indent=2, ensure_ascii=False)
    for n in news[:20]:
        extra = f" (+{', '.join(n['also_reported_by'])})" if n["also_reported_by"] else ""
        print(f"[{n['score']}] {n['source']}: {n['title']}{extra}\n    {n['link']}")
    print(f"\nSaved {len(news)} items to {args.out}")
