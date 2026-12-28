"""Pipeline dispatch tests — the single backend seam (offline, no slither run)."""

from pathlib import Path

import pytest

from slither_chat.models import AuditResult
from slither_chat.pipeline import BACKENDS, enrich
from tests.conftest import REPO, load_fixture


def _fixture_result() -> tuple[AuditResult, Path]:
    from slither_chat.parser import normalize

    src = REPO / "examples" / "vault.sol"
    return normalize(load_fixture("slither_vault.json"), src), src


def test_cli_backend_choices_come_from_registry():
    """Both --backend options read the same BACKENDS registry (one place to add)."""
    from slither_chat.cli import cli

    for cmd_name in ("audit", "benchmark"):
        cmd = cli.commands[cmd_name]
        backend_opt = next(p for p in cmd.params if p.name == "backend")
        assert [str(c) for c in backend_opt.type.choices] == list(BACKENDS), cmd_name


def test_enrich_dispatches_to_rule_and_stamps_backend():
    result, src = _fixture_result()
    enrich(result, src, backend="rule")
    assert result.backend == "rule"
    assert result.findings, "fixture must produce findings"
    for f in result.findings:
        assert f.explanation
        assert f.source == "rule"


def test_enrich_llm_dispatch_uses_injected_client():
    class FakeLLMClient:
        configured = True

        def __init__(self):
            self.calls = []

        def chat_json(self, messages):
            self.calls.append(messages)
            return {"explanation": "e", "why_it_matters": "w", "fix": "f"}

    result, src = _fixture_result()
    client = FakeLLMClient()
    enrich(result, src, backend="llm", llm_client=client)
    assert result.backend == "llm"
    assert client.calls, "the injected client must be called for every finding"
    for f in result.findings:
        assert f.source == "llm"


def test_enrich_hf_dispatch_composes_rule_backend(monkeypatch):
    from slither_chat.hf_backend import ZeroShotVulnClassifier

    # Stand in for the model so the dispatch is tested without transformers.
    monkeypatch.setattr(
        ZeroShotVulnClassifier, "classify", lambda self, text: ("reentrancy", 0.9)
    )
    result, src = _fixture_result()
    enrich(result, src, backend="hf")
    assert result.backend == "hf"
    for f in result.findings:
        assert f.explanation, "hf backend must still carry rule explanations"
        assert f.source == "hf"
        assert f.issue_class == "reentrancy"


def test_enrich_rejects_unknown_backend():
    result, src = _fixture_result()
    with pytest.raises(ValueError, match="unknown backend"):
        enrich(result, src, backend="nope")
