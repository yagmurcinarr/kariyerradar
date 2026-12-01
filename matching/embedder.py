"""Metin → vektör dönüşümü (multilingual-e5-small, ONNX Runtime ile).

e5 modelleri iki tür girdiyi ayırt etmek için önek ister:
    - belgeler (ilanlar): "passage: ..."
    - aramalar (CV / sorgu): "query: ..."
Önek unutulursa benzerlik skorları belirgin biçimde kötüleşir.

Neden ONNX Runtime (torch / sentence-transformers değil)?
    Model, Hugging Face'teki resmi ONNX dosyasından aynı ağırlıklarla çalıştırılır; vektörler
    sentence-transformers ile birebir aynıdır (cosine ≈ 1.0). Ama torch kurulmadığı için kurulum
    ~2 GB yerine ~50 MB, bellek kullanımı da yarı yarıya azalır. Bu, ücretsiz bulut
    katmanlarında (Streamlit Cloud) çalışabilmeyi sağlar.

Ağır içe aktarmalar ilk kullanımda yapılır; böylece testler bu paketler olmadan da çalışır.
"""

from functools import cached_property
from typing import Any, Protocol

MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384
MAX_PASSAGE_CHARS = 2000  # model zaten 512 token'da keser; uzun metni baştan kırpıyoruz
MAX_TOKENS = 512
ONNX_MODEL_FILE = "onnx/model.onnx"
ONNX_TOKENIZER_FILE = "onnx/tokenizer.json"


class Embedder(Protocol):
    """Embedding üreten her sınıfın uyması gereken arayüz (testte sahte sürüm kullanılır)."""

    model_name: str

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def build_passage(title: str, company: str | None, description: str | None) -> str:
    """İlanın embed edilecek metni: başlık + firma + açıklama (kırpılmış)."""
    parts = [title.strip(), (company or "").strip(), (description or "").strip()]
    text = "\n".join(p for p in parts if p)
    return text[:MAX_PASSAGE_CHARS]


def mean_pool_normalize(hidden: Any, mask: Any) -> Any:
    """Token vektörlerinin (dolgu hariç) ortalaması, ardından uzunluğu 1'e normalize.

    e5 modellerinin cümle vektörü böyle hesaplanır (sentence-transformers'daki "mean pooling").
    Normalize edilince cosine benzerliği basit bir iç çarpıma dönüşür.
    """
    import numpy as np

    weights = mask[..., None].astype(np.float32)
    summed = (hidden * weights).sum(axis=1)
    counts = np.clip(weights.sum(axis=1), 1e-9, None)
    vectors = summed / counts
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class E5Embedder:
    """multilingual-e5-small; ONNX Runtime ile CPU'da çalışır. Model ilk kullanımda indirilir."""

    def __init__(self, model_name: str = MODEL_NAME, batch_size: int = 32) -> None:
        self.model_name = model_name
        self.batch_size = batch_size

    @cached_property
    def _tokenizer(self):  # noqa: ANN202 - tip, opsiyonel bağımlılıktan geliyor
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(hf_hub_download(self.model_name, ONNX_TOKENIZER_FILE))
        tokenizer.enable_truncation(MAX_TOKENS)
        tokenizer.enable_padding()
        return tokenizer

    @cached_property
    def _session(self):  # noqa: ANN202
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download

        path = hf_hub_download(self.model_name, ONNX_MODEL_FILE)
        return ort.InferenceSession(path, providers=["CPUExecutionProvider"])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            encodings = self._tokenizer.encode_batch(texts[start : start + self.batch_size])
            ids = np.array([e.ids for e in encodings], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
            hidden = self._session.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            vectors.extend(mean_pool_normalize(hidden, mask).tolist())
        return vectors

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"passage: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"query: {text}"])[0]


def to_pgvector(vector: list[float]) -> str:
    """Python listesini pgvector metin biçimine çevirir: [0.1,0.2,...] (ek paket gerekmez)."""
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"
