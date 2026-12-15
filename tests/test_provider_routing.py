import hashlib
import json
from unittest.mock import Mock

import pytest

from scraper import summarize as s


SOURCE = "[PAGE 1]\nA Resolution authorizing a grant for $125,000.01 to repair roads."
CARD = {"agenda_url": "https://example.test/agenda.pdf"}


def draft():
    return {
        "overview": "Council will consider a road repair grant.",
        "items": [{
            "headline": "Road repair grant",
            "action": "Council will consider a $125,000.01 grant to repair roads.",
            "why_it_matters": "The grant would fund road repairs.",
            "priority": "top", "category": "money", "agenda_item": None,
            "source_page": 1, "key_facts": [], "evidence": SOURCE.splitlines()[1],
        }],
        "routine_items": [],
    }


@pytest.fixture(autouse=True)
def configure(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "private-token")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("ENABLE_OPENAI_FALLBACK", raising=False)
    monkeypatch.setattr(s, "SUMMARIZER_MODEL", s.DEFAULT_MODEL)
    monkeypatch.setattr(s, "_fetch_pdf_url", lambda _: (SOURCE, ""))
    monkeypatch.setattr(s, "_call_openai", Mock(return_value=(draft(), "responses-json-schema")))
    resp = Mock(status_code=200)
    resp.json.return_value = {"success": True, "result": {"response": draft()}}
    monkeypatch.setattr(s.requests, "post", Mock(return_value=resp))


def test_workers_ai_first_then_cache(tmp_path):
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.ok and result.model == s.CF_MODEL and result.attempts == 1
    assert result.method == "workers-ai-json-schema"
    assert s.summarize_meeting(CARD, tmp_path).method == "cache"
    s.requests.post.assert_called_once()
    args, kwargs = s.requests.post.call_args
    assert args[0] == "https://api.cloudflare.com/client/v4/accounts/" + "a"*32 + "/ai/run/" + s.CF_MODEL
    assert kwargs["headers"]["Authorization"] == "Bearer private-token"
    assert kwargs["allow_redirects"] is False
    assert kwargs["json"]["response_format"]["json_schema"] == s.BRIEFING_SCHEMA
    s._call_openai.assert_not_called()


def test_cloudflare_only_works_without_openai(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY")
    s.requests.post.return_value.json.return_value["result"] = {
        "choices": [{"message": {"content": json.dumps(draft())}}]
    }
    assert s.summarize_meeting(CARD, tmp_path).model == s.CF_MODEL


@pytest.mark.parametrize("status", [401, 403, 429])
def test_access_failure_routes_once_to_luna_and_reuses_it(status, tmp_path, capsys):
    s.requests.post.return_value.status_code = status
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.model == "gpt-6-luna" and result.attempts == 2
    assert result.generation_issue is None
    assert s.summarize_meeting(CARD, tmp_path).model == "gpt-6-luna"
    s._call_openai.assert_called_once_with(SOURCE, "gpt-6-luna", "", require_item=False)
    s.requests.post.assert_called_once()
    assert "private-token" not in capsys.readouterr().out


def test_no_paid_fallback_and_no_cache_for_source_extraction(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_OPENAI_FALLBACK", "false")
    s.requests.post.return_value.status_code = 429
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.method == "deterministic-source-extraction"
    assert not list(tmp_path.iterdir())
    s._call_openai.assert_not_called()


def test_quality_failures_route_through_all_tiers(tmp_path):
    bad = draft()
    bad["items"][0]["headline"] = "City Council approved the grant"
    s.requests.post.return_value.json.return_value["result"]["response"] = bad
    s._call_openai.return_value = ({"items": "invalid"}, "responses-json-schema")
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.method == "deterministic-source-extraction"
    assert result.generation_issue == "quality-gate-failed"
    assert result.attempts == 4
    assert s._call_openai.call_args_list[0].args[2] == ""
    assert "approved" not in result.briefing["items"][0]["headline"]


def test_previous_terra_cache_is_revalidated(tmp_path):
    digest = hashlib.sha256(SOURCE.encode()).hexdigest()
    p = s._cache_path(tmp_path, digest, "gpt-6.1-terra")
    p.write_text(json.dumps({"briefing": draft()}), encoding="utf-8")
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.method == "cache" and result.model == "gpt-6.1-terra"
    s.requests.post.assert_not_called()
    s._call_openai.assert_not_called()


def test_provider_errors_never_become_content(tmp_path, capsys):
    s.requests.post.side_effect = RuntimeError("private-token")
    s._call_openai.side_effect = RuntimeError("401 private-token")
    result = s.summarize_meeting(CARD, tmp_path)
    assert result.method == "deterministic-source-extraction"
    assert "private-token" not in repr(result) + capsys.readouterr().out


def test_overview_and_item_amounts_and_proposal_status():
    raw = draft()
    raw["overview"] = "Council approved $999,000."
    result, errors = s._validate_briefing(raw, SOURCE)
    assert errors and "approved" not in result["overview"] and "999" not in result["overview"]
    raw = draft()
    raw["items"][0]["action"] = "Council will consider $125,000.02 for road repairs."
    assert not s._validate_briefing(raw, SOURCE)[0]["items"]
    raw = draft()
    raw["items"][0]["headline"] = "Gas and electric rate increases"
    assert not s._validate_briefing(raw, SOURCE)[0]["items"]
