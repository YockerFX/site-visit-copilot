import json
import os
from types import SimpleNamespace

from app.clients import gemini


def test_cache_is_encrypted_and_roundtrips(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")
    path = gemini.CACHE / "x.bin"
    gemini._cache_write(path, {"quote": "Frau Muster, Lindenweg 7"})
    assert b"Muster" not in path.read_bytes()
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0
    assert gemini._cache_read(path) == {"quote": "Frau Muster, Lindenweg 7"}


def test_cache_with_other_key_is_a_miss(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini, "CACHE", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "key-a")
    gemini._cache_write(tmp_path / "y.bin", {"a": 1})
    monkeypatch.setenv("GEMINI_API_KEY", "key-b")
    assert gemini._cache_read(tmp_path / "y.bin") is None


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
