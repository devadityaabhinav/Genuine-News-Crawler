
import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape

import feedparser
import numpy as np
import requests
from sentence_transformers import SentenceTransformer


# --------------------------------------------------
# 1. CONFIGURATION
# --------------------------------------------------

SOURCES = {
    "Reuters": ("https://feeds.reuters.com/reuters/worldNews", 0.95),
    "AP News": ("https://apnews.com/hub/apf-topnews?output=rss", 0.95),
    "BBC": ("http://feeds.bbci.co.uk/news/world/rss.xml", 0.90),
    "The Hindu": ("https://www.thehindu.com/news/national/feeder/default.rss", 0.85),
    "Indian Express": ("https://indianexpress.com/section/india/feed/", 0.80),
    "NDTV": ("https://feeds.feedburner.com/ndtvnews-top-stories", 0.75),
    "Al Jazeera": ("https://www.aljazeera.com/xml/rss/all.xml", 0.80),
    "The Guardian": ("https://www.theguardian.com/world/rss", 0.85),
}

STOPWORDS = set("""
a an the of in on at to for and or but is are was were be been
with by from as that this it its after before over new says said
say amid about into out up down will would could
""".split())

CLICKBAIT_PATTERNS = [
    r"you won'?t believe",
    r"shocking",
    r"this one (trick|weird)",
    r"\bgoes viral\b",
    r"what happened next",
    r"\bexposed\b",
    r"\bbreaking!!+",
    r"[A-Z]{6,}\s+[A-Z]{6,}",
    r"!{2,}",
    r"\bmiracle\b",
    r"they don'?t want you to know",
    r"\bsecret\b.*\brevealed\b",
]

BAD_RATINGS = (
    "false",
    "fake",
    "misleading",
    "pants on fire",
    "incorrect",
    "satire",
)

# Initial experimental thresholds.
# These should be calibrated using real article pairs.
CORROBORATION_THRESHOLD = 0.65
DUPLICATE_THRESHOLD = 0.85

FACTCHECK_API_URL = (
    "https://factchecktools.googleapis.com/v1alpha1/claims:search"
)

# Load the pretrained semantic similarity model once.
print("Loading semantic similarity model...")

model = SentenceTransformer("all-MiniLM-L6-v2")

print("Semantic similarity model loaded.")


# --------------------------------------------------
# 2. TEXT PROCESSING
# --------------------------------------------------

def clean_html(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    words = re.findall(r"[a-z0-9]+", text.lower())

    return {
        word for word in words
        if word not in STOPWORDS and len(word) > 2
    }


def article_text(article):
    return (
        article.get("title", "")
        + ". "
        + article.get("summary", "")
    ).strip()


# --------------------------------------------------
# 3. RSS FEED COLLECTION
# --------------------------------------------------

def fetch_feed(item):
    name, (url, trust) = item

    articles = []

    try:
        response = requests.get(
            url,
            timeout=15,
            headers={
                "User-Agent": "GenuineNewsCrawler/1.0"
            }
        )

        response.raise_for_status()

        feed = feedparser.parse(response.content)

        for entry in feed.entries[:40]:
            title = clean_html(entry.get("title", ""))

            if not title:
                continue

            summary = clean_html(
                entry.get("summary", "")
            )[:300]

            article = {
                "source": name,
                "trust": trust,
                "title": title,
                "summary": summary,
                "link": entry.get("link", ""),
                "published": entry.get("published", ""),
                "tokens": tokens(title + " " + summary[:120]),
            }

            articles.append(article)

    except Exception as error:
        print(f"[WARNING] {name}: {error}")

        return []

    print(f"[FETCHED] {name}: {len(articles)} articles")

    return articles


# --------------------------------------------------
# 4. SEMANTIC SIMILARITY
# --------------------------------------------------

def add_embeddings(articles):
    if not articles:
        return

    texts = [
        article_text(article)
        for article in articles
    ]

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True
    )

    for article, embedding in zip(articles, embeddings):
        article["embedding"] = embedding


def semantic_similarity(article_a, article_b):
    similarity = np.dot(
        article_a["embedding"],
        article_b["embedding"]
    )

    return float(similarity)


# --------------------------------------------------
# 5. CLICKBAIT DETECTION
# --------------------------------------------------

def clickbait_penalty(title):
    hits = sum(
        bool(
            re.search(
                pattern,
                title,
                re.I if not pattern.startswith("[A-Z]") else 0
            )
        )
        for pattern in CLICKBAIT_PATTERNS
    )

    return min(0.3, 0.15 * hits)


# --------------------------------------------------
# 6. CROSS-SOURCE CORROBORATION
# --------------------------------------------------

