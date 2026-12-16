# Genuine News Crawler

An AI-assisted, multi-source news aggregation and credibility-ranking
prototype built with Python. It collects articles from configured RSS
feeds, converts article text into semantic embeddings, compares coverage
across publishers, applies heuristic credibility signals, filters likely
duplicates, and exports ranked results as JSON.

> **Important:** This project does not prove whether a news article is
> true or false. Its score is a heuristic ranking signal based on
> configured publisher weights, semantic similarity, and
> clickbait-pattern penalties. Semantic similarity indicates related
> text, not independent verification or factual accuracy.

## Features

-   **Multi-source RSS collection:** Fetches news from configured
    publishers.
-   **Concurrent feed fetching:** Uses `ThreadPoolExecutor` to fetch
    multiple feeds concurrently.
-   **Text cleaning:** Removes HTML markup and normalizes article text.
-   **AI/NLP semantic embeddings:** Integrates the pretrained
    `all-MiniLM-L6-v2` Sentence Transformer model to represent article
    text as numerical vectors.
-   **Semantic similarity:** Uses cosine similarity (implemented as a
    NumPy dot product on normalized embeddings) to compare articles.
-   **Cross-publisher comparison:** Identifies publishers with articles
    whose semantic similarity exceeds a configurable threshold.
-   **Heuristic credibility score:** Combines configured publisher trust
    weights, corroboration, and clickbait penalties.
-   **Clickbait-pattern detection:** Applies regular-expression patterns
    to article headlines.
-   **Optional fact-check lookup:** Can query the Google Fact Check
    Tools API when an API key is configured.
-   **Duplicate filtering:** Filters highly similar articles against
    previously accepted articles.
-   **JSON reporting:** Saves ranked articles and run statistics to a
    JSON file.

## How it works

``` text
Configured RSS feed URLs
          |
          v
Concurrent RSS fetching
(requests + feedparser)
          |
          v
Extract title, summary, link,
publisher and publication date
          |
          v
Clean article text
          |
          v
Sentence Transformer
(all-MiniLM-L6-v2)
          |
          v
Numerical embeddings
          |
          +--------------------------+
          |                          |
          v                          v
Cross-publisher similarity     Duplicate comparison
          |
          v
Corroboration signal
          |
          +--------------------------+
          |                          |
          v                          v
Publisher trust weight      Clickbait penalty
          |                          |
          +------------+-------------+
                       |
                       v
             Heuristic score
                       |
                       v
       Optional Google Fact Check lookup
                       |
                       v
             Filter and rank articles
                       |
                       v
              JSON output report
```

### Semantic similarity

The project uses the pretrained Sentence Transformer model
`all-MiniLM-L6-v2`. It encodes each article's title and summary into an
embedding. The model produces 384-dimensional embeddings.

Embeddings are generated once per article. The code requests normalized
embeddings:

``` python
embeddings = model.encode(
    texts,
    convert_to_numpy=True,
    normalize_embeddings=True,
    show_progress_bar=True
)
```

Because the vectors are normalized, their dot product is equivalent to
cosine similarity:

``` python
similarity = np.dot(
    article_a["embedding"],
    article_b["embedding"]
)
```

A higher similarity score indicates that two pieces of text are more
semantically related. It does **not** establish that they describe the
exact same event or that either report is correct.

### Current scoring approach

The current implementation calculates:

``` text
score = 0.5 * publisher_trust
      + 0.5 * corroboration_score
      - clickbait_penalty
```

The corroboration score is based on the number of distinct other
publishers with a sufficiently similar article:

``` text
corroboration_score = min(1.0, matching_publisher_count / 3)
```

The current initial thresholds are:

-   Corroboration similarity threshold: `0.65`
-   Duplicate similarity threshold: `0.85`
-   Minimum score by default: `0.6`

These are experimental starting values, not scientifically validated
thresholds. They should be evaluated and calibrated using labelled
article pairs and real-world test data.

