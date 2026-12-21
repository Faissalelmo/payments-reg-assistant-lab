"""Search over the legal passages: by meaning (embeddings), or by words (BM25) if embeddings are unavailable."""
import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1] / "data"
STOP = set("le la les l de des du d un une et ou a au aux en dans sur par pour que qui qu ce cette ces son sa ses "
           "est sont il elle se s ne pas avec quel quelle quels quelles".split())


def words(text):
    text = text.lower().replace("’", " ").replace("'", " ")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return [w[:-1] if len(w) > 4 and w[-1] in "sx" else w
            for w in re.findall(r"[a-z0-9]+", text) if w not in STOP]


class Index:
    def __init__(self, k1=1.4, b=0.75):
        self.articles = json.loads((DATA / "articles.json").read_text(encoding="utf-8"))
        self.chunks = json.loads((DATA / "chunks.json").read_text(encoding="utf-8"))
        self.counts = [Counter(words(f"{c['title']} {c['text']}")) for c in self.chunks]
        lengths = [sum(c.values()) for c in self.counts]
        mean = sum(lengths) / len(lengths)
        self.k1, self.norm = k1, [k1 * (1 - b + b * n / mean) for n in lengths]
        df = Counter(w for c in self.counts for w in c)
        self.idf = {w: math.log(1 + (len(self.chunks) - n + 0.5) / (n + 0.5)) for w, n in df.items()}
        path = DATA / "vectors.npy"
        self.vectors = np.load(path).astype(np.float32) if path.exists() else None

    def bm25(self, query):
        terms = [w for w in words(query) if w in self.idf]
        scores = [sum(self.idf[w] * c[w] * (self.k1 + 1) / (c[w] + n) for w in terms if w in c)
                  for c, n in zip(self.counts, self.norm)]
        return sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])

    def dense(self, vector):
        q = np.asarray(vector, dtype=np.float32)
        return np.argsort(-(self.vectors @ (q / np.linalg.norm(q)))).tolist()

    def search(self, query, vector=None, k=6, mode="dense"):
        if vector is None or self.vectors is None:
            mode = "bm25"
        ranks = []
        if mode != "dense":
            ranks.append(self.bm25(query)[:40])
        if mode != "bm25":
            ranks.append(self.dense(vector)[:40])
        score = Counter()
        for ranking in ranks:
            for position, i in enumerate(ranking):
                score[i] += 1 / (60 + position)
        return [self.chunks[i] for i, _ in score.most_common(k)]


@lru_cache(maxsize=1)
def index():
    return Index()