def corroboration(article, all_articles,
                  threshold=CORROBORATION_THRESHOLD):

    matching_sources = set()

    for other in all_articles:

        if other is article:
            continue

        # Only count reports from different publishers.
        if other["source"] == article["source"]:
            continue

        similarity = semantic_similarity(article, other)

        if similarity >= threshold:
            matching_sources.add(other["source"])

    corroboration_score = min(
        1.0,
        len(matching_sources) / 3
    )

    return corroboration_score, sorted(matching_sources)


# --------------------------------------------------
# 7. OPTIONAL GOOGLE FACT CHECK API
# --------------------------------------------------

def fact_check_flag(title, api_key):

    if not api_key:
        return None

    try:
        response = requests.get(
            FACTCHECK_API_URL,
            params={
                "query": title,
                "key": api_key,
                "pageSize": 3,
            },
            timeout=15
        )

        response.raise_for_status()

        data = response.json()

        for claim in data.get("claims", []):

            for review in claim.get("claimReview", []):

                rating = review.get(
                    "textualRating", ""
                ).lower()

                if any(
                    bad_rating in rating
                    for bad_rating in BAD_RATINGS
                ):
                    return rating

    except Exception as error:
        print(f"[FACT-CHECK WARNING] {error}")

    return None


# --------------------------------------------------
# 8. MAIN CRAWLER
# --------------------------------------------------

def run(min_score):

    print("\nStarting news crawler...\n")

    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = list(
            pool.map(fetch_feed, SOURCES.items())
        )

    articles = [
        article
        for batch in batches
        for article in batch
    ]

    print(f"\nFetched {len(articles)} articles.")

    if not articles:
        print("No articles collected.")
        return []

    # Generate semantic embeddings once per article.
    print("\nGenerating semantic embeddings...")

    add_embeddings(articles)

    api_key = os.getenv("FACTCHECK_API_KEY")

    accepted = []

    seen = []

    stats = {
        "fact_check_rejected": 0,
        "low_score_rejected": 0,
        "duplicates_rejected": 0,
    }

    # Analyse each article.
    for article in articles:

        corr, also_in = corroboration(
            article,
            articles
        )

        penalty = clickbait_penalty(
            article["title"]
        )

        score = (
            0.5 * article["trust"]
            + 0.5 * corr
            - penalty
        )

        # Optional fact-check rejection.
        flag = fact_check_flag(
            article["title"],
            api_key
        )

        if flag:
            stats["fact_check_rejected"] += 1
            continue

        # Minimum credibility score filter.
        if score < min_score:
            stats["low_score_rejected"] += 1
            continue

        # Semantic duplicate detection.
        duplicate = False

        for old in seen:

            if semantic_similarity(
                article,
                old
            ) > DUPLICATE_THRESHOLD:

                duplicate = True
                break

        if duplicate:
            stats["duplicates_rejected"] += 1
            continue

        seen.append(article)

        accepted_article = {
            "source": article["source"],
            "trust": article["trust"],
            "title": article["title"],
            "summary": article["summary"],
            "link": article["link"],
            "published": article["published"],
            "corroboration": round(corr, 3),
            "also_reported_by": also_in,
            "clickbait_penalty": round(penalty, 3),
            "credibility_score": round(score, 3),
        }

        accepted.append(accepted_article)

    # Highest-scoring articles first.
    accepted.sort(
        key=lambda article: article["credibility_score"],
        reverse=True
    )

    print("\n========== CRAWLER REPORT ==========")
    print(f"Sources configured:       {len(SOURCES)}")
    print(f"Articles fetched:          {len(articles)}")
    print(f"Fact-check rejected:       {stats['fact_check_rejected']}")
    print(f"Low-score rejected:        {stats['low_score_rejected']}")
    print(f"Duplicates rejected:       {stats['duplicates_rejected']}")
    print(f"Articles saved:            {len(accepted)}")
    print("====================================\n")

    return accepted


# --------------------------------------------------
# 9. COMMAND LINE ARGUMENTS AND JSON OUTPUT
# --------------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="AI-assisted Genuine News Crawler"
    )

    parser.add_argument(
        "--min-score",
        type=float,
        default=0.6
    )

    parser.add_argument(
        "--out",
        default="genuine_news.json"
    )

    args = parser.parse_args()

    news = run(args.min_score)

    output = {
        "generated": datetime.now(
            timezone.utc
        ).isoformat(),

        "items": news
    }

    with open(
        args.out,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            output,
            file,
            indent=2,
            ensure_ascii=False
        )

    print(f"Saved {len(news)} articles to {args.out}")

    print("\n========== TOP NEWS ==========\n")

    for index, article in enumerate(news[:20], 1):

        print(
            f"{index}. [{article['credibility_score']}] "
            f"{article['title']}"
        )

        print(f"   Source: {article['source']}")
        print(
            f"   Also reported by: "
            f"{', '.join(article['also_reported_by']) or 'None'}"
        )
        print()
