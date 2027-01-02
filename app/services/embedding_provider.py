"""Local embedding model for the knowledge base: multilingual-e5-small, int8, ONNX Runtime.

Runs inside the process on the CPU: no GPU, no torch, no API key, and customers' documents
never leave the machine. ~120 MB on disk. The files live in ``models/embeddings/`` and are
downloaded once, in the background task that builds the vectors (never on the request path).
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    import numpy as np

logger = logging.getLogger(__name__)

_REPO = Path(__file__).resolve().parents[2]
_HF = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/main"


class E5EmbeddingProvider:
    """Sentence vectors (L2-normalised float32), so a dot product is the cosine similarity."""

    model_name = "multilingual-e5-small-int8"
    dimension = 384
    MAX_TOKENS = 512
    BATCH = 16

    # name → (url, sha256). The checksum pins the model: vectors computed on one machine
    # are only valid on another if both run the same file.
    FILES = {
        "model_quantized.onnx": (
            f"{_HF}/onnx/model_quantized.onnx",
            "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
        ),
        "tokenizer.json": (
            f"{_HF}/tokenizer.json",
            "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        ),
    }

    def __init__(self, model_dir: Path | None = None):
        self.model_dir = model_dir or Path(
            os.environ.get("KB_EMBEDDINGS_DIR")
            or _REPO / "models" / "embeddings" / "multilingual-e5-small"
        )
        self._session = None
        self._tokenizer = None
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        """True if the runtime packages are importable."""
        try:
            import numpy  # noqa: F401
            import onnxruntime  # noqa: F401
            import tokenizers  # noqa: F401
        except ImportError:
            return False
        return True

    @property
    def ready(self) -> bool:
        return self._session is not None

    def prepare(self) -> None:
        """Download missing files and load the model. Blocking: call from a thread."""
        with self._lock:
            if self._session is not None:
                return
            for name, (url, sha256) in self.FILES.items():
                if not (self.model_dir / name).exists():
                    self._download(url, self.model_dir / name, sha256)

            import onnxruntime as ort
            from tokenizers import Tokenizer

            tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
            tokenizer.enable_truncation(self.MAX_TOKENS)
            tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
            options = ort.SessionOptions()
            # Half the cores: the rest keep answering while the knowledge base is being indexed.
            options.intra_op_num_threads = max(1, min(8, (os.cpu_count() or 2) // 2))
            # The arena keeps the peak of the largest batch forever; the server has 4 GB in all.
            options.enable_cpu_mem_arena = False
            session = ort.InferenceSession(
                str(self.model_dir / "model_quantized.onnx"),
                options,
                providers=["CPUExecutionProvider"],
            )
            self._tokenizer, self._session = tokenizer, session
            logger.info("✅ Knowledge embeddings: %s loaded", self.model_name)

    @staticmethod
    def _download(url: str, target: Path, sha256: str) -> None:
        import httpx

        logger.info("Knowledge embeddings: downloading %s", target.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        digest = hashlib.sha256()
        with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as response:
            response.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in response.iter_bytes(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
        if digest.hexdigest() != sha256:
            tmp.unlink()
            raise ValueError(f"{target.name}: checksum mismatch")
        tmp.replace(target)

    def _encode(self, texts: list[str]) -> np.ndarray:
        import numpy as np

        if self._session is None or self._tokenizer is None:
            raise RuntimeError("embedding model is not loaded")
        out = np.zeros((len(texts), self.dimension), np.float32)
        # Similar lengths together: a batch is padded to its longest text.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for start in range(0, len(order), self.BATCH):
            rows = order[start : start + self.BATCH]
            encoded = self._tokenizer.encode_batch([texts[i] for i in rows])
            ids = np.array([e.ids for e in encoded], np.int64)
            mask = np.array([e.attention_mask for e in encoded], np.int64)
            hidden = self._session.run(
                None,
                {
                    "input_ids": ids,
                    "attention_mask": mask,
                    "token_type_ids": np.zeros_like(ids),
                },
            )[0]
            mean = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out[rows] = mean / np.linalg.norm(mean, axis=1, keepdims=True)
        return out

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        return self._encode([f"passage: {t}" for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._encode([f"query: {text}"])[0]