## Configured news sources

The current code includes these RSS sources:

-   Reuters
-   AP News
-   BBC
-   The Hindu
-   The Indian Express
-   NDTV
-   Al Jazeera
-   The Guardian

Feed URLs and publisher trust weights are defined in the `SOURCES`
dictionary in the Python script. RSS availability and feed formats can
change; a failed or unavailable feed may be skipped and reported as a
warning.

The crawler currently examines at most 40 entries from each feed during
a run. The theoretical maximum is therefore 320 entries when all eight
feeds provide 40 entries. Actual counts will usually be lower and depend
on feed availability and content.

## Technology stack

-   **Python**
-   **Requests** --- HTTP requests to RSS feeds and the optional
    fact-check API
-   **Feedparser** --- parsing RSS feed data
-   **Sentence Transformers** --- pretrained NLP embedding model
-   **NumPy** --- numerical arrays and vector dot products
-   **Regular expressions** --- text cleaning and clickbait-pattern
    checks
-   **ThreadPoolExecutor** --- concurrent RSS feed fetching
-   **JSON** --- output storage
-   **Google Fact Check Tools API** --- optional external claim-review
    lookup

## Requirements

-   Python 3.10 or a compatible Python version supported by the
    installed dependencies
-   Internet connection to access RSS feeds and download the model on
    first use
-   Sufficient disk space and memory for PyTorch, Sentence Transformers,
    and the model
-   Google Fact Check Tools API key only if you want to enable the
    optional fact-check lookup

## Installation

It is recommended to use a virtual environment.

### Linux / macOS

``` bash
git clone <your-repository-url>
cd <your-project-directory>

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install requests feedparser numpy sentence-transformers
```

### Windows (PowerShell)

``` powershell
git clone <your-repository-url>
cd <your-project-directory>

py -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install requests feedparser numpy sentence-transformers
```

If you already have the project files locally, skip the `git clone`
command and open a terminal in the project directory.

## Running the crawler

Replace `genuine_news_crawler.py` below with the actual name of your
Python script if it differs.

``` bash
python genuine_news_crawler.py
```

By default, the program uses a minimum score of `0.6` and writes the
output to `genuine_news.json`.

You can override these values:

``` bash
python genuine_news_crawler.py --min-score 0.5 --out results.json
```

Available command-line arguments:

  -----------------------------------------------------------------------
  Argument                Description             Default
  ----------------------- ----------------------- -----------------------
  `--min-score`           Minimum heuristic score `0.6`
                          required to keep an     
                          article                 

  `--out`                 Output JSON file path   `genuine_news.json`
  -----------------------------------------------------------------------

On the first run, Sentence Transformers may download `all-MiniLM-L6-v2`.
This can take time and requires an internet connection. Later runs
normally use the locally cached model.

## Optional Google Fact Check Tools API

The fact-check lookup is optional. Without an API key, the crawler skips
this external lookup and continues with its other ranking steps.

Set the `FACTCHECK_API_KEY` environment variable before running the
script.

### Linux / macOS

``` bash
export FACTCHECK_API_KEY="your_api_key_here"
python genuine_news_crawler.py
```

### Windows PowerShell

``` powershell
$env:FACTCHECK_API_KEY="your_api_key_here"
python genuine_news_crawler.py
```

Do not commit your API key to GitHub. Keep it in an environment variable
or a local environment file excluded from version control.

The current implementation searches the Google Fact Check Tools API for
claim reviews matching an article title and checks returned textual
ratings against a configured list of negative-rating phrases. This is a
limited lookup, not a comprehensive verification of the article.

## Output

The crawler writes a JSON document containing:

-   `generated` --- UTC timestamp for the run
-   `items` --- accepted articles sorted by descending heuristic
    credibility score

