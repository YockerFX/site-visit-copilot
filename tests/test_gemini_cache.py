import json
import logging
import os
from types import SimpleNamespace

from app.clients import gemini


def test_cache_is_encrypted_and_roundtrips(tmp_path, monkeypatch):
    monkeypatch.delenv("CACHE_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")
    path = gemini.CACHE / "x.bin"
    gemini._cache_write(path, {"quote": "Frau Muster, Lindenweg 7"})
    assert b"Muster" not in path.read_bytes()
    if os.name != "nt":
        assert gemini.CACHE.stat().st_mode & 0o077 == 0
        assert path.stat().st_mode & 0o077 == 0
    assert gemini._cache_read(path) == {"quote": "Frau Muster, Lindenweg 7"}


def test_cache_prefers_cache_key_over_gemini_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini, "CACHE", tmp_path)
    monkeypatch.setenv("CACHE_KEY", "dedicated-cache-key")
    monkeypatch.setenv("GEMINI_API_KEY", "api-key-a")
    path = tmp_path / "k.json"
    gemini._cache_write(path, {"ok": True})
    # Rotating GEMINI_API_KEY does not invalidate cache when CACHE_KEY is set.
    monkeypatch.setenv("GEMINI_API_KEY", "api-key-b")
    assert gemini._cache_read(path) == {"ok": True}
    # Rotating CACHE_KEY invalidates the cache.
    monkeypatch.setenv("CACHE_KEY", "other-cache-key")
    assert gemini._cache_read(path) is None


def test_cache_with_other_key_is_a_miss(tmp_path, monkeypatch):
    monkeypatch.delenv("CACHE_KEY", raising=False)
    monkeypatch.setattr(gemini, "CACHE", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "key-a")
    gemini._cache_write(tmp_path / "y.bin", {"a": 1})
    monkeypatch.setenv("GEMINI_API_KEY", "key-b")
    assert gemini._cache_read(tmp_path / "y.bin") is None


def test_legacy_plaintext_cache_entry_is_ignored_as_miss(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_KEY", "test-cache-key")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")
    gemini.CACHE.mkdir(parents=True, exist_ok=True)
    path = gemini.CACHE / "legacy.json"
    path.write_text(json.dumps({"quote": "legacy plaintext"}), encoding="utf-8")
    assert gemini._cache_read(path) is None


def test_generate_json_encrypts_cache_and_hashes_log_preview(tmp_path, monkeypatch, caplog):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CACHE_KEY", "test-cache-key")

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            return SimpleNamespace(text=json.dumps({"note": "Secret Homeowner Name"}))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))
    prompt_text = "Extract facts for Frau Muster at Lindenweg 7"
    with caplog.at_level(logging.INFO, logger="gemini"):
        out = gemini.generate_json("gemini-3.8-flash", prompt_text)

    assert out == {"note": "Secret Homeowner Name"}
    files = list(cache_dir.glob("*.json"))
    assert len(files) == 1
    raw = files[0].read_bytes()
    assert b"Secret Homeowner Name" not in raw
    if os.name != "nt":
        assert cache_dir.stat().st_mode & 0o077 == 0
        assert files[0].stat().st_mode & 0o077 == 0
    assert "Muster" not in caplog.text
    assert "Lindenweg" not in caplog.text
    assert "prompt_sha256=" in caplog.text


def test_generate_json_does_not_cache_non_object_json(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CACHE_KEY", "test-cache-key")

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            return SimpleNamespace(text=json.dumps(["not", "an", "object"]))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))
    out = gemini.generate_json("gemini-3.8-flash", "Return list")
    assert out == ["not", "an", "object"]
    assert not cache_dir.exists() or list(cache_dir.glob("*.json")) == []


def test_decide_does_not_cache_empty_answers_and_hashes_log_preview(tmp_path, monkeypatch, caplog):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CACHE_KEY", "test-cache-key")

    class FakeDecisions:
        def create(self, *, model, input, questions):
            return SimpleNamespace(answers={}, usage={"total_input_tokens": 10})

    monkeypatch.setattr(
        gemini,
        "_get_decisions_client",
        lambda: SimpleNamespace(decisions=FakeDecisions()),
    )
    questions = {"q1": {"type": "noul", "instructions": "Check?"}}
    with caplog.at_level(logging.INFO, logger="gemini"):
        res = gemini.decide("Private homeowner statement: Frau Muster", questions)

    assert res["answers"] == {}
    assert not cache_dir.exists() or list(cache_dir.glob("*.json")) == []
    assert "Muster" not in caplog.text
    assert "sha256=" in caplog.text


def test_generate_json_encrypts_cache_and_redacts_prompt_logs(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            return SimpleNamespace(text=json.dumps({"owner": "Frau Muster, Lindenweg 7"}))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    with caplog.at_level("INFO", logger="gemini"):
        res = gemini.generate_json("gemini-3.8-flash", "Transcript: Frau Muster, Lindenweg 7")

    assert res == {"owner": "Frau Muster, Lindenweg 7"}
    files = list((tmp_path / "cache").glob("*.json"))
    assert len(files) == 1
    assert b"Muster" not in files[0].read_bytes()
    if os.name != "nt":
        assert files[0].stat().st_mode & 0o077 == 0
    assert all("Muster" not in rec.getMessage() for rec in caplog.records)
    assert all("Lindenweg" not in rec.getMessage() for rec in caplog.records)


def test_decide_encrypts_cache_and_redacts_input_logs(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    class FakeDecisions:
        def create(self, *, model, input, questions):
            return SimpleNamespace(
                answers={"q1": {"type": "noul", "noul": 0.9, "confidence": 0.9}},
                usage={"total_input_tokens": 12, "total_output_tokens": 0, "total_tokens": 12},
            )

    monkeypatch.setattr(
        gemini,
        "_get_decisions_client",
        lambda: SimpleNamespace(decisions=FakeDecisions()),
    )

    with caplog.at_level("INFO", logger="gemini"):
        gemini.decide(
            "Confidential homeowner note: Frau Muster, Lindenweg 7",
            {"q1": {"type": "noul", "instructions": "Check cabinet?"}},
        )

    files = list((tmp_path / "cache").glob("decide_*.json"))
    assert len(files) == 1
    assert b"noul" not in files[0].read_bytes()
    if os.name != "nt":
        assert files[0].stat().st_mode & 0o077 == 0
    assert all("Muster" not in rec.getMessage() for rec in caplog.records)
    assert all("Lindenweg" not in rec.getMessage() for rec in caplog.records)
