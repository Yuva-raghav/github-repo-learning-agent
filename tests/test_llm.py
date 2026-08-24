import pytest

from utils.llm import get_llm


def test_raises_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        get_llm()


def test_uses_default_model_when_env_not_set(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    llm = get_llm()
    assert llm.model_name == "gpt-4o-mini"


def test_uses_custom_model_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    llm = get_llm()
    assert llm.model_name == "gpt-4o"


def test_passes_temperature_through(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    llm = get_llm(temperature=0.7)
    assert llm.temperature == 0.7
