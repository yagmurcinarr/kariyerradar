"""Eşleştirmeyi dashboard'un kendi içinde çalıştırır (ayrı API olmadan).

Canlı demoda (Streamlit Cloud) kullanılır: ücretsiz katmanlarda ayrı bir API sunucusu ya
uyuyor ya da ücretli. FastAPI ile aynı iş mantığı (`matching.service.match_cv`) çağrılır;
yani sonuçlar API ile birebir aynıdır. Ayarlarda API_URL verilirse bunun yerine API kullanılır.
"""

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import psycopg
import streamlit as st

# matching/ ve scraper/ paketleri proje kökünde; Streamlit sadece dashboard/ klasörünü ekler
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from queries import get_database_url, get_setting  # noqa: E402

from matching import retriever  # noqa: E402
from matching.cv_parser import extract_text_from_pdf, normalize_text  # noqa: E402
from matching.embedder import E5Embedder  # noqa: E402
from matching.llm_client import DEFAULT_GEMINI_MODEL, GeminiClient, NullLLMClient  # noqa: E402
from matching.retriever import JobMatch  # noqa: E402
from matching.service import match_cv  # noqa: E402

MIN_CV_CHARS = 30


class LocalMatchError(RuntimeError):
    """Kullanıcıya gösterilecek mesajla eşleştirme hatası."""


@st.cache_resource(show_spinner="Yapay zekâ modeli yükleniyor (ilk açılışta ~30 sn)…")
def get_embedder() -> E5Embedder:
    embedder = E5Embedder()
    embedder.embed_query("ısınma")  # modeli indirip belleğe al
    return embedder


@st.cache_resource(show_spinner=False)
def get_llm() -> GeminiClient | NullLLMClient:
    api_key = get_setting("LLM_API_KEY")
    if (get_setting("LLM_PROVIDER") or "gemini").lower() == "gemini" and api_key:
        return GeminiClient(api_key, get_setting("LLM_MODEL") or DEFAULT_GEMINI_MODEL)
    return NullLLMClient()


def _search(
    vector: list[float], text: str, k: int, city: str | None, job_types: Sequence[str] | None
) -> list[JobMatch]:
    url = get_database_url()
    if not url:
        raise LocalMatchError("Veritabanı bağlantısı tanımlı değil.")
    with psycopg.connect(url, connect_timeout=15) as conn:
        return retriever.search(conn, vector, text, k, city, job_types)


def run_local_match(
    *,
    pdf_bytes: bytes | None,
    text: str | None,
    top_k: int,
    city: str | None,
    job_types: Sequence[str],
) -> dict[str, Any]:
    """CV'yi bellekte işler ve API ile aynı biçimde sonuç döner. CV kaydedilmez."""
    try:
        cv_text = extract_text_from_pdf(pdf_bytes) if pdf_bytes else normalize_text(text or "")
    except ValueError as exc:  # CVParseError
        raise LocalMatchError(str(exc)) from exc
    if len(cv_text) < MIN_CV_CHARS:
        raise LocalMatchError("CV metni çok kısa.")

    try:
        result = match_cv(
            cv_text,
            embedder=get_embedder(),
            searcher=_search,
            llm=get_llm(),
            top_k=top_k,
            city=city,
            job_types=list(job_types) or None,
        )
    except psycopg.Error as exc:
        raise LocalMatchError("Veritabanına bağlanılamadı; biraz sonra tekrar deneyin.") from exc
    return result.model_dump()
