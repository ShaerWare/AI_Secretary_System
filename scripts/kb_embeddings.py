#!/usr/bin/env python3
"""First fill of the knowledge base vectors on a fast machine instead of a small server.

The server embeds new sections by itself (task ``wiki-embeddings``), but the first fill of tens
of thousands of sections would keep its CPU busy for hours. Vectors are keyed by the text, so:

    server$       python scripts/kb_embeddings.py export /tmp/kb-texts.jsonl
    workstation$  python scripts/kb_embeddings.py build kb-texts.jsonl kb_embeddings.npz
    server$       stop the service, put the file to data/kb_embeddings.npz, start it

``export`` only reads the database; the texts are customers' documents — delete the file after.
"""

import argparse
import json
import os
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.embedding_provider import E5EmbeddingProvider
from app.services.vector_store import VectorStore
from app.services.wiki_rag_service import WikiRAGService


_SHARD = 256
_provider = E5EmbeddingProvider()


def export(db: Path, out: Path) -> None:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rag = WikiRAGService(None)
    rag.set_embedder(_provider)
    collections = con.execute(
        "SELECT id, slug, base_dir FROM knowledge_collections WHERE enabled = 1"
    ).fetchall()
    for cid, slug, base_dir in collections:
        rows = con.execute(
            "SELECT filename FROM knowledge_documents WHERE collection_id = ?", (cid,)
        )
        rag.load_collection(cid, [r[0] for r in rows], Path(base_dir or "wiki-pages"), slug=slug)
    sections = rag.sections_without_vectors()
    out.touch(mode=0o600)
    with out.open("w", encoding="utf-8") as f:
        for s in sections:
            f.write(json.dumps([s.vector_key, s.vector_text], ensure_ascii=False) + "\n")
    print(f"{len(sections)} sections -> {out}")


def _embed(shard: list[list[str]]):
    _provider.prepare()
    return [key for key, _ in shard], _provider.embed_texts([text for _, text in shard])


def build(texts: Path, out: Path, workers: int) -> None:
    _provider.prepare()  # download once, before the workers start
    store = VectorStore(out, _provider.model_name, _provider.dimension)
    store.load()
    with texts.open(encoding="utf-8") as f:
        items = [item for item in map(json.loads, f) if item[0] not in store]
    items.sort(key=lambda item: len(item[1]))
    started, done = time.time(), 0
    # spawn: a forked copy of a loaded ONNX session hangs
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        jobs = [pool.submit(_embed, items[i : i + _SHARD]) for i in range(0, len(items), _SHARD)]
        for n, job in enumerate(as_completed(jobs), 1):
            keys, vectors = job.result()
            store.add(keys, vectors)
            done += len(keys)
            if n % 20 == 0:
                store.save()
                print(f"{done}/{len(items)}, {done / (time.time() - started):.0f}/s", flush=True)
    store.save()
    print(f"{len(store)} vectors -> {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("export")
    p.add_argument("out", type=Path)
    p.add_argument("--db", type=Path, default=Path("data/secretary.db"))
    p = sub.add_parser("build")
    p.add_argument("texts", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 8))
    args = parser.parse_args()
    if args.command == "export":
        export(args.db, args.out)
    else:
        build(args.texts, args.out, args.workers)


if __name__ == "__main__":
    main()
