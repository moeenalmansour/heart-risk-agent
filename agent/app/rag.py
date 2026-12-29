"""A small retrieval step (the "R" in RAG).

The knowledge base is the Markdown files in agent/knowledge/. Each "## " section is one chunk.
We score chunks with TF-IDF and cosine similarity. It is simple, has no extra service,
and is fast enough for a few dozen chunks.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
WORD = re.compile(r"[a-z0-9]+|[\u0621-\u064A]+")


@dataclass
class Chunk:
    source: str
    title: str
    text: str


def tokenize(text: str) -> list[str]:
    words = WORD.findall(text.lower())
    # Arabic: drop the article "ال" so "الكوليسترول" matches "كوليسترول"
    return [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in words]


def load_chunks(folder: Path = KNOWLEDGE_DIR) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        for section in re.split(r"\n(?=## )", path.read_text(encoding="utf-8")):
            lines = section.strip().splitlines()
            if lines and lines[0].startswith("## "):
                chunks.append(Chunk(path.name, lines[0][3:].strip(), "\n".join(lines[1:]).strip()))
    return chunks


class Retriever:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        documents = [Counter(tokenize(c.title + " " + c.text)) for c in chunks]
        frequency = Counter(word for doc in documents for word in doc)
        count = len(documents)
        self.idf = {word: math.log((1 + count) / (1 + df)) + 1 for word, df in frequency.items()}
        self.vectors = [self._vector(doc) for doc in documents]

    def _vector(self, counts: Counter) -> dict[str, float]:
        vector = {word: tf * self.idf.get(word, 0.0) for word, tf in counts.items()}
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        return {word: v / norm for word, v in vector.items()}

    def search(self, query: str, top_k: int = 3) -> list[tuple[Chunk, float]]:
        query_vector = self._vector(Counter(tokenize(query)))
        scored = []
        for chunk, vector in zip(self.chunks, self.vectors):
            score = sum(weight * vector.get(word, 0.0) for word, weight in query_vector.items())
            if score > 0:
                scored.append((chunk, round(score, 4)))
        return sorted(scored, key=lambda pair: pair[1], reverse=True)[:top_k]
