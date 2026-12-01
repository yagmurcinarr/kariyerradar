"""CV eşleştirme API'sine istemci. Streamlit'ten bağımsız; birim test edilebilir.

API adresi sırasıyla: Streamlit secrets (API_URL) → ortam değişkeni. İkisi de yoksa API
kullanılmaz; dashboard eşleştirmeyi kendi içinde yapar (bkz. local_matcher.py).
"""

import os
from collections.abc import Sequence
from typing import Any

import httpx

# Ücretsiz barındırılan bir API uzun süre kullanılmazsa uyuyabilir; uyanması ~1 dk sürebilir
TIMEOUT_SECONDS = 90.0


class MatchAPIError(RuntimeError):
    """API'ye ulaşılamadığında veya hata döndüğünde, kullanıcıya gösterilecek mesajla."""


def resolve_api_url(secrets: Any = None) -> str | None:
    """API adresini bulur (sondaki / temizlenir); tanımlı değilse None."""
    url = None
    try:
        if secrets is not None and "API_URL" in secrets:
            url = str(secrets["API_URL"])
    except Exception:  # secrets.toml yoksa Streamlit hata fırlatır; lokalde normal
        url = None
    url = url or os.getenv("API_URL")
    return url.rstrip("/") if url else None


def build_form(
    top_k: int, city: str | None, job_types: Sequence[str]
) -> dict[str, str | list[str]]:
    """Form alanları; job_type liste olarak verilir, httpx onu tekrarlanan alan olarak gönderir."""
    form: dict[str, str | list[str]] = {"top_k": str(top_k)}
    if city:
        form["city"] = city
    if job_types:
        form["job_type"] = list(job_types)
    return form


def match_cv(
    api_url: str,
    *,
    pdf_bytes: bytes | None = None,
    text: str | None = None,
    top_k: int = 10,
    city: str | None = None,
    job_types: Sequence[str] = (),
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """CV'yi API'ye gönderir ve JSON sonucu döner. CV hiçbir yere kaydedilmez."""
    form = build_form(top_k, city, job_types)
    files = {"file": ("cv.pdf", pdf_bytes, "application/pdf")} if pdf_bytes else None
    if not pdf_bytes:
        form["text"] = text or ""

    http = client or httpx.Client(timeout=TIMEOUT_SECONDS)
    try:
        response = http.post(f"{api_url}/match", data=form, files=files)
    except httpx.TimeoutException as exc:
        raise MatchAPIError(
            "Eşleştirme servisi zamanında cevap vermedi. Servis uykudan uyanıyor olabilir; "
            "bir dakika sonra tekrar deneyin."
        ) from exc
    except httpx.HTTPError as exc:
        raise MatchAPIError("Eşleştirme servisine ulaşılamadı.") from exc
    finally:
        if client is None:
            http.close()

    if response.status_code == 422:
        detail = response.json().get("detail")
        message = detail if isinstance(detail, str) else "Gönderilen CV işlenemedi."
        raise MatchAPIError(message)
    if response.status_code >= 400:
        raise MatchAPIError(f"Eşleştirme servisi hata döndürdü (HTTP {response.status_code}).")
    return response.json()
