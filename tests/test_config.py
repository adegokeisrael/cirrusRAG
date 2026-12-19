from cirrus.config import load_settings


def test_env_interpolation_and_extends(tmp_path, monkeypatch):
    base = tmp_path / "base.yaml"
    base.write_text("llm:\n  provider: extractive\n  model: ${MY_MODEL:-fallback}\nretrieval:\n  top_k: 5\n")
    child = tmp_path / "child.yaml"
    child.write_text("extends: base.yaml\nretrieval:\n  top_k: 11\n")
    monkeypatch.setenv("MY_MODEL", "from-env")
    s = load_settings(child)
    assert s.llm.model == "from-env"
    assert s.retrieval.top_k == 11


def test_overrides_are_deep_merged(settings):
    s2 = settings.with_overrides({"modules": {"temporal": False}})
    assert s2.modules.temporal is False and s2.modules.conflict is True
