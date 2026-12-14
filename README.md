# Problem it is solving 

The problem of information overload and difficulty identifying potentially credible news from multiple sources.

## Input: News overload

Collects articles from multiple configured RSS feeds.


## Analysis: Compare and evaluate

Examines source reputation, headline patterns and similarity between reports.

## Output: Filtered news collection

Saves articles that pass your configured credibility and duplicate filters.


**IMPROVEMENTS** 

## 1. Jaccaard to Semantic Similarity : 

• Jaccard Similarity (Lexical/Surface Level). It treats words like arbitrary IDs and has no concept of definitions. Because the two sentences only share the words "on" and "the", Jaccard views them as mostly unrelated and gives a very low score (~0.22).

• Semantic Similarity (Conceptual/Meaning Level). It converts both sentences into dense numerical vectors (embeddings) using a neural network. Because the model learned during training that "feline" ≈ "cat" and "rug" ≈ "mat", their vectors point in nearly the same direction in vector space, yielding a high similarity score (e.g., ~0.85 using cosine similarity).

