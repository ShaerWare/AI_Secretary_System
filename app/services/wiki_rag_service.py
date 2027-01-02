"""
Wiki RAG service — retrieves relevant wiki sections for user queries.

Two searches, fused into one order:
1. BM25 Okapi with Russian/English stemming — always available
2. Embeddings of collection sections (app/services/embedding_provider.py) — finds
   «сколько стоит» → «тарифы»; joins in once the background task has built the vectors

Parses wiki-pages/*.md on startup. Returns top-k relevant sections for LLM system
prompt injection.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import snowballstemmer


if TYPE_CHECKING:
    import numpy as np

    from app.services.embedding_provider import E5EmbeddingProvider
    from app.services.vector_search_client import VectorSearchClient
    from app.services.vector_store import VectorStore


logger = logging.getLogger(__name__)

# Stemmers — singleton per language
# snowballstemmer objects keep the word being stemmed in instance state, so one
# shared stemmer used from two threads corrupts both words (AssertionError /
# IndexError deep in slice_from/find_among_b). Collections are indexed in worker
# threads (asyncio.to_thread) while RSS/site-feed reloads run elsewhere: one
# stemmer pair per thread.
_stemmers = threading.local()


def _stemmer(lang: str):
    st = getattr(_stemmers, lang, None)
    if st is None:
        st = snowballstemmer.stemmer(lang)
        setattr(_stemmers, lang, st)
    return st


# BM25 Okapi parameters
BM25_K1 = 1.5  # term frequency saturation
BM25_B = 0.75  # document length normalization
EMBEDDINGS_PATH = Path("data/kb_embeddings.npz")
# Bigger collections stay on word search: an exported shop catalogue (90 000+ sections) would
# take hours of a small server's CPU, and goods are found by the live catalogue search anyway.
EMBEDDINGS_MAX_SECTIONS = int(os.environ.get("KB_EMBEDDINGS_MAX_SECTIONS") or 20000)
SEMANTIC_TOP = 30
# Chosen on 36 questions with known answers (codes, product wiki, stock list), right section in
# the top 5: words 18, meaning 29, fused 29 — and fusion keeps exact names and article numbers.
# e5 cosines are crowded near the top: «рецепт борща» against the Labour Code is 0.82.
SEMANTIC_MIN = 0.83
SEMANTIC_WEIGHT = 3
RRF_K = 10
MIN_SCORE = 0.3  # ignore garbage matches (lowered from 0.5 for better recall)
# Collection sections longer than this are indexed in paragraph chunks: a text
# pasted under someone else's heading (a 6 000-char original under «Key principles»)
# otherwise only ever shows its first 3 000 chars, cut by the search's max_chars.
MAX_SECTION_CHARS = 2000

# Базовые стоп-слова (русские + английские) — фильтруем шум из запросов
STOP_WORDS = frozenset(
    {
        # Russian
        "и",
        "в",
        "на",
        "с",
        "по",
        "для",
        "что",
        "как",
        "это",
        "не",
        "из",
        "к",
        "от",
        "за",
        "до",
        "или",
        "но",
        "а",
        "о",
        "у",
        "же",
        "ли",
        "бы",
        "то",
        "все",
        "так",
        "его",
        "мне",
        "мой",
        "уже",
        "при",
        "про",
        "ещё",
        "еще",
        "нет",
        "да",
        "вот",
        "тут",
        "там",
        "где",
        "кто",
        "чем",
        "вы",
        "мы",
        "он",
        "она",
        "они",
        # English
        "the",
        "is",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "and",
        "or",
        "a",
        "an",
        "it",
        "by",
        "with",
        "as",
        "be",
        "are",
        "was",
        "do",
        "if",
        "no",
        "not",
        "how",
        "what",
        "this",
        "that",
    }
)

# Минимальная длина токена для индексации
MIN_TOKEN_LEN = 2

# Default minimum cosine similarity for Vector Search hits that feed into
# LLM prompts. Baseline diagnostic (docs/rag-quality-baseline-2026-04-19.md)
# showed irish-tax averages 0.71 top-1, while weak collections surface
# 0.40-0.50 junk — injecting that dilutes the prompt. 0.55 is the cutoff
# below which the diagnostic buckets hits as "weak".
DEFAULT_RETRIEVE_MIN_SIMILARITY = 0.55


def _is_cyrillic(word: str) -> bool:
    """Check if word contains Cyrillic characters."""
    return any("\u0400" <= ch <= "\u04ff" for ch in word)


@lru_cache(maxsize=200_000)
def _stem(word: str) -> str:
    """Stem a single word using the appropriate language stemmer.

    The IndexError we used to see inside `find_among_b` on forum/CMS content was
    most likely the cross-thread race above; the fallback stays as a safety net
    (the raw word keeps indexing deterministic instead of crashing the load).
    """
    try:
        return _stemmer("russian" if _is_cyrillic(word) else "english").stemWord(word)
    except (IndexError, AssertionError):
        return word


def _split_line(line: str, limit: int) -> list[str]:
    """Cut a line longer than ``limit`` after a sentence, else at a space, else anywhere."""
    parts = []
    while len(line) > limit:
        cut = max(line.rfind(mark, limit // 2, limit) for mark in (". ", "; ", "? ", "! ")) + 1
        cut = cut or line.rfind(" ", limit // 2, limit) + 1 or limit
        parts.append(line[:cut].rstrip())
        line = line[cut:].lstrip()
    parts.append(line)
    return parts


def _chunk_sections(sections: list[tuple[str, str]], limit: int) -> list[tuple[str, str]]:
    """Split bodies longer than ``limit`` at paragraph (then line) breaks.

    Chunks after the first are titled «<title> (продолжение N)».
    """
    out: list[tuple[str, str]] = []
    for title, body in sections:
        if len(body) <= limit:
            out.append((title, body))
            continue
        pieces: list[str] = []
        for para in re.split(r"\n\s*\n", body):
            if len(para) <= limit:
                pieces.append(para)
                continue
            line_buf = ""
            for line in (part for ln in para.split("\n") for part in _split_line(ln, limit)):
                if line_buf and len(line_buf) + len(line) + 1 > limit:
                    pieces.append(line_buf)
                    line_buf = ""
                line_buf = f"{line_buf}\n{line}" if line_buf else line
            if line_buf:
                pieces.append(line_buf)
        chunks: list[str] = []
        buf = ""
        for piece in pieces:
            if buf and len(buf) + len(piece) + 2 > limit:
                chunks.append(buf)
                buf = ""
            buf = f"{buf}\n\n{piece}" if buf else piece
        if buf:
            chunks.append(buf)
        for n, chunk in enumerate(chunks):
            out.append((title if n == 0 else f"{title} (продолжение {n})", chunk))
    return out


@dataclass
class WikiSection:
    """One indexed section from a wiki page."""

    title: str
    body: str
    source_file: str
    tokens: Counter = field(default_factory=Counter)
    # H1 of the document the section came from (collections only). Indexed with
    # every section, so the steps of «Фейерверк впечатлений (курс «Деньги»)» match «деньги».
    doc_title: str = ""
    _vector_key: str = ""

    @property
    def vector_text(self) -> str:
        """What the embedding model reads for this section."""
        return f"{self.doc_title}. {self.title}\n{self.body}"

    @property
    def vector_key(self) -> str:
        if not self._vector_key:
            self._vector_key = hashlib.md5(self.vector_text.encode()).hexdigest()
        return self._vector_key


@dataclass
class CollectionIndex:
    """Search index of one knowledge collection (or of the whole wiki folder)."""

    collection_id: int
    sections: list[WikiSection]
    doc_freqs: Counter
    avg_dl: float
    total_docs: int
    files_indexed: int
    # Collection slug as stored in Vector Search `group`. When set, the
    # retrieve_multi_async path queries VS under this slug (not str(cid)).
    slug: str = ""
    # Whole documents of the collection: title (first H1, else file stem) → file.
    # Lets the agent open a full algorithm instead of reading it in search snippets.
    documents: dict[str, Path] = field(default_factory=dict)
    # (vector store version, matrix row of each section or -1)
    vector_rows: Optional[tuple[int, "np.ndarray"]] = None


class WikiRAGService:
    """Retrieves relevant wiki sections: BM25 by words, joined by embeddings by meaning."""

    def __init__(self, wiki_dir: Optional[Path] = None):
        self.sections: list[WikiSection] = []
        self.doc_freqs: Counter = Counter()
        self.avg_dl: float = 0.0
        self.total_docs: int = 0
        self._files_indexed: int = 0

        self._wiki_index: Optional[CollectionIndex] = None
        # Per-collection indexes (collection_id → CollectionIndex)
        self._collection_indexes: dict[int, CollectionIndex] = {}

        # Embedding search state
        self._embedder: Optional[E5EmbeddingProvider] = None
        self._vectors: Optional[VectorStore] = None
        # Set once every collection had its chance to load: before that, «no section
        # uses this vector» means nothing.
        self.collections_loaded = False

        # Vector Search microservice client
        self._vector_search_client: Optional[VectorSearchClient] = None

        if wiki_dir and wiki_dir.exists():
            self._load_and_index(wiki_dir)

    def _tokenize(self, text: str) -> list[str]:
        """Unicode-aware tokenization with stemming — works with Cyrillic."""
        tokens = re.findall(r"\w+", text.lower())
        return [_stem(t) for t in tokens if len(t) >= MIN_TOKEN_LEN and t not in STOP_WORDS]

    def _split_md_by_headers(self, content: str) -> list[tuple[str, str]]:
        """Split markdown by ## and ### headers. Returns (header, body) pairs.

        Fallback when the file has no ##/### subheaders: treat the whole body
        as a single section titled by the top-level H1 (`# Title`). Legal
        texts scraped from consultant.ru (НК РФ, etc.) come as one flat H1 +
        paragraphs — without this fallback they'd contribute zero BM25
        sections to the index.
        """
        sections = []
        pattern = r"^(#{2,3})\s+(.+?)$"
        current_header = ""
        current_body: list[str] = []

        for line in content.split("\n"):
            match = re.match(pattern, line)
            if match:
                if current_header and current_body:
                    sections.append((current_header, "\n".join(current_body)))
                current_header = match.group(2).strip()
                current_body = []
            else:
                current_body.append(line)

        if current_header and current_body:
            sections.append((current_header, "\n".join(current_body)))

        if sections:
            return sections

        # No ##/### seen — emit one section from H1 + body.
        h1_match = re.search(r"^#\s+(.+?)$", content, re.MULTILINE)
        title = h1_match.group(1).strip() if h1_match else "(untitled)"
        body = content.strip()
        if body:
            return [(title, body)]
        return []

    def _load_and_index(self, wiki_dir: Path) -> None:
        """Parse all .md files in wiki_dir, build BM25 index."""
        self.sections = []
        self.doc_freqs = Counter()
        total_tokens = 0

        md_files = sorted(wiki_dir.glob("*.md"))
        files_processed = 0

        for md_file in md_files:
            if md_file.name.startswith("_"):
                continue

            try:
                content = md_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Wiki RAG: не удалось прочитать {md_file.name}: {e}")
                continue

            raw_sections = self._split_md_by_headers(content)
            files_processed += 1
            h1 = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
            doc_title = h1.group(1).strip() if h1 else md_file.stem

            for title, body in raw_sections:
                body_stripped = body.strip()
                if len(body_stripped) < 50:
                    continue

                # Токенизируем заголовок + тело (заголовок весомее — 4x boost)
                text = f"{title} {title} {title} {title} {body_stripped}"
                tokens = Counter(self._tokenize(text))

                section = WikiSection(
                    title=title,
                    body=body_stripped,
                    source_file=md_file.stem,
                    tokens=tokens,
                    doc_title=doc_title,
                )
                self.sections.append(section)

                # Обновляем document frequency
                for token in tokens:
                    self.doc_freqs[token] += 1

                total_tokens += sum(tokens.values())

        # BM25 stats
        self.total_docs = len(self.sections)
        self.avg_dl = total_tokens / self.total_docs if self.total_docs > 0 else 1.0

        self._files_indexed = files_processed
        logger.info(
            f"📚 Wiki RAG (BM25): проиндексировано {self.total_docs} секций "
            f"из {files_processed} файлов, "
            f"{len(self.doc_freqs)} уникальных стемов, "
            f"avg_dl={self.avg_dl:.1f}"
        )

    # ---- Collection index methods ----

    def load_collection(
        self,
        collection_id: int,
        filenames: list[str],
        wiki_dir: Path,
        slug: str | None = None,
    ) -> CollectionIndex:
        """Build BM25 index for a specific collection's files.

        Pass ``slug`` to bind this index to its Vector Search group (Vector
        Search stores records under the collection slug, not numeric id).
        When omitted, Vector Search is effectively disabled for this
        collection in retrieve_multi_async.
        """
        sections: list[WikiSection] = []
        doc_freqs: Counter = Counter()
        total_tokens = 0
        files_processed = 0
        documents: dict[str, Path] = {}

        for fname in filenames:
            md_file = wiki_dir / fname
            if not md_file.exists() or md_file.name.startswith("_"):
                continue

            try:
                content = md_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Wiki RAG collection {collection_id}: can't read {fname}: {e}")
                continue

            raw_sections = self._split_md_by_headers(content)
            files_processed += 1
            h1 = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
            doc_title = h1.group(1).strip() if h1 else md_file.stem
            documents[doc_title] = md_file

            for title, body in _chunk_sections(raw_sections, MAX_SECTION_CHARS):
                body_stripped = body.strip()
                if len(body_stripped) < 50:
                    continue

                text = f"{title} {title} {title} {title} {doc_title} {doc_title} {body_stripped}"
                tokens = Counter(self._tokenize(text))

                section = WikiSection(
                    title=title,
                    body=body_stripped,
                    source_file=md_file.stem,
                    tokens=tokens,
                    doc_title=doc_title,
                )
                sections.append(section)

                for token in tokens:
                    doc_freqs[token] += 1
                total_tokens += sum(tokens.values())

        total_docs = len(sections)
        avg_dl = total_tokens / total_docs if total_docs > 0 else 1.0

        idx = CollectionIndex(
            collection_id=collection_id,
            sections=sections,
            doc_freqs=doc_freqs,
            avg_dl=avg_dl,
            total_docs=total_docs,
            files_indexed=files_processed,
            slug=slug or "",
            documents=documents,
        )
        self._collection_indexes[collection_id] = idx

        logger.info(
            f"📚 Wiki RAG collection {collection_id}: "
            f"{total_docs} секций из {files_processed} файлов"
        )
        return idx

    def collection_slug(self, collection_id: int) -> str:
        """Slug of a loaded collection, "" when it is not loaded."""
        idx = self._collection_indexes.get(collection_id)
        return idx.slug if idx else ""

    def unload_collection(self, collection_id: int) -> bool:
        """Remove a collection index from memory."""
        if collection_id in self._collection_indexes:
            del self._collection_indexes[collection_id]
            return True
        return False

    def reload_collection(
        self,
        collection_id: int,
        filenames: list[str],
        wiki_dir: Path,
        slug: str | None = None,
    ) -> CollectionIndex:
        """Re-index a specific collection. See ``load_collection`` for ``slug``."""
        # Preserve previously-bound slug if the caller didn't pass one, so
        # callers that reload without knowing the slug (admin routers) don't
        # accidentally disable Vector Search after startup wired it up.
        if slug is None:
            existing = self._collection_indexes.get(collection_id)
            if existing and existing.slug:
                slug = existing.slug
        self.unload_collection(collection_id)
        return self.load_collection(collection_id, filenames, wiki_dir, slug=slug)

    def _bm25_score_with_index(
        self,
        query_tokens: list[str],
        section: WikiSection,
        doc_freqs: Counter,
        total_docs: int,
        avg_dl: float,
    ) -> float:
        """Compute BM25 Okapi score using a specific index's stats."""
        score = 0.0
        doc_len = sum(section.tokens.values())
        for token in query_tokens:
            if token not in section.tokens:
                continue
            tf = section.tokens[token]
            df = doc_freqs.get(token, 0)
            idf = math.log((total_docs - df + 0.5) / (df + 0.5) + 1.0)
            tf_norm = (tf * (BM25_K1 + 1)) / (
                tf + BM25_K1 * (1 - BM25_B + BM25_B * doc_len / avg_dl)
            )
            score += idf * tf_norm
        return score

    # ---- Embedding methods ----

    def set_embedder(self, embedder: E5EmbeddingProvider, path: Path = EMBEDDINGS_PATH) -> None:
        """Turn semantic search on. Nothing is loaded until ``prepare_embeddings``."""
        from app.services.vector_store import VectorStore

        self._embedder = embedder
        self._vectors = VectorStore(path, embedder.model_name, embedder.dimension)

    def prepare_embeddings(self) -> None:
        """Load the model and the saved vectors. Blocking (may download the model)."""
        if self._embedder is None or self._vectors is None or self._embedder.ready:
            return
        self._vectors.load()
        self._embedder.prepare()

    def _section_id(self, section: WikiSection) -> str:
        """Stable ID for a section (used as cache key)."""
        raw = f"{section.source_file}::{section.title}"
        return hashlib.md5(raw.encode()).hexdigest()

    def _embeddable(self, idx: CollectionIndex) -> bool:
        return len(idx.sections) <= EMBEDDINGS_MAX_SECTIONS

    def sections_without_vectors(self) -> list[WikiSection]:
        """Sections of loaded collections still to be embedded, one per distinct text."""
        if self._vectors is None:
            return []
        missing: dict[str, WikiSection] = {}
        for idx in list(self._collection_indexes.values()):
            if not self._embeddable(idx):
                logger.info(
                    "Knowledge embeddings: collection %s skipped, %d sections (limit %d)",
                    idx.slug or idx.collection_id,
                    len(idx.sections),
                    EMBEDDINGS_MAX_SECTIONS,
                )
                continue
            for section in idx.sections:
                if section.vector_key not in self._vectors:
                    missing[section.vector_key] = section
        return list(missing.values())

    def embed_sections(self, sections: list[WikiSection]) -> None:
        """Compute and keep vectors for ``sections``. Blocking."""
        if self._embedder is None or self._vectors is None or not sections:
            return
        vectors = self._embedder.embed_texts([s.vector_text for s in sections])
        self._vectors.add([s.vector_key for s in sections], vectors)

    def save_embeddings(self) -> None:
        """Write the vectors to disk, without the ones of texts that are gone."""
        if self._vectors is None:
            return
        if self.collections_loaded:
            used = {
                s.vector_key
                for idx in list(self._collection_indexes.values())
                if self._embeddable(idx)
                for s in idx.sections
            }
            # Only when it pays off: a collection being reloaded right now looks unused.
            if len(self._vectors) > 2 * len(used):
                self._vectors.keep_only(used)
        self._vectors.save()

    def reindex_embeddings(self) -> dict:
        """Forget all vectors; the ``wiki-embeddings`` task computes them anew."""
        if self._vectors is None:
            return {"status": "no_provider"}
        self._vectors.clear()
        return {"status": "scheduled"}

    @property
    def embeddings_available(self) -> bool:
        """True if semantic search takes part in answers."""
        return bool(self._embedder and self._embedder.ready and self._vectors)

    def _index(self, collection_id: Optional[int]) -> CollectionIndex:
        """Index of a loaded collection, else of the whole wiki folder."""
        if collection_id is not None and collection_id in self._collection_indexes:
            return self._collection_indexes[collection_id]
        if self._wiki_index is None or self._wiki_index.sections is not self.sections:
            self._wiki_index = CollectionIndex(
                collection_id=0,
                sections=self.sections,
                doc_freqs=self.doc_freqs,
                avg_dl=self.avg_dl,
                total_docs=self.total_docs,
                files_indexed=self._files_indexed,
            )
        return self._wiki_index

    def _semantic_hits(
        self, query: str, indexes: list[CollectionIndex]
    ) -> list[tuple[float, WikiSection, int]]:
        """Sections closest in meaning, best first: (cosine, section, collection id)."""
        if not self.embeddings_available:
            return []
        import numpy as np

        version, row_of, matrix = self._vectors.snapshot()
        try:
            query_vector = self._embedder.embed_query(query)
        except Exception as e:
            logger.warning("Knowledge embeddings: query failed, words only: %s", e)
            return []

        hits: list[tuple[float, WikiSection, int]] = []
        for idx in indexes:
            if not idx.sections or not self._embeddable(idx):
                continue
            cached = idx.vector_rows
            if cached is None or cached[0] != version:
                cached = (version, np.array([row_of.get(s.vector_key, -1) for s in idx.sections]))
                idx.vector_rows = cached
            have = np.flatnonzero(cached[1] >= 0)
            if not len(have):
                continue
            similarity = matrix[cached[1][have]] @ query_vector
            best = np.argsort(-similarity)[:SEMANTIC_TOP]
            hits += [
                (float(similarity[i]), idx.sections[have[i]], idx.collection_id)
                for i in best
                if similarity[i] >= SEMANTIC_MIN
            ]
        hits.sort(key=lambda h: h[0], reverse=True)
        return hits[:SEMANTIC_TOP]

    def _rank(
        self, query: str, indexes: list[CollectionIndex]
    ) -> list[tuple[float, WikiSection, int]]:
        """Matching sections of ``indexes``, best first: (score, section, collection id).

        By words alone the score is BM25. When meaning has something to add, the two
        orders are fused by reciprocal rank — their scores are on different scales.
        """
        words: list[tuple[float, WikiSection, int]] = []
        query_tokens = self._tokenize(query)
        if query_tokens:
            for idx in indexes:
                for section in idx.sections:
                    score = self._bm25_score_with_index(
                        query_tokens, section, idx.doc_freqs, idx.total_docs, idx.avg_dl
                    )
                    if score >= MIN_SCORE:
                        words.append((score, section, idx.collection_id))
        words.sort(key=lambda h: h[0], reverse=True)

        meaning = self._semantic_hits(query, indexes)
        if not meaning:
            return words
        fused: dict[int, list] = {}
        for weight, ranked in ((1, words), (SEMANTIC_WEIGHT, meaning)):
            for rank, (_score, section, cid) in enumerate(ranked):
                entry = fused.setdefault(id(section), [0.0, section, cid])
                entry[0] += weight / (RRF_K + rank)
        return sorted(((s, sec, cid) for s, sec, cid in fused.values()), key=lambda h: -h[0])

    @staticmethod
    def _title_words(text: str) -> set[str]:
        """Comparable words of a title: lower case, ё→е, no emoji or punctuation."""
        text = text.lower().replace("ё", "е")
        return {w for w in re.findall(r"[a-zа-я0-9]+", text) if len(w) > 1}

    def open_document(
        self, title: str, collection_ids: list[int], max_chars: int = 24000
    ) -> tuple[str, bool]:
        """Whole document whose title best matches ``title``, from the given collections.

        Returns (text, found). Without a convincing match, lists the closest titles so
        the model can retry with an exact one. Longer documents are cut at ``max_chars``.
        """
        want = self._title_words(title)
        if not want:
            return "Не указано название документа.", False
        candidates: list[tuple[float, int, str, Path]] = []
        for cid in collection_ids:
            idx = self._collection_indexes.get(cid)
            if not idx:
                continue
            for doc_title, path in idx.documents.items():
                have = self._title_words(doc_title) | self._title_words(path.stem)
                if not have:
                    continue
                score = len(want & have) / len(want)  # how much of the request is in the title
                if title.strip().lower() == doc_title.strip().lower():
                    score += 1.0
                candidates.append((score, len(have - want), doc_title, path))
        if not candidates:
            return "В подключённых базах знаний нет документов.", False
        candidates.sort(key=lambda c: (-c[0], c[1]))
        best_score, _extra, best_title, best_path = candidates[0]
        if best_score < 0.6:
            names = "\n".join(f"- {c[2]}" for c in candidates[:8])
            return (
                f"Документ «{title}» не найден. Похожие названия:\n{names}\n"
                "Вызови снова с точным названием из списка или воспользуйся поиском."
            ), False
        try:
            text = best_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning("open_document: can't read %s: %s", best_path, e)
            return f"Не удалось открыть документ «{best_title}».", False
        if len(text) > max_chars:
            text = (
                text[:max_chars]
                + f"\n\n[…документ обрезан: показаны первые {max_chars} символов из {len(text)}. "
                "Остальное найди поиском по нужному разделу.]"
            )
        others = [c[2] for c in candidates[1:6] if c[0] >= 0.6]
        if others:
            text += "\n\n---\nДругие документы с похожим названием (могут быть другие редакции):\n"
            text += "\n".join(f"- {t}" for t in others)
        return text, True

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        max_chars: int = 2500,
        collection_id: Optional[int] = None,
    ) -> str:
        """
        Find top_k relevant sections for query.

        When collection_id is given and loaded, searches that collection's index.
        Otherwise searches the global index (backward compatible).

        Returns formatted markdown context string, or empty string if no match.
        """
        if not query.strip():
            return ""
        ranked = [
            (score, section)
            for score, section, _ in self._rank(query, [self._index(collection_id)])
        ]
        if not ranked:
            return ""
        if collection_id is not None and collection_id in self._collection_indexes:
            return self._format_hits(ranked, top_k, max_chars)
        top_sections = ranked[:top_k]

        # Format context, respect max_chars
        parts: list[str] = ["[Документация по теме:]"]
        total_chars = len(parts[0])

        for _score, section in top_sections:
            header_line = f"\n\n## {section.title} ({section.source_file})"
            body = section.body
            # Truncate individual section if needed
            available = max_chars - total_chars - len(header_line) - 4
            if available <= 0:
                break
            if len(body) > available:
                body = body[:available] + "..."

            part = f"{header_line}\n{body}"
            parts.append(part)
            total_chars += len(part)

            if total_chars >= max_chars:
                break

        return "".join(parts) if len(parts) > 1 else ""

    def retrieve_multi(
        self,
        query: str,
        collection_ids: list[int],
        top_k: int = 3,
        max_chars: int = 3000,
    ) -> str:
        """Search multiple collections, merge and rank results.

        Returns formatted markdown context string (same format as retrieve()).
        """
        if not collection_ids or not query.strip():
            return ""

        indexes = [
            self._collection_indexes[cid]
            for cid in collection_ids
            if cid in self._collection_indexes
        ]
        ranked = [(score, section) for score, section, _ in self._rank(query, indexes)]
        return self._format_hits(ranked, top_k, max_chars)

    # Sections one search may take from a single document: past that, the next
    # document gets the slot, so a long summary cannot crowd out the algorithm.
    PER_DOC_HITS = 2
    # Best-matching documents listed after the hits, for knowledge_open_document.
    RELATED_DOCS = 6

    def _format_hits(
        self, scored: list[tuple[float, WikiSection]], top_k: int, max_chars: int
    ) -> str:
        """Format ranked collection sections as the «[Документация по теме:]» block.

        At most PER_DOC_HITS sections per document; each hit names its document; the
        block ends with the best-matching documents, so a document whose sections
        did not fit is still visible to the agent.
        """
        if not scored:
            return ""
        ranked = sorted(scored, key=lambda x: x[0], reverse=True)
        picked: list[WikiSection] = []
        taken: Counter = Counter()
        seen: set[str] = set()  # the wiki lives in two collections; show a passage once
        for _score, section in ranked:
            if taken[section.source_file] >= self.PER_DOC_HITS or section.body in seen:
                continue
            seen.add(section.body)
            picked.append(section)
            taken[section.source_file] += 1
            if len(picked) >= top_k:
                break

        parts: list[str] = ["[Документация по теме:]"]
        total_chars = len(parts[0])
        for section in picked:
            where = f"документ «{section.doc_title}»" if section.doc_title else section.source_file
            header_line = f"\n\n## {section.title} ({where})"
            body = section.body
            available = max_chars - total_chars - len(header_line) - 4
            if available <= 0:
                break
            if len(body) > available:
                body = body[:available] + "..."
            part = f"{header_line}\n{body}"
            parts.append(part)
            total_chars += len(part)
            if total_chars >= max_chars:
                break
        if len(parts) == 1:
            return ""

        docs: list[str] = []
        for _score, section in ranked:
            if section.doc_title and section.doc_title not in docs:
                docs.append(section.doc_title)
                if len(docs) >= self.RELATED_DOCS:
                    break
        if docs:
            parts.append("\n\n[Документы по запросу:]\n" + "\n".join(f"- {t}" for t in docs))
        return "".join(parts)

    def reload(self, wiki_dir: Path) -> dict:
        """Re-index wiki from disk."""
        old_count = len(self.sections)
        self._load_and_index(wiki_dir)
        result = {
            "previous_sections": old_count,
            "current_sections": len(self.sections),
            "files_indexed": self._files_indexed,
        }
        return result

    def search(self, query: str, top_k: int = 3, collection_id: Optional[int] = None) -> list[dict]:
        """Structured search results with scores (for API/UI).

        When collection_id is given and loaded, searches that collection's index.
        By words (BM25) and, when the vectors are built, by meaning.
        """
        if not query.strip():
            return []
        engine = "hybrid" if self.embeddings_available else "bm25"
        return [
            {
                "title": section.title,
                "body": section.body[:500],
                "source_file": section.source_file,
                "score": round(score, 4),
                "engine": engine,
            }
            for score, section, _cid in self._rank(query, [self._index(collection_id)])[:top_k]
        ]

    # ---- Vector Search integration ----

    def set_vector_search_client(self, client: VectorSearchClient) -> None:
        """Set the Vector Search microservice client."""
        self._vector_search_client = client

    @property
    def vector_search_available(self) -> bool:
        """True if vector search client is configured."""
        return self._vector_search_client is not None

    def _vs_group_for(self, collection_id: int) -> str:
        """Vector Search `group` for a collection id — slug if known, else str(cid)."""
        idx = self._collection_indexes.get(collection_id)
        if idx and idx.slug:
            return idx.slug
        return str(collection_id)

    async def _vector_search_async(
        self,
        query: str,
        top_k: int,
        collection_slug: str = "default",
        min_similarity: float = DEFAULT_RETRIEVE_MIN_SIMILARITY,
    ) -> list[dict]:
        """Search via Vector Search microservice. Returns results in standard format."""
        if not self._vector_search_client:
            return []

        try:
            results = await self._vector_search_client.search(
                text=query, group=collection_slug, limit=top_k, min_similarity=min_similarity
            )
        except Exception as e:
            logger.warning("Vector Search query failed: %s", e)
            return []

        # Tag each hit with its collection so _merge_results can enforce
        # per-collection slot limits later. `collection_slug` is the int
        # collection_id for per-collection calls (see callers in
        # retrieve_multi_async); fall back to the raw slug for the legacy
        # "default" global group.
        try:
            collection_id: int | None = int(collection_slug)
        except ValueError:
            collection_id = None

        # VS returns flat records: {id, text, doc_id, group, chunk_index,
        # similarity}. Extra upsert-time metadata (title, source_file) is
        # dropped by the microservice today, so reconstruct a human-readable
        # title from the text's first line and use doc_id as source_file
        # (stable across searches and works with the dedup layer).
        output = []
        for r in results:
            text = r.get("text", "") or ""
            first_line = text.split("\n", 1)[0].strip()
            title = first_line[:80] if first_line else "(vector)"
            output.append(
                {
                    "title": title,
                    "body": text[:500],
                    "source_file": r.get("doc_id", ""),
                    "score": r.get("similarity", 0.0),
                    "engine": "vector_search",
                    "collection_id": collection_id,
                    "group": collection_slug,
                }
            )
        return output

    async def search_async(
        self,
        query: str,
        top_k: int = 3,
        collection_id: Optional[int] = None,
        min_similarity: float = DEFAULT_RETRIEVE_MIN_SIMILARITY,
    ) -> list[dict]:
        """Parallel search across all engines: BM25 + embeddings + vector search.

        Returns deduplicated, merged results sorted by best score.
        """
        import asyncio

        # BM25 + embeddings (sync, run in thread)
        local_results = await asyncio.to_thread(self.search, query, top_k, collection_id)

        # Vector Search (async). Use the collection's real slug — VS stores
        # data under slugs, not numeric ids.
        collection_slug = "default"
        if collection_id is not None and collection_id in self._collection_indexes:
            collection_slug = self._vs_group_for(collection_id)

        vs_results = await self._vector_search_async(
            query, top_k, collection_slug, min_similarity=min_similarity
        )

        # Merge and deduplicate
        return self._merge_results(local_results, vs_results, top_k)

    async def retrieve_async(
        self,
        query: str,
        top_k: int = 3,
        max_chars: int = 2500,
        collection_id: Optional[int] = None,
        min_similarity: float = DEFAULT_RETRIEVE_MIN_SIMILARITY,
    ) -> str:
        """Like retrieve() but includes vector search results.

        Returns formatted markdown context string.
        """
        results = await self.search_async(
            query, top_k, collection_id, min_similarity=min_similarity
        )
        if not results:
            return ""

        return self._format_results(results, max_chars)

    async def retrieve_multi_async(
        self,
        query: str,
        collection_ids: list[int],
        top_k: int = 3,
        max_chars: int = 3000,
        min_similarity: float = DEFAULT_RETRIEVE_MIN_SIMILARITY,
    ) -> str:
        """Like retrieve_multi() but includes vector search results."""
        merged = await self.search_multi_async(
            query, collection_ids, top_k, min_similarity=min_similarity
        )
        return self._format_results(merged, max_chars) if merged else ""

    async def search_multi_async(
        self,
        query: str,
        collection_ids: list[int],
        top_k: int = 3,
        min_similarity: float = DEFAULT_RETRIEVE_MIN_SIMILARITY,
    ) -> list[dict]:
        """Structured hits from several collections, all engines, best first.

        Each hit carries ``group`` — the slug of its collection (str(id) if it has none).
        """
        import asyncio

        if not collection_ids or not query.strip():
            return []

        # BM25 multi-collection (sync)
        local_results_raw = await asyncio.to_thread(
            self._retrieve_multi_search, query, collection_ids, top_k
        )

        # Vector Search across all collection slugs (async). VS stores data
        # under the collection slug (see modules/knowledge/tasks.py), so we
        # look up the slug from the loaded index. Falling back to str(cid)
        # preserves back-compat when the index wasn't loaded with a slug —
        # but in practice that fallback returns zero hits for real data.
        vs_tasks = [
            self._vector_search_async(
                query, top_k, self._vs_group_for(cid), min_similarity=min_similarity
            )
            for cid in collection_ids
        ]

        vs_all = await asyncio.gather(*vs_tasks)
        vs_results = [r for batch in vs_all for r in batch]

        return self._merge_results(local_results_raw, vs_results, top_k)

    def _retrieve_multi_search(
        self, query: str, collection_ids: list[int], top_k: int
    ) -> list[dict]:
        """In-process search across multiple collections. Returns structured results."""
        indexes = [
            self._collection_indexes[cid]
            for cid in collection_ids
            if cid in self._collection_indexes
        ]
        engine = "hybrid" if self.embeddings_available else "bm25"
        return [
            {
                "title": section.title,
                "body": section.body[:500],
                "source_file": section.source_file,
                "score": round(score, 4),
                "engine": engine,
                "collection_id": cid,
                "group": self._vs_group_for(cid),
            }
            for score, section, cid in self._rank(query, indexes)[:top_k]
        ]

    @staticmethod
    def _merge_results(local_results: list[dict], vs_results: list[dict], top_k: int) -> list[dict]:
        """Merge results from multiple engines with score normalization,
        three-layer dedup, and per-collection diversity.

        BM25 raw scores sit in the 10–50 range while Vector Search cosine
        similarity is 0–1. Without normalization BM25 always wins the
        global sort, and VS hits get crowded out of the top-k even when
        they're the better semantic match. Normalize each engine to
        [0,1] (divide by the bucket max) and store as ``_score_norm``
        before sorting/dedup. The original ``score`` is preserved for
        observability.

        1. Dedupe by (source_file, title) — keep the higher-scoring version
           (same section found by both BM25 and Vector Search collapses).
        2. Dedupe by body-hash (first 160 normalized chars) — catches the
           byte-identical forum reposts that different source_files wrap.
        3. Diversity-first slot allocation: pick the top hit from each
           collection in descending score order, then fill remaining slots
           globally. Without this the final top-k is dominated by whichever
           collection scored highest, and a multi-collection session still
           sees single-source output.
        """

        def _normalize(bucket: list[dict]) -> None:
            if not bucket:
                return
            peak = max((r.get("score", 0.0) or 0.0) for r in bucket)
            if peak <= 0:
                for r in bucket:
                    r["_score_norm"] = 0.0
                return
            for r in bucket:
                r["_score_norm"] = (r.get("score", 0.0) or 0.0) / peak

        _normalize(local_results)
        _normalize(vs_results)

        # (1) title-based dedup
        by_title: dict[tuple[str, str], dict] = {}
        for r in local_results + vs_results:
            key = (r.get("source_file", ""), r.get("title", ""))
            if key not in by_title or r.get("_score_norm", 0) > by_title[key].get("_score_norm", 0):
                by_title[key] = r

        # (2) body-hash dedup: normalize whitespace/punct, take first 160 chars
        by_body: dict[str, dict] = {}
        for r in by_title.values():
            body = r.get("body", "") or ""
            norm = re.sub(r"\s+", " ", body.lower()).strip()[:160]
            if not norm:
                # keep untouched; can't hash empty bodies
                by_body[r.get("source_file", "") + "::" + r.get("title", "")] = r
                continue
            if norm not in by_body or r.get("_score_norm", 0) > by_body[norm].get("_score_norm", 0):
                by_body[norm] = r

        all_hits = sorted(by_body.values(), key=lambda x: x.get("_score_norm", 0), reverse=True)
        if not all_hits or top_k <= 0:
            return all_hits[:top_k]

        # (3) diversity-first: pick best hit from each collection first, then
        # fill remaining slots by global score. Collections without a
        # `collection_id` (e.g. legacy "default" group) group under None and
        # are treated as a single bucket so they don't flood the output.
        by_collection: dict[object, list[dict]] = {}
        for r in all_hits:
            cid = r.get("collection_id")
            by_collection.setdefault(cid, []).append(r)

        picked: list[dict] = []
        picked_ids: set[int] = set()

        # Round 1 — one hit per collection, ordered by the collection's best score
        cols_sorted = sorted(
            by_collection.items(),
            key=lambda kv: kv[1][0].get("_score_norm", 0),
            reverse=True,
        )
        for _cid, bucket in cols_sorted:
            if len(picked) >= top_k:
                break
            top_hit = bucket[0]
            picked.append(top_hit)
            picked_ids.add(id(top_hit))

        # Round 2 — fill remaining slots globally by score, skipping already picked
        for r in all_hits:
            if len(picked) >= top_k:
                break
            if id(r) in picked_ids:
                continue
            picked.append(r)
            picked_ids.add(id(r))

        return picked[:top_k]

    @staticmethod
    def _format_results(results: list[dict], max_chars: int) -> str:
        """Format search results into markdown context string."""
        parts: list[str] = ["[Документация по теме:]"]
        total_chars = len(parts[0])

        for r in results:
            header_line = f"\n\n## {r['title']} ({r['source_file']})"
            body = r.get("body", "")
            available = max_chars - total_chars - len(header_line) - 4
            if available <= 0:
                break
            if len(body) > available:
                body = body[:available] + "..."

            part = f"{header_line}\n{body}"
            parts.append(part)
            total_chars += len(part)

            if total_chars >= max_chars:
                break

        return "".join(parts) if len(parts) > 1 else ""

    def list_source_files(self) -> list[str]:
        """List unique source files in the index."""
        return sorted({s.source_file for s in self.sections})

    @property
    def stats(self) -> dict:
        """Index statistics."""
        embedding_engine = self._embedder.model_name if self._embedder else None

        collection_stats = {}
        for cid, cidx in self._collection_indexes.items():
            collection_stats[str(cid)] = {
                "sections_indexed": cidx.total_docs,
                "files_indexed": cidx.files_indexed,
                "unique_tokens": len(cidx.doc_freqs),
            }

        engine_parts = []
        if self.embeddings_available:
            engine_parts.append("embeddings")
        engine_parts.append("bm25")
        if self._vector_search_client:
            engine_parts.append("vector_search")

        return {
            "engine": "+".join(engine_parts),
            "embedding_engine": embedding_engine,
            "embedding_sections": len(self._vectors) if self._vectors is not None else 0,
            "vector_search_available": self._vector_search_client is not None,
            "vector_search_url": (
                self._vector_search_client.base_url if self._vector_search_client else None
            ),
            "sections_indexed": len(self.sections),
            "files_indexed": self._files_indexed,
            "unique_tokens": len(self.doc_freqs),
            "avg_doc_length": round(self.avg_dl, 1),
            "available": len(self.sections) > 0,
            "collections": collection_stats,
        }
