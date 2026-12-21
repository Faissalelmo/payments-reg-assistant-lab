"""Embed every passage once -> data/vectors.npy (unit vectors, half precision). Safe to re-run: batches are cached."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from regassist.llm import Gemini, load_env  # noqa: E402

load_env()
llm = Gemini(cache=True, attempts=6, timeout=60)
chunks = json.loads((ROOT / "data/chunks.json").read_text(encoding="utf-8"))
texts = [f"{c['article']} {c['title']}\n{c['text']}" for c in chunks]
rows = []
for i in range(0, len(texts), 50):
    rows += llm.embed(texts[i : i + 50], "RETRIEVAL_DOCUMENT")
    print(len(rows), end=" ", flush=True)
m = np.asarray(rows, dtype=np.float32)
np.save(ROOT / "data/vectors.npy", (m / np.linalg.norm(m, axis=1, keepdims=True)).astype(np.float16))
print("saved", m.shape)
