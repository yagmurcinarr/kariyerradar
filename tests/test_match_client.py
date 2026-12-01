"""Dashboard'un API istemcisi testleri (ağ yok: httpx.MockTransport)."""

from urllib.parse import parse_qs

import httpx
import pytest

from dashboard.match_client import MatchAPIError, build_form, match_cv, resolve_api_url


def client_returning(status: int, body: dict, seen: list | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_resolve_api_url_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("API_URL", raising=False)
    assert resolve_api_url(None) is None  # tanımlı değil → dashboard kendi içinde eşleştirir
    monkeypatch.setenv("API_URL", "https://env.example/")
    assert resolve_api_url({}) == "https://env.example"
    assert resolve_api_url({"API_URL": "https://secret.example"}) == "https://secret.example"


def test_build_form_repeats_job_type() -> None:
    assert build_form(5, None, ["staj", "junior"]) == {"top_k": "5", "job_type": ["staj", "junior"]}
    assert build_form(5, "İzmir", []) == {"top_k": "5", "city": "İzmir"}


def test_match_cv_sends_text_and_returns_json() -> None:
    seen: list[httpx.Request] = []
    body = {"cv_skills": ["SQL"], "matches": [], "llm_used": False, "elapsed_ms": 5}
    result = match_cv(
        "https://api.test", text="SQL biliyorum", client=client_returning(200, body, seen)
    )
    assert result == body
    assert str(seen[0].url) == "https://api.test/match"
    assert parse_qs(seen[0].content.decode())["text"] == ["SQL biliyorum"]


def test_match_cv_shows_api_validation_message() -> None:
    client = client_returning(422, {"detail": "CV metni çok kısa."})
    with pytest.raises(MatchAPIError, match="çok kısa"):
        match_cv("https://api.test", text="kısa", client=client)


def test_match_cv_wraps_connection_errors() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("bağlantı yok")

    client = httpx.Client(transport=httpx.MockTransport(fail))
    with pytest.raises(MatchAPIError, match="ulaşılamadı"):
        match_cv("https://api.test", pdf_bytes=b"%PDF", client=client)
