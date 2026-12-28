"""End-to-end audit pipeline: analyze -> normalize -> enrich -> report."""

from __future__ import annotations

from pathlib import Path

from .analyzer import run_slither
from .models import AuditResult
from .parser import normalize

# Single source of truth for explainer backends: the CLI's --backend choices
# (audit and benchmark) and this module's dispatch both read from it, so a new
# backend is added in exactly one place.
BACKENDS: dict[str, str] = {
    "rule": "offline KB",
    "hf": "zero-shot HF model",
    "llm": "API",
}

BACKEND_HELP = (
    "Explainer backend: " + ", ".join(f"{k} ({v})" for k, v in BACKENDS.items()) + "."
)


def enrich(
    result: AuditResult,
    source_path: str | Path,
    backend: str = "rule",
    *,
    hf_model: str | None = None,
    llm_client=None,
) -> None:
    """Fill explanation/fix/patch on every finding with the chosen backend.

    The one dispatch site for backends — ``audit`` and the benchmark's
    ``enrich_fn`` both call it, so they score exactly the same enrichment.
    Sets ``result.backend`` on success.

    backend (see BACKENDS):
      rule  — deterministic knowledge base (default, offline)
      hf    — rule explanations + HF zero-shot class tagging (downloads model once)
      llm   — OpenAI-compatible explainer (needs LLM_BASE_URL + LLM_API_KEY)
    """
    if backend not in BACKENDS:
        raise ValueError(f"unknown backend: {backend!r} (expected {'|'.join(BACKENDS)})")

    from . import llm_backend, rule_backend  # light imports

    if backend == "rule":
        rule_backend.enrich(result, source_path)
    elif backend == "hf":
        from .hf_enrich import enrich_with_hf

        enrich_with_hf(result, source_path, hf_model=hf_model)
    else:  # llm
        llm_backend.LLMExplainer(client=llm_client).enrich(result, source_path)
    result.backend = backend


def audit(
    source: str | Path,
    backend: str = "rule",
    hf_model: str | None = None,
    llm_client=None,
) -> AuditResult:
    """Run slither, normalize, and enrich with the chosen backend (see BACKENDS)."""
    payload = run_slither(Path(source))
    result = normalize(payload, Path(source))
    enrich(result, Path(source), backend=backend, hf_model=hf_model, llm_client=llm_client)
    return result