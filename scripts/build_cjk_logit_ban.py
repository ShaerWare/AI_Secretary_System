#!/usr/bin/env python3
"""Build the CJK token ban for a local model's tokenizer (byte-level BPE vocab.json).

Qwen answering in Russian now and then drops a Chinese word mid-sentence
(«если хочется关系 разорвать»): 6 of 45 answers in a quality run. The ban is
sent as ``logit_bias`` with every request to llama.cpp/Strata, so the model
cannot emit such a token at all.

A token is banned when its bytes hold a UTF-8 lead byte 0xE3–0xED: those start
only the 3-byte characters U+3000–U+DFFF — CJK punctuation, kana, Han, Hangul.
Cyrillic (0xD0/0xD1), dashes, quotes and «™» (0xE2), emoji (0xF0) and the
emoji variation selector U+FE0F (0xEF) stay allowed.

    python scripts/build_cjk_logit_ban.py ~/llm/packs/<pack>/tokenizer/vocab.json \
        modules/llm/token_bans/qwen4_cjk.txt
"""

import json
import sys
from pathlib import Path


def byte_decoder() -> dict[str, int]:
    """Inverse of GPT-2 bytes_to_unicode."""
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs, strict=True)}


def banned_ids(vocab: dict[str, int]) -> list[int]:
    dec = byte_decoder()
    out = []
    for token, tid in vocab.items():
        try:
            raw = bytes(dec[c] for c in token)
        except KeyError:  # special tokens are not byte-encoded
            continue
        if any(0xE3 <= b <= 0xED for b in raw):
            out.append(tid)
    return sorted(out)


def to_ranges(ids: list[int]) -> list[str]:
    ranges: list[str] = []
    start = prev = ids[0]
    for i in ids[1:]:
        if i == prev + 1:
            prev = i
            continue
        ranges.append(f"{start}-{prev}" if prev > start else str(start))
        start = prev = i
    ranges.append(f"{start}-{prev}" if prev > start else str(start))
    return ranges


def main() -> None:
    vocab_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
    ids = banned_ids(vocab)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# CJK token ban, built by scripts/build_cjk_logit_ban.py from {vocab_path.parent.parent.name}"
        f" ({len(vocab)} tokens, {len(ids)} banned). One id or id range per line.\n"
    )
    out_path.write_text(header + "\n".join(to_ranges(ids)) + "\n", encoding="utf-8")
    print(f"{len(ids)} ids → {out_path}")


if __name__ == "__main__":
    main()
