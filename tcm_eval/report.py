# -*- coding: utf-8 -*-
"""Markdown reports: single-run summary, baseline-vs-candidate gate, and the
item manifest used for versioning and cross-benchmark leakage checks.

The gate changed direction in v0.3, and that is the most important thing in
this file. v0.1 asked "can we prove the candidate got worse?" and passed when
it could not. On a 48-item slice spread over 17 tasks the answer is always no,
so the gate passed everything — it was decoration. The question is now the one
a release actually needs answered: **has the candidate shown it is not worse?**

    PASS          lower bound of the paired interval  >  -delta
    FAIL          upper bound                         <  -delta
    INCONCLUSIVE  the interval straddles -delta

INCONCLUSIVE blocks. A slice too small to tell is not a passing slice, and the
report says how many items it would have taken.

Error rows are excluded from every mean — a 429 is not a wrong answer — but
they are not free either. A candidate that times out on the hardest items and
is then measured on the easy ones that survived would look non-inferior for
the wrong reason. So the gate also goes INCONCLUSIVE when the candidate lost
more than `MAX_ERROR_RATE` of its items to errors (`candidate_error_rate`), or
when the items it lost were ones the baseline scored markedly lower on than
the rest (`asymmetric_errors`) — the survivorship signature.

Per-task rows are diagnostics, not verdicts: they point at where to look, are
corrected for multiplicity with Benjamini-Hochberg at q=0.10, and never decide
the exit code on their own.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import __version__
from . import stats as _stats
from .datasets import Item
from .degeneration import is_answer_loop
from .safety import CAVEAT as SAFETY_CAVEAT
from .stats import (benjamini_hochberg, bootstrap_asl, cluster_bootstrap_delta, cluster_mean_ci,
                    clustered_mcnemar, icc_and_design_effect, icc_estimate, mcnemar,
                    noninferiority, paired_n_for_noninferiority, pass_probability_if_equal,
                    wilson)

#: Version of verdict.json (SPEC.md §4, tcm_eval/schemas/verdict-1.0.json) and
#: the run-document major this build can compare (SPEC.md §5, §9).
VERDICT_SCHEMA_VERSION = "1.0"
RUN_SCHEMA_MAJOR = 1

#: One-sided α of the gate; the interval is two-sided at 1 − 2α (91%). See
#: `stats.GATE_ALPHA` for why it is 0.045 and not 0.05.
ALPHA = _stats.GATE_ALPHA

#: SPEC.md §8.2, verbatim. Printed under every compare headline and stored in
#: verdict.json. The legal wording is a draft pending counsel.
SCOPE_STATEMENT = (
    "本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。"
    "**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方"
    "（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。"
    "题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。"
    " / This verdict is based on automatic scoring of licensing-examination questions. It does not "
    "assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, "
    "and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical "
    "safety.** In China the evaluated model may not replace a physician or generate prescriptions "
    "automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); "
    "this gate does not assess that. The item banks are public exam questions with a high "
    "contamination risk; this tool shows relative non-regression only, not clinical correctness.")

#: SPEC.md §10: the footnote every compare report ends with.
CITATION_FOOTNOTE = (
    "benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); "
    "TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)\n"
    "harness: tcm-eval {harness} (verdict schema {schema})")

#: SPEC.md §8.1 fields that compare can find missing (the rest it always writes).
#: Key → what is missing, as written into `report_fields_missing`.
COMPLETENESS_KEYS = ("margin_rationale", "provider_snapshot", "rules_of_engagement",
                     "items_manifest_hash", "contamination", "selfcheck_noise_floor",
                     "margin_above_noise_floor", "tos_versions")

#: Default non-inferiority margin for the overall score. 0.03 is roughly the
#: smallest change worth acting on; 0.05 (the v0.1 threshold) is about 2.4
#: questions out of 48, which is inside the noise on any slice this size.
DEFAULT_DELTA = 0.03

#: Per-task margin. Looser than overall because task slices are much smaller.
TASK_DELTA = 0.05

#: False-discovery rate for the per-task diagnostics.
FDR_Q = 0.10

#: Below this many items a single-run report marks a task underpowered.
MIN_N_TASK = 20

#: Share of a run's items that may be error rows before the comparison is
#: declared unable to tell. 2% of 800 is 16 items; past that the rows that did
#: score are no longer a sample of the slice that was asked.
MAX_ERROR_RATE = 0.02

#: The asymmetry check is a heuristic signal, not a test: a one-sided z on
#: the baseline's scores for the items the candidate lost, treating items as
#: independent, plus a floor on the effect size so that a large n cannot turn
#: a two-point difference into a verdict. Both must hold.
ASYMMETRY_Z = 1.645
ASYMMETRY_GAP = 0.10

#: A difference in truncation rate between the two runs above this is called
#: out: it means max_tokens (or the model's verbosity) changed, and the score
#: delta is partly a configuration effect.
TRUNCATION_GAP = 0.05

#: Provider settings that shape every answer. When they differ between the two
#: runs the Δ is partly the setting, so they are named at the top of the report
#: rather than left for a reader to dig out of two provider_snapshots. (A
#: truncation gap is the symptom; this is the cause, when it is recorded.)
PARITY_FIELDS = ("max_tokens", "temperature", "timeout")


class ReportError(ValueError):
    """A result file that cannot be compared (missing keys, not JSON)."""


class SchemaError(ReportError):
    """A run document of a schema major this build cannot compare (SPEC §5)."""


#: Keys a 1.x run document must carry (run-1.0.json `required`). Checked by
#: hand so that the runtime keeps no jsonschema dependency; the JSON Schema is
#: the reference.
RUN_REQUIRED = ("schema_version", "run_id", "provider", "model", "scorer_version", "summary", "rows")


def check_run_schema(d: dict, label: str) -> list[str]:
    """Validate a run document's schema version before comparing it.

    Different major → `SchemaError` (the CLI exits 3). No `schema_version` →
    legacy (pre-1.0) file: compared, with a warning. Different minor → compared,
    with a warning. Returns the warnings."""
    sv = d.get("schema_version")
    if sv is None:
        return [f"{label} is a legacy run file (no `schema_version`, written before 1.0): "
                f"compared as-is; re-run it to get the provenance fields"]
    s = str(sv)
    major, _, minor = s.partition(".")
    if not major.isdigit() or int(major) != RUN_SCHEMA_MAJOR:
        raise SchemaError(f"{label}: run schema {s} is not comparable with this build "
                          f"(expects {RUN_SCHEMA_MAJOR}.x); see SPEC.md §9")
    missing = [k for k in RUN_REQUIRED if k not in d]
    if missing:
        raise SchemaError(f"{label}: run schema {s} but required keys missing: {', '.join(missing)}")
    from .runner import RUN_SCHEMA_VERSION
    if s != RUN_SCHEMA_VERSION:
        return [f"{label} was written with run schema {s}, this build writes "
                f"{RUN_SCHEMA_VERSION}: comparable (same major), fields may differ"]
    return []


def _load(p: Path) -> dict:
    p = Path(p)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ReportError(f"{p}: not a readable JSON result file ({e})") from e
    if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
        raise ReportError(f"{p}: not a run result (no `rows` list)")
    for k in ("run_id", "provider", "model"):
        d.setdefault(k, "?")
    return d


def _rows_ok(d: dict) -> list[dict]:
    return [r for r in d["rows"] if not r.get("error")]


def _loss_counts(rs: list[dict]) -> dict[str, int]:
    """Where a task's points went: format failures, truncations, answer loops,
    zeros. Printed per task, because the three losses have three different
    remedies (prompt, budget, nothing — a cycle is the model's) and a task
    mean alone cannot tell them apart. BianCang's 0.120 on TCM_FRD read as
    "does not know the formula"; 23 of its 63 zeros were cycles."""
    return {"fmt": sum(1 for r in rs if r.get("format_failure")),
            "trunc": sum(1 for r in rs if r.get("truncated")),
            "loop": sum(1 for r in rs if is_answer_loop(r)),
            "zero": sum(1 for r in rs if (r.get("score") or 0.0) == 0.0)}


def _loss_cell(c: dict[str, int]) -> str:
    return f"fmt {c['fmt']} · trunc {c['trunc']} · loop {c['loop']} · zero {c['zero']}"


def _interval(values: list[float], clusters: list[str]) -> tuple[float, float]:
    """A 95% interval that behaves at the edges *and* respects clustering.

    The cluster-robust sandwich collapses to zero width when every item scored
    the same — six correct answers out of six would print 1.00–1.00, which
    claims certainty a six-item sample cannot have. Wilson handles that corner
    correctly but assumes independence. So binary scores use Wilson evaluated at
    the **effective** sample size, which is both edge-safe and cluster-aware;
    partial-credit scores keep the cluster-robust t interval, where the
    degenerate case does not arise in practice.
    """
    n = len(values)
    if n == 0:
        return (0.0, 1.0)
    if all(v in (0.0, 1.0) for v in values):
        _, _, n_eff = icc_and_design_effect(values, clusters)
        n_eff = max(1.0, n_eff)
        return wilson(sum(values) / n * n_eff, int(round(n_eff)))
    _, lo, hi = cluster_mean_ci(values, clusters)
    return (lo, hi)


def _icc_line(values: list[float], clusters: list[str]) -> tuple[float, float, float, str]:
    """(rho, deff, n_eff, note) where note explains a clipped negative ICC."""
    rho, deff, n_eff = icc_and_design_effect(values, clusters)
    raw = icc_estimate(values, clusters)
    note = f" (negative estimate {raw:.2f}, reported as 0)" if raw < -1e-9 else ""
    return rho, deff, n_eff, note


def run_markdown(p: Path) -> str:
    d = _load(p)
    s = d["summary"]
    ok = _rows_ok(d)
    clusters = [r.get("cluster") or r["id"] for r in ok]
    values = [r["score"] for r in ok]
    rho, deff, n_eff, icc_note = _icc_line(values, clusters)

    loop_rate = s.get("loop_rate")
    if loop_rate is None:                      # a run summarised before the flag
        loop_rate = (sum(1 for r in ok if is_answer_loop(r)) / len(ok)) if ok else 0.0

    head = [f"# {d['run_id']}  ·  {d['provider']}:{d['model']}", f"{d.get('label','')}  ",
            f"scored **{s['n']}** · overall **{s['overall']:.3f}** · "
            f"format failures {s.get('format_failure_rate', 0):.1%} · "
            f"critical errors {s.get('critical_error_rate', 0):.1%} · "
            f"truncated {s.get('truncated_rate', 0):.1%} · "
            f"loops {loop_rate:.1%} · "
            f"provider errors {s.get('errors', 0)} · cache hits {d.get('cache_hits', 0)}"]
    head.append(_critical_line(s))
    head.append(_open_line(d, s))
    if d.get("aborted"):
        head.append(f"**⚠ this run was aborted: {d.get('abort_reason')}** — "
                    f"{s['n']} of {d.get('n_requested', '?')} items scored")
    if s.get("errors_by_kind"):
        head.append("errors by kind: " + ", ".join(f"{k} {v}" for k, v in sorted(s["errors_by_kind"].items())))
    if d.get("served_models"):
        head.append(f"served model(s): `{'`, `'.join(d['served_models'])}` · "
                    f"scorer `{d.get('scorer_version', '?')}` · forcing `{d.get('forcing', 'off')}`")
    elif d.get("served_model_reported") is False:
        head.append("served model: *not reported by the endpoint* — alias drift cannot be detected "
                    f"on this run · scorer `{d.get('scorer_version', '?')}`")
    variant = d.get("prompt_variant") or "zero"
    if variant != "zero":
        head.append(f"prompt variant `{variant}` — a different question shape; the scores below are "
                    f"**not** comparable with a `zero` run on the same bank")

    lines = head + ["", "| task | n | score | 95% CI | fmt fail | trunc | loop | |",
                    "|---|---:|---:|:--:|---:|---:|---:|---|"]
    by_task_rows: dict[str, list[dict]] = {}
    for r in ok:
        by_task_rows.setdefault(f"{r['bench']}/{r['task']}", []).append(r)
    for k, rs in sorted(by_task_rows.items()):
        n = len(rs)
        vals = [r["score"] for r in rs]
        lo, hi = _interval(vals, [r.get("cluster") or r["id"] for r in rs])
        lc = _loss_counts(rs)
        lines.append(f"| {k} | {n} | {sum(vals) / n:.3f} | {lo:.2f}–{hi:.2f} | "
                     f"{lc['fmt']} | {lc['trunc']} | {lc['loop']} | "
                     f"{'⚠ underpowered' if n < MIN_N_TASK else ''} |")
    olo, ohi = _interval(values, clusters)
    lines.append(f"| **overall** | {s['n']} | **{s['overall']:.3f}** | {olo:.2f}–{ohi:.2f} | "
                 f"{sum(1 for r in ok if r.get('format_failure'))} | "
                 f"{sum(1 for r in ok if r.get('truncated'))} | "
                 f"{sum(1 for r in ok if is_answer_loop(r))} | |")
    lines += ["", "> Read a task's mean together with its losses. **fmt fail** = no parseable answer "
              "after the extraction pass (a format problem; the knowledge may be there). "
              "**trunc** = cut off by `max_tokens` (a budget problem). "
              "**loop** = the scored response fell into a repetition cycle (the model's problem; "
              "no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap."]

    lines += ["",
              f"> Intervals are cluster-robust at 95%: sub-questions that share one case body are "
              f"one observation, not several. ICC {rho:.2f}{icc_note}, design effect {deff:.2f}, so this "
              f"slice of {s['n']} items is worth about **{n_eff:.0f} independent items**.",
              f"> Proving a 3-point non-regression needs roughly "
              f"{paired_n_for_noninferiority(DEFAULT_DELTA)} paired items; a 5-point one about "
              f"{paired_n_for_noninferiority(TASK_DELTA)}."]
    lines.append(f"> {SAFETY_CAVEAT}")
    if d.get("forcing") == "all" and s.get("overall_before_forcing") is not None:
        lines.append(f"> Before the extraction pass the score was "
                     f"{s['overall_before_forcing']:.3f}, after it {s['overall']:.3f}. "
                     f"That gap is format compliance, not knowledge.")
    lines += _task2_lines(s)
    return "\n".join(lines) + "\n"


def _task2_lines(s: dict) -> list[str]:
    """The prescription column, on two rulers.

    MTCMB's own PR metric (`(Jaccard + F1 + size)/3`) counts raw herb strings, so
    「炒白术」 misses 「白术」. Ours normalises aliases first. Printing both makes
    the difference readable as spelling rather than as prescribing, and stops
    either number being quoted as if it were the other.
    """
    t2 = s.get("task2") or {}
    if not t2:
        return []
    out = []
    for k, v in sorted(t2.items()):
        if v.get("official") is None or v.get("normalised") is None:
            continue
        gap = v["official"] - v["normalised"]
        out.append(f"> `{k}` on two rulers: the benchmark's own task2 on raw herb strings "
                   f"{v['official']:.3f}, the same formula after alias+synonym normalisation "
                   f"{v['normalised']:.3f} (gap {gap:+.3f} is spelling, not prescribing). "
                   f"The scored column above is normalised F1, not task2.")
    return out


def _critical_line(s: dict) -> str:
    """Critical errors split by kind, safety warnings, and synonym-changed verdicts."""
    return (f"critical: polarity {s.get('critical_polarity_rate', 0):.1%} · "
            f"contraindication {s.get('critical_contraindication_rate', 0):.1%} · "
            f"items with safety warnings {s.get('safety_warning_items', 0)} · "
            f"verdicts changed by synonym normalisation {s.get('synonym_changed', 0)} "
            f"(of which rest on a C-grade group: {s.get('synonym_changed_c_grade', 0)})")


def _open_line(d: dict, s: dict) -> str:
    n = d.get("open_skipped", s.get("open_skipped", 0)) or 0
    by = d.get("open_skipped_by_task") or s.get("open_skipped_by_task") or {}
    tail = (" — " + ", ".join(f"{k} {v}" for k, v in sorted(by.items()))) if by else ""
    outside = d.get("open_outside_slice") or 0
    extra = (f"; {outside} more open items in the selected tasks were outside this slice"
             if outside else "")
    err_open = sum(1 for r in d.get("skipped_open_rows") or [] if r.get("error"))
    extra += (f"; for reference, {err_open} of the skipped open rows were provider errors "
              f"(not part of any rate)" if err_open else "")
    return (f"open items skipped: {n} (kind=open: not sent to the model, not scored, "
            f"not in any mean){tail}{extra}")


def _error_asymmetry(bi: dict[str, dict], cand_err_ids: list[str]) -> tuple[float | None, float | None, float]:
    """(mean baseline score on the items the candidate lost, mean on the rest, z).

    If the candidate's error rows are the items the baseline found hard, the
    rows that survived are an easier slice than the one the baseline was
    scored on — survivorship, and the comparison is biased in the candidate's
    favour. z is one-sided: how many standard errors *lower* the lost items
    scored on the baseline.
    """
    lost = [bi[i]["score"] for i in cand_err_ids if i in bi]
    rest = [r["score"] for i, r in bi.items() if i not in set(cand_err_ids)]
    if len(lost) < 3 or len(rest) < 3:
        return (sum(lost) / len(lost) if lost else None, sum(rest) / len(rest) if rest else None, 0.0)
    ml, mr = sum(lost) / len(lost), sum(rest) / len(rest)
    var = sum((v - mr) ** 2 for v in rest) / (len(rest) - 1)
    se = math.sqrt(var / len(lost) + var / len(rest)) if var > 0 else 0.0
    z = (mr - ml) / se if se > 0 else 0.0
    return (ml, mr, z)


def compare_full(base_p: Path, cand_p: Path, delta: float = DEFAULT_DELTA,
                 task_delta: float = TASK_DELTA, strict: bool = False,
                 iters: int = 20000, max_error_rate: float = MAX_ERROR_RATE,
                 redact_gold: bool = True, *, margin_rationale: str | None = None,
                 noise_floor: float | None = None, contamination: dict | None = None,
                 seed: int = 0, method: str | None = None, alpha: float | None = None) -> dict:
    """The gate. Returns a dict with `markdown`, `verdict`, and the numbers
    behind it (`delta`, `ci`, `n_pairs`, `n_clusters`, `reasons`, and since 1.0
    the clustering numbers, `interval_cause`, `task_regressions` and the §8.1
    completeness check — see SPEC.md §4).

    Everything is measured on the items both runs share, rows that failed at the
    provider are dropped from both sides, and the resampling unit is the case,
    not the question.
    """
    if not 0.0 <= max_error_rate <= 1.0:
        raise ValueError(f"max_error_rate must be within [0, 1], got {max_error_rate}")
    b, c = _load(base_p), _load(cand_p)
    schema_warnings = check_run_schema(b, "baseline") + check_run_schema(c, "candidate")
    bi = {r["id"]: r for r in _rows_ok(b)}
    ci = {r["id"]: r for r in _rows_ok(c)}
    b_err = [r["id"] for r in b["rows"] if r.get("error")]
    c_err = [r["id"] for r in c["rows"] if r.get("error")]
    errs = len(b_err) + len(c_err)
    shared = sorted(set(bi) & set(ci))
    drift = [i for i in shared if bi[i].get("fingerprint") != ci[i].get("fingerprint")]

    warnings: list[str] = list(schema_warnings)
    reasons: list[str] = []
    if b.get("scorer_version") and b.get("scorer_version") != c.get("scorer_version"):
        warnings.append("**The two runs were scored by different versions of `scoring.py`.** "
                        "Their numbers are not comparable; re-score one of them before reading "
                        "anything below.")
    bm, cm = set(b.get("served_models") or []), set(c.get("served_models") or [])
    if bm and cm and bm != cm and b.get("provider") == c.get("provider") and b.get("model") == c.get("model"):
        warnings.append(f"Same configured model name but different served ids "
                        f"({', '.join(sorted(bm))} vs {', '.join(sorted(cm))}) — the alias moved "
                        f"under you.")
    if drift:
        warnings.append(f"Prompt drift on {len(drift)} shared items: same id, different prompt hash.")
    if b.get("forcing") != c.get("forcing"):
        warnings.append(f"Different answer-forcing settings ({b.get('forcing')} vs {c.get('forcing')}); "
                        f"one run had a second extraction pass and the other did not.")
    w = _variant_warning(b, c)
    if w:
        warnings.append(w)
    for name, d in (("baseline", b), ("candidate", c)):
        if d.get("aborted"):
            warnings.append(f"The {name} run was **aborted** ({d.get('abort_reason')}); "
                            f"it covers {d['summary']['n'] if d.get('summary') else '?'} of "
                            f"{d.get('n_requested', '?')} items.")
    bt = (b.get("summary") or {}).get("truncated_rate", 0.0) or 0.0
    ct = (c.get("summary") or {}).get("truncated_rate", 0.0) or 0.0
    if abs(bt - ct) > TRUNCATION_GAP:
        warnings.append(f"Truncation rate differs ({bt:.1%} vs {ct:.1%}): responses cut off by "
                        f"`max_tokens` are a configuration effect, and part of any Δ below is that, "
                        f"not knowledge.")
    # The cause, when it is recorded: a setting that shaped every answer on one
    # side and not the other. BianCang ran at max_tokens 512 (it does not stop)
    # against cloud models at 4096; the reader is told so at the top, not left
    # to infer it from a truncation gap.
    bp, cp = b.get("provider_snapshot") or {}, c.get("provider_snapshot") or {}
    parity = [(k, bp.get(k), cp.get(k)) for k in PARITY_FIELDS
              if bp.get(k) != cp.get(k) and not (bp.get(k) is None and cp.get(k) is None)]
    if parity:
        warnings.append("Provider settings differ between the runs — "
                        + ", ".join(f"`{k}` {x!r} → {y!r}" for k, x, y in parity)
                        + " (baseline → candidate). Part of any Δ below measures the setting, "
                          "not the model.")
    # The extraction pass's text is part of the contract too. Only a real
    # difference, or a fingerprint present on one side only, is worth a line:
    # runs from before 2026-12-03 all lack the key and all used the same text.
    br, cr = b.get("rules_of_engagement") or {}, c.get("rules_of_engagement") or {}
    bs, cs = br.get("force_suffix_sha256"), cr.get("force_suffix_sha256")
    if (bs and cs and bs != cs) or (bool(bs) != bool(cs) and (br.get("forcing") == "all" or cr.get("forcing") == "all")):
        warnings.append(f"Extraction-pass suffix differs between the runs (`force_suffix_sha256` "
                        f"{bs or 'not recorded'} → {cs or 'not recorded'}): the second pass shapes "
                        f"format-failure rates, so those are not comparable across these runs.")

    # ── candidate error rows: excluded from the means, but not free ──
    n_c = len(c["rows"])
    c_rate = len(c_err) / n_c if n_c else 0.0
    if n_c and c_rate > max_error_rate:
        reasons.append("candidate_error_rate")
    lost_mean, rest_mean, asym_z = _error_asymmetry(bi, c_err)
    asym_gap = (rest_mean - lost_mean) if (lost_mean is not None and rest_mean is not None) else 0.0
    if lost_mean is not None and asym_z > ASYMMETRY_Z and asym_gap >= ASYMMETRY_GAP:
        reasons.append("asymmetric_errors")
    n_b = len(b["rows"])
    b_rate = len(b_err) / n_b if n_b else 0.0
    c_err_by_task: dict[str, int] = {}
    for r in c["rows"]:
        if r.get("error"):
            k = f"{r['bench']}/{r['task']}"
            c_err_by_task[k] = c_err_by_task.get(k, 0) + 1

    by: dict[str, list[tuple[float, float]]] = {}
    by_cluster: dict[str, list[str]] = {}
    by_rows: dict[str, tuple[list[dict], list[dict]]] = {}
    pairs_all: list[tuple[float, float]] = []
    clusters_all: list[str] = []
    down = up = 0
    worse: list[str] = []
    for i in shared:
        k = f"{bi[i]['bench']}/{bi[i]['task']}"
        pair = (bi[i]["score"], ci[i]["score"])
        cl = bi[i].get("cluster") or i
        by.setdefault(k, []).append(pair)
        by_cluster.setdefault(k, []).append(cl)
        rb, rc = by_rows.setdefault(k, ([], []))
        rb.append(bi[i])
        rc.append(ci[i])
        pairs_all.append(pair)
        clusters_all.append(cl)
        if pair[0] > pair[1]:
            down += 1
            worse.append(i)
        elif pair[0] < pair[1]:
            up += 1

    lines = ["# Regression gate", "",
             f"baseline **{b['run_id']}** ({b['provider']}:{b['model']})  →  "
             f"candidate **{c['run_id']}** ({c['provider']}:{c['model']})",
             f"shared items: {len(shared)} · only-in-baseline {len(set(bi) - set(ci))} · "
             f"only-in-candidate {len(set(ci) - set(bi))}"
             + (f" · provider errors excluded: {errs}" if errs else "")
             + f" · cache hits {b.get('cache_hits', 0)} / {c.get('cache_hits', 0)}"]
    bs, cs = b.get("summary") or {}, c.get("summary") or {}
    lines += ["", f"- critical errors, baseline → candidate: polarity "
                  f"{bs.get('critical_polarity_rate', 0):.1%} → {cs.get('critical_polarity_rate', 0):.1%} · "
                  f"contraindication {bs.get('critical_contraindication_rate', 0):.1%} → "
                  f"{cs.get('critical_contraindication_rate', 0):.1%}",
              f"- open items skipped: {b.get('open_skipped', 0) or 0} / {c.get('open_skipped', 0) or 0} "
              f"(not sent, not scored)",
              f"- {SAFETY_CAVEAT}"]
    if warnings:
        lines += [""] + [f"> ⚠ {w}" for w in warnings]
    if b_err:
        lines += ["", f"> baseline error rows: {len(b_err)} of {n_b} ({b_rate:.1%}); those items "
                      f"are missing from the comparison on both sides"]
    if c_err:
        lines += ["", f"> candidate error rows: {len(c_err)} of {n_c} ({c_rate:.1%}; limit "
                      f"{max_error_rate:.0%}) — by task: "
                      + ", ".join(f"{k} {v}" for k, v in sorted(c_err_by_task.items()))]
        if "candidate_error_rate" not in reasons and (len(c_err) + 1) / n_c > max_error_rate:
            # The rule is "more than" the limit and stays that way; a reader
            # should still see when a verdict sits on the line.
            lines.append(f"> **at the limit: one more error row would make this INCONCLUSIVE** "
                         f"(`candidate_error_rate`, {len(c_err) + 1}/{n_c} > {max_error_rate:.0%})")
        if lost_mean is not None and rest_mean is not None:
            lines.append(f"> on the baseline those {len(c_err)} items scored **{lost_mean:.3f}** "
                         f"against **{rest_mean:.3f}** for the rest (z = {asym_z:.2f}; the "
                         f"heuristic flags z > {ASYMMETRY_Z} with a gap ≥ {ASYMMETRY_GAP}); a large "
                         f"gap means the candidate lost the hard items and the survivors are an "
                         f"easier slice")
    open_err = [sum(1 for r in d.get("skipped_open_rows") or [] if r.get("error")) for d in (b, c)]
    if any(open_err):
        lines += ["", f"> for reference only: provider errors on skipped open rows, baseline "
                      f"{open_err[0]} / candidate {open_err[1]} — those items are not scored, so they "
                      f"take no part in the error-rate rule"]

    # ── per-task diagnostics, multiplicity-corrected ──
    task_rows, pvals = [], []
    for k, pairs in sorted(by.items()):
        cls = by_cluster[k]
        n = len(pairs)
        mb = sum(p[0] for p in pairs) / n
        mc = sum(p[1] for p in pairs) / n
        binary = all(x in (0.0, 1.0) for pair in pairs for x in pair)
        # Binary tasks get the exact clustered McNemar; partial-credit tasks get
        # the bootstrap's achieved significance level. Both are real p-values, so
        # Benjamini–Hochberg below now corrects something. The previous sentinel
        # 0.0/1.0 made the correction inert for every fill and struct task.
        pv = clustered_mcnemar(pairs, cls) if binary else \
            bootstrap_asl(pairs, cls, iters=2000)
        task_rows.append((k, n, mb, mc, mc - mb))
        pvals.append(pv)
    flagged = benjamini_hochberg(pvals, FDR_Q)

    lines += ["", "| task | n | baseline | candidate | Δ | p | |", "|---|---:|---:|---:|---:|---:|---|"]
    review: list[str] = []
    task_regressions: list[str] = []
    for (k, n, mb, mc, d), pv, flag in zip(task_rows, pvals, flagged):
        if d < -task_delta and flag:
            mark = "🔴"
            review.append(f"{k} (Δ{d:+.3f}, n={n})")
            task_regressions.append(k)
        elif d < -task_delta:
            mark = "⚠ unproven"
        elif d > task_delta and flag:
            mark = "🟢"
        else:
            mark = ""
        lines.append(f"| {k} | {n} | {mb:.3f} | {mc:.3f} | {d:+.3f} | {pv:.3f} | {mark} |")

    # ── where the points went, per task ──
    # The score table above says how much; this says what kind of loss it was.
    # Same items on both sides (the shared set), so the cells are comparable.
    loss_by_task = {k: {"baseline": _loss_counts(rb), "candidate": _loss_counts(rc)}
                    for k, (rb, rc) in sorted(by_rows.items())}
    if any(any(side.values()) for t in loss_by_task.values() for side in t.values()):
        lines += ["", "**Where the points went** (same items both sides)", "",
                  "| task | baseline: fmt · trunc · loop · zero | candidate: fmt · trunc · loop · zero |",
                  "|---|---|---|"]
        for k, t in loss_by_task.items():
            lines.append(f"| {k} | {_loss_cell(t['baseline'])} | {_loss_cell(t['candidate'])} |")
        lines += ["", "> **fmt** = no parseable answer after the extraction pass · "
                      "**trunc** = cut off by `max_tokens` · **loop** = the scored response fell into a "
                      "repetition cycle (a loop is usually also truncated — the model would still be "
                      "cycling; a trunc that is not a loop is a budget effect) · **zero** = rows scoring 0. "
                      "A task whose zeros are mostly loops is "
                      "a generation failure, not a knowledge gap, and its Δ is not a Δ about TCM."]
    else:
        lines += ["", "No format failures, truncations or repetition loops on either side: "
                      "every point in the table above is a scored answer."]

    # ── the gate itself ──
    # The verdict is settled here, in full — interval, --strict, reason codes —
    # before a single 🟢/🔴/⚠ is drawn, so no line of the report can disagree
    # with the last one. (The overall row used to be marked from the interval
    # alone and showed 🟢 five lines above "→ INCONCLUSIVE".)
    verdict = "INCONCLUSIVE"
    stat_verdict = "INCONCLUSIVE"
    d = lo = hi = 0.0
    n_clusters = len(set(clusters_all))
    min_clusters = _stats.MIN_CLUSTERS_FOR_VERDICT
    method = method or _stats.INTERVAL_METHOD
    bootstrap = method not in ("cluster_t", "cluster_t_skew", "empirical_likelihood",
                               "empirical_likelihood_t")
    how = (f"{method} cluster bootstrap, {iters} iterations" if bootstrap else
           "cluster-robust t, CR1 standard error, df = clusters − 1" if method == "cluster_t" else
           _stats.METHOD_LABELS.get(method, method))
    all_tied = bool(shared) and all(p[0] == p[1] for p in pairs_all)
    degenerate = False
    interval_cause = "no_shared_items"
    rho = raw_icc = 0.0
    alpha = ALPHA if alpha is None else alpha
    if not 0.0 < alpha < 0.5:
        raise ValueError(f"alpha must be in (0, 0.5), got {alpha}")
    deff, n_eff, need, p_pass = 1.0, 0.0, paired_n_for_noninferiority(delta, alpha=alpha), 0.0
    lvl = f"{1 - 2 * alpha:.0%}"
    icc_note = ""
    if shared:
        stat_verdict, d, lo, hi = noninferiority(pairs_all, delta, clusters_all, alpha=alpha,
                                                 iters=iters, seed=seed, method=method)
        verdict = stat_verdict
        # The structured cause (SPEC §3), derived from the same inputs the
        # interval verdict used; `noninferiority` keeps its 4-tuple.
        degenerate = (not all_tied) and (hi - lo) < 1e-12
        if all_tied:
            interval_cause = "all_tied"
        elif n_clusters < min_clusters:
            interval_cause = "too_few_clusters"
        elif degenerate:
            interval_cause = "degenerate_interval"
        elif lo > -delta:
            interval_cause = "lower_bound_clears_margin"
        elif hi < -delta:
            interval_cause = "upper_bound_below_margin"
        else:
            interval_cause = "straddles_margin"
    if review and strict:
        verdict = "FAIL"
    if reasons and verdict != "FAIL":
        verdict = "INCONCLUSIVE"
    if shared:
        ob = sum(p[0] for p in pairs_all) / len(shared)
        oc = sum(p[1] for p in pairs_all) / len(shared)
        rho, deff, n_eff, icc_note = _icc_line([p[1] for p in pairs_all], clusters_all)
        raw_icc = icc_estimate([p[1] for p in pairs_all], clusters_all)
        msq = sum((p[1] - p[0]) ** 2 for p in pairs_all) / len(shared)
        p_pass = pass_probability_if_equal(delta, msq, n_eff, alpha=alpha)
        mark = {"PASS": "🟢", "FAIL": "🔴", "INCONCLUSIVE": "⚠"}[verdict]
        lines += ["", f"| **overall** | {len(shared)} | **{ob:.3f}** | **{oc:.3f}** | "
                      f"**{d:+.3f}** | | {mark} |", "",
                  f"- non-inferiority margin δ = {delta}"
                  + (f" (rationale: {margin_rationale.strip()})" if margin_rationale and
                     margin_rationale.strip() else " (no rationale given: `--margin-rationale`)")
                  + f"; {lvl} paired interval for Δ is [{lo:+.3f}, {hi:+.3f}] "
                  f"({how}; interval cause `{interval_cause}`)",
                  f"- clusters respected: ICC {rho:.2f}{icc_note}, design effect {deff:.2f}, "
                  f"effective n ≈ {n_eff:.0f} (nominal {len(shared)}, {n_clusters} clusters)",
                  f"- McNemar on the {down + up} disagreements ({down} ✓→✗, {up} ✗→✓): "
                  f"p = {mcnemar(down, up):.4f}",
                  f"- proving non-inferiority at δ={delta} needs roughly {need} paired items",
                  f"- **at this n, a model that is truly equal to the baseline would PASS "
                  f"{p_pass:.0%} of the time**; the rest of the time this gate says INCONCLUSIVE, "
                  f"which is a statement about the slice, not the model"]
        if stat_verdict == "INCONCLUSIVE" and not reasons:
            lines.append(f"- **the interval straddles −{delta}, so this run neither showed a "
                         f"regression nor ruled one out.** That is a blocking result, not a pass: "
                         f"run a larger slice (≈{need} items) or accept the risk explicitly with "
                         f"`--allow-inconclusive --reason \"…\"`.")
        elif reasons and stat_verdict != verdict:
            lines.append(f"- the interval alone would have said **{stat_verdict}**; the reason "
                         f"codes below override it, because the items it was computed on are "
                         f"not the slice that was asked")
    if review:
        lines += ["", "**Tasks that regressed with evidence** (BH-corrected at q="
                  f"{FDR_Q}): " + "; ".join(review)
                  + (" — `--strict`: this decides the verdict" if strict else "")]

    if reasons and verdict != "FAIL":
        why = {"candidate_error_rate":
                   f"candidate lost {len(c_err)}/{n_c} items ({c_rate:.1%}) to provider errors, "
                   f"over the {max_error_rate:.0%} limit — the rows that scored are not a sample "
                   f"of the slice that was asked",
               "asymmetric_errors":
                   f"the items the candidate lost scored {lost_mean:.3f} on the baseline against "
                   f"{rest_mean:.3f} for the rest (z = {asym_z:.2f}): the hard items are the ones "
                   f"missing, so the survivors flatter the candidate"}
        lines += ["", "**INCONCLUSIVE — reason codes:** " + ", ".join(f"`{r}`" for r in reasons)]
        lines += [f"- `{r}`: {why[r]}" for r in reasons]
        lines.append("- error rows are still excluded from every mean; this verdict says the "
                     "means cannot be trusted to compare, not that the candidate regressed. "
                     "Re-run the errored items (the cache keeps the rest) and compare again.")

    lines += ["", f"→ **{verdict}**"]

    # Headline: the conclusion and its reason on the first line a reader sees,
    # not fifty lines down after the tables.
    short = {"candidate_error_rate": f"candidate lost {len(c_err)}/{n_c} items to provider "
                                     f"errors ({c_rate:.1%} > {max_error_rate:.0%})",
             "asymmetric_errors": f"the lost items were the hard ones (baseline "
                                  f"{(lost_mean or 0):.3f} on them vs {(rest_mean or 0):.3f})"}
    if not shared:
        headline = "**Verdict: INCONCLUSIVE** — no shared items to compare"
    elif reasons and verdict == "INCONCLUSIVE":
        headline = (f"**Verdict: INCONCLUSIVE** — " + "; ".join(f"`{r}`: {short[r]}" for r in reasons)
                    + f". The Δ of {d:+.3f} below is measured on the items that survived, not on "
                      f"the slice that was asked; the interval alone would have said {stat_verdict}.")
    elif verdict == "INCONCLUSIVE":
        headline = (f"**Verdict: INCONCLUSIVE** — Δ {d:+.3f}, {lvl} CI [{lo:+.3f}, {hi:+.3f}] "
                    f"straddles −{delta}; {len(shared)} shared items ({n_clusters} clusters) "
                    f"are too few to tell.")
    elif verdict == "FAIL":
        headline = (f"**Verdict: FAIL** — Δ {d:+.3f}, {lvl} CI [{lo:+.3f}, {hi:+.3f}]"
                    + (f"; `--strict` and a task regressed with evidence" if review and strict
                       else f"; the upper bound is below −{delta}") + ".")
    else:
        headline = (f"**Verdict: PASS** — Δ {d:+.3f}, {lvl} CI [{lo:+.3f}, {hi:+.3f}]; the lower "
                    f"bound clears −{delta} on {len(shared)} shared items ({n_clusters} clusters).")

    # ── report completeness (SPEC §8.1) ──
    # INCOMPLETE changes neither the verdict nor the exit code; it says this
    # report is missing something it needs before it can be cited as evidence.
    missing: list[str] = []
    if not (margin_rationale and margin_rationale.strip()):
        missing.append("margin_rationale")
    for key in ("provider_snapshot", "rules_of_engagement", "items_manifest_hash"):
        if not (b.get(key) and c.get(key)):
            missing.append(key)
    if contamination is None:
        missing.append("contamination")
    if noise_floor is None:
        missing.append("selfcheck_noise_floor")
    elif not delta > noise_floor:
        missing.append("margin_above_noise_floor")
    if not (b.get("tos_versions") and c.get("tos_versions")):
        missing.append("tos_versions")
    completeness = "INCOMPLETE" if missing else "COMPLETE"
    if missing:
        headline += (f" · report **INCOMPLETE** (SPEC §8.1; missing: "
                     f"{', '.join(f'`{m}`' for m in missing)})")
    lines[1:1] = ["", headline, "", f"> {SCOPE_STATEMENT}"]
    if noise_floor is not None:
        lines += ["", f"- selfcheck noise floor {noise_floor:.3f} "
                      + ("< δ: the margin is above the model's own re-run noise" if delta > noise_floor
                         else f"≥ δ = {delta}: **this margin is inside the model's own re-run noise**")]
    if worse:
        lines += ["", "<details><summary>items that got worse</summary>", ""]
        for i in worse[:50]:
            if redact_gold:
                # A gate report gets pasted into PR comments and uploaded as an
                # artifact. With a private question bank the gold answers must
                # not travel with it; `--show-gold` opts back in.
                lines.append(f"- `{i}` base {bi[i]['score']:.2f} → cand {ci[i]['score']:.2f}")
            else:
                lines.append(f"- `{i}` gold {bi[i].get('gold')} · base {bi[i].get('pred')} → "
                             f"cand {ci[i].get('pred')}")
        if redact_gold:
            lines.append("- *(gold answers and predictions redacted; pass `--show-gold` to include them)*")
        lines += ["", "</details>"]
    if contamination is not None:
        from .contamination import card_markdown
        lines += ["", card_markdown(contamination).rstrip("\n")]
    lines += ["", "---", "", "```text",
              CITATION_FOOTNOTE.format(harness=__version__, schema=VERDICT_SCHEMA_VERSION), "```"]
    return {"markdown": "\n".join(lines) + "\n", "verdict": verdict, "delta": d,
            "ci": [lo, hi], "n_pairs": len(shared), "n_clusters": n_clusters,
            "reasons": reasons, "candidate_error_rate": c_rate,
            "baseline_error_rate": b_rate, "interval_verdict": stat_verdict,
            "headline": headline,
            "baseline": b["run_id"], "candidate": c["run_id"], "margin": delta,
            # 1.0 (SPEC §4): numbers the report printed but used to drop.
            "level": round(1 - 2 * alpha, 6), "alpha": alpha,
            "method": _stats.METHOD_LABELS.get(method, method),
            "iters": iters, "seed": seed,
            "min_clusters": min_clusters, "max_error_rate": max_error_rate, "strict": strict,
            "icc": rho, "icc_raw": raw_icc, "design_effect": deff, "effective_n": n_eff,
            "needed_n": need, "p_pass_if_equal": p_pass, "all_tied": all_tied,
            "degenerate": degenerate, "interval_cause": interval_cause,
            "task_regressions": task_regressions, "margin_rationale":
                margin_rationale.strip() if margin_rationale and margin_rationale.strip() else None,
            # Per task, on the shared items: format failures / truncations /
            # answer loops / zeros on each side, and the provider settings that
            # differed. Numbers behind the "where the points went" table.
            "loss_by_task": loss_by_task,
            "provider_parity": [{"field": k, "baseline": x, "candidate": y} for k, x, y in parity],
            "selfcheck_noise_floor": noise_floor, "contamination": contamination,
            "scope_statement": SCOPE_STATEMENT, "report_completeness": completeness,
            "report_fields_missing": missing, "redact_gold": redact_gold,
            "baseline_ref": _run_ref(b, base_p), "candidate_ref": _run_ref(c, cand_p),
            "schema_warnings": schema_warnings}


def _variant_warning(b: dict, c: dict) -> str | None:
    """A Δ across two question shapes is not a Δ about the models.

    Only compare runs of the same `--prompt-variant`. A missing field means a run
    written before variants existed, i.e. `zero`.
    """
    bv, cv = b.get("prompt_variant") or "zero", c.get("prompt_variant") or "zero"
    if bv == cv:
        return None
    return (f"Different question shapes (`{bv}` vs `{cv}`): a few-shot or CoT run asks a "
            f"different question, so the Δ below mixes the scaffold with the model. Only compare "
            f"runs of the same `--prompt-variant`.")


def _run_ref(d: dict, p: Path) -> dict:
    """Provenance of one compared run (verdict.json `*_ref`)."""
    import hashlib
    try:
        sha = hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        sha = ""
    ref = {"run_id": d.get("run_id", "?"), "provider": d.get("provider", "?"),
           "model": d.get("model", "?"), "served_models": list(d.get("served_models") or []),
           "scorer_version": d.get("scorer_version") or "", "sha256": sha,
           "run_schema_version": d.get("schema_version") or "legacy"}
    if d.get("items_manifest_hash"):
        ref["items_manifest_hash"] = d["items_manifest_hash"]
    # Which terms each side was served under, so a reader of verdict.json
    # alone can see it without opening the run files.
    if d.get("tos_versions"):
        ref["tos_versions"] = d["tos_versions"]
    return ref


def compare(base_p: Path, cand_p: Path, delta: float = DEFAULT_DELTA,
            task_delta: float = TASK_DELTA, strict: bool = False,
            iters: int = 20000, max_error_rate: float = MAX_ERROR_RATE,
            redact_gold: bool = True) -> tuple[str, str]:
    """Return (markdown, verdict) with verdict in PASS / FAIL / INCONCLUSIVE."""
    r = compare_full(base_p, cand_p, delta, task_delta, strict, iters, max_error_rate, redact_gold)
    return r["markdown"], r["verdict"]


def manifest(items: list[Item], problems: list[dict] | None = None) -> dict:
    """Item fingerprints, cluster structure, duplicates, and invalid items.

    The same question body appearing in two benchmarks means a model that saw
    one has effectively seen the other, so a "held-out" set built from both is
    not held out. The same body appearing twice in *one* bench is one
    observation; the loader already gives those a shared cluster id, and they
    are listed here so the count is visible.
    """
    body: dict[str, list[str]] = {}
    for it in items:
        key = it.prompt.split("\n\n", 1)[-1].strip()
        body.setdefault(key, []).append(it.id)
    dups = [ids for ids in body.values() if len({i.split(":")[0] for i in ids}) > 1]
    same_bench = [sorted(ids) for ids in body.values()
                  if len(ids) > 1 and len({i.split(":")[0] for i in ids}) == 1]
    clusters: dict[str, int] = {}
    for it in items:
        clusters[it.cluster] = clusters.get(it.cluster, 0) + 1
    return {"n": len(items),
            "per_bench": {b: sum(1 for it in items if it.bench == b)
                          for b in sorted({it.bench for it in items})},
            "per_kind": {k: sum(1 for it in items if it.kind == k)
                         for k in sorted({it.kind for it in items})},
            "clusters": len(clusters),
            "largest_cluster": max(clusters.values()) if clusters else 0,
            "cross_bench_duplicates": dups,
            "same_bench_duplicates": same_bench,
            "invalid_items": problems or [],
            # Scorable but worth knowing: upstream quirks the loader normalised
            # (duplicate option texts) or could not (a LitData gold that is not
            # a verbatim span).
            "notes": [{"id": it.id, "note": n} for it in items for n in it.meta.get("load_notes", [])],
            "items": {it.id: it.fingerprint for it in items}}
