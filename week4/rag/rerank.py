"""Local MiniLM reranking shared by /ask and the offline benchmark."""

from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from threading import Lock

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
MODEL_SHA256 = "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a"
TOKENIZER_SHA256 = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"
CANDIDATES = 10
CPU_THREADS = 4
MAX_LENGTH = 512
DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[1] / "runs" / "offline-minilm-l6-233902d"
_load_lock = Lock()


class RerankError(RuntimeError):
    """The local reranker could not be configured or produce usable scores."""


class MiniLMRanker:
    def __init__(self, model_dir: Path):
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            model_path = model_dir / "model.onnx"
            tokenizer_path = model_dir / "tokenizer.json"
            for path, expected in ((model_path, MODEL_SHA256), (tokenizer_path, TOKENIZER_SHA256)):
                with path.open("rb") as stream:
                    if file_digest(stream, "sha256").hexdigest() != expected:
                        raise RerankError(f"Unexpected checksum for {path.name}.")
            self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
            self.tokenizer.enable_truncation(max_length=MAX_LENGTH)
            self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("[PAD]"), pad_token="[PAD]")
            options = ort.SessionOptions()
            options.intra_op_num_threads = CPU_THREADS
            self.session = ort.InferenceSession(str(model_path), sess_options=options,
                                                providers=["CPUExecutionProvider"])
        except RerankError:
            raise
        except Exception as error:
            raise RerankError("Could not load the local MiniLM runtime and model files.") from error

    def rank(self, question: str, passages: list[str]) -> tuple[list[int], list[float], int]:
        """Return ranked candidate indices, raw logits in input order, and truncation count."""
        if not passages:
            return [], [], 0
        try:
            import numpy as np

            batch = self.tokenizer.encode_batch([(question, passage) for passage in passages])
            inputs = {
                "input_ids": np.asarray([pair.ids for pair in batch], dtype=np.int64),
                "attention_mask": np.asarray([pair.attention_mask for pair in batch], dtype=np.int64),
                "token_type_ids": np.asarray([pair.type_ids for pair in batch], dtype=np.int64),
            }
            scores = self.session.run(["logits"], inputs)[0].reshape(-1)
        except Exception as error:
            raise RerankError("Could not score the candidate passages.") from error
        if len(scores) != len(passages) or not np.isfinite(scores).all():
            raise RerankError("Expected one finite score per candidate.")
        # Stable sort keeps the incoming candidate rank as the tie-breaker.
        order = sorted(range(len(passages)), key=lambda i: -scores[i])
        return order, scores.tolist(), sum(bool(pair.overflowing) for pair in batch)


@lru_cache(maxsize=1)
def _load(model_dir: Path) -> MiniLMRanker:
    return MiniLMRanker(model_dir)


def load_reranker(model_dir: str | None = None) -> MiniLMRanker:
    """Load once per configured path and process, even for concurrent first requests."""
    path = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    with _load_lock:
        return _load(path.resolve())