Each accepted item can include:

  -----------------------------------------------------------------------
  Field                               Meaning
  ----------------------------------- -----------------------------------
  `source`                            Publisher name

  `trust`                             Configured publisher trust weight

  `title`                             Article headline

  `summary`                           Cleaned article summary

  `link`                              Article URL

  `published`                         Publication date supplied by the
                                      feed

  `corroboration`                     Calculated cross-publisher
                                      corroboration signal

  `also_reported_by`                  Other publishers with sufficiently
                                      similar coverage

  `clickbait_penalty`                 Applied headline-pattern penalty

  `credibility_score`                 Final heuristic score
  -----------------------------------------------------------------------

Example output structure (illustrative only):

``` json
{
  "generated": "2026-12-16T10:00:00+00:00",
  "items": [
    {
      "source": "Example Publisher",
      "trust": 0.9,
      "title": "Example news headline",
      "summary": "Example article summary.",
      "link": "https://example.com/article",
      "published": "Tue, 15 Dec 2026 10:00:00 GMT",
      "corroboration": 0.667,
      "also_reported_by": ["Another Publisher", "Third Publisher"],
      "clickbait_penalty": 0.0,
      "credibility_score": 0.783
    }
  ]
}
```

## Project limitations

This is a prototype for news aggregation and heuristic ranking.
Important limitations include:

1.  **Not a truth detector:** A high score does not mean an article is
    true, and a low score does not mean it is false.
2.  **Similarity is not event verification:** Articles about the same
    broad topic can be similar even when they describe different events.
3.  **Publisher weights are manually assigned:** They are assumptions in
    configuration, not objective or independently validated reliability
    measurements.
4.  **Corroboration may not be independent:** Publishers may rely on the
    same news agency, press release, source, or original report.
5.  **Thresholds need evaluation:** Similarity thresholds and score
    weights have not yet been established through a formal labelled
    evaluation dataset.
6.  **Fact-check coverage is limited:** The optional API may not contain
    a matching review, and a title-based search does not verify every
    claim in an article.
7.  **RSS feeds can fail or change:** Network errors, DNS problems, rate
    limits, and feed-format changes can affect collection.
8.  **Duplicate selection is order-dependent:** The current
    implementation keeps the first accepted article that passes the
    duplicate check; it does not necessarily retain the highest-scoring
    version of a duplicate group.
9.  **Performance:** Pairwise article comparisons become more expensive
    as the number of collected articles increases.

## Possible future improvements

-   Add event-level matching using named entities, dates, and event
    extraction.
-   Build a labelled dataset to evaluate false matches and missed
    matches.
-   Calibrate publisher weights, similarity thresholds, and scoring
    components.
-   Improve duplicate grouping so the best representative article is
    retained.
-   Add topic classification and article summarization.
-   Add transparent explanations for each score component.
-   Build a FastAPI backend and React dashboard for browsing and
    filtering results.
-   Add automated tests, structured logging, and scheduled feed updates.

## Repository structure

A simple starting structure could look like this:

``` text
genuine-news-crawler/
├── genuine_news_crawler.py
├── README.md
├── requirements.txt
├── .gitignore
└── genuine_news.json       # generated output; usually not committed
```

The current project may use a different layout. Update this section to
match the actual repository before publishing.

## Suggested `requirements.txt`

``` text
requests
feedparser
numpy
sentence-transformers
```

Generate it from the environment you tested if you want to pin exact
dependency versions:

``` bash
python -m pip freeze > requirements.txt
```

## Responsible use

Use the crawler as a tool for organizing and comparing news coverage,
not as an authority on truth. Readers should open the original articles,
inspect their evidence, and consult reliable independent sources before
making decisions based on a story.

## Author

**Aditya Abhinav**

Add your GitHub profile and repository links here before publishing:

-   GitHub: `https://github.com/devadityaabhinav`
-   Project repository: `<add-your-repository-url>`

## License

Choose and add a license before making the repository public. If you
have not selected one, do not imply that the project is already licensed
for reuse.
