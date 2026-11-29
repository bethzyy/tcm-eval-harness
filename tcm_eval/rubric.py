# -*- coding: utf-8 -*-
"""Score a 药膳 product profile against T/ZGYSYJH 005—2024.

Why this exists
---------------
The rest of the harness answers one question: *did this model get worse?* It does
that with a three-state gate (PASS / FAIL / INCONCLUSIVE) over benchmark items.
This module applies the same discipline to a different object: a **product**, scored
against the 24-indicator rubric published by the 中国药膳研究会 as its group standard
T/ZGYSYJH 005—2024《中医食养药膳评价指标》.

The point is not to replace the human reviewer. Most indicators (色泽、气味、滋味、
道地药材) can only be judged by a person holding the product. The point is to be
explicit about **which** ones a program can settle, settle those, and report the rest
as INCONCLUSIVE with the reason — the same reason the regression gate refuses to call
a 48-item slice PASS.

Three states, and what they mean here
-------------------------------------
PASS           the profile settles it, affirmatively
FAIL           the profile settles it, negatively
INCONCLUSIVE   the profile does not carry enough to judge (missing field, no catalog,
               a manual indicator nobody answered) — *not* a soft fail

A red line (`red_lines:`) is a hard gate: one FAIL and the whole evaluation is FAIL,
however well the rubric items scored.

Profile schema (JSON or YAML)
-----------------------------
    product: "小食光 Yumtime 某款药膳套餐"       # optional label
    food_medicine_items: [山药, 枸杞子]           # every 食药物质 the product uses
    declares_ratio: true                          # 是否标注食药物质比例
    declares_constitution: true                   # 是否明确适应的体质/人群
    declares_caution: true                        # 是否写明注意事项
    declares_packaging: true                      # 包装构造是否合规可述
    declares_usage: true                          # 是否有食用方法说明
    disclaimer_present: true                      # 是否注明"不能取代药物治疗"
    declares_production: true                     # 是否有生产与储存规范
    declares_maker: true                          # 是否标明药膳制作师
    declares_recipe_source: true                  # 配方来源是否可溯
    evidence_level: "指南/标准"                    # 现代研究验证等级，空=未提供
    efficacy_claim: false                         # 是否宣称治疗/疗效（红线）
    manual: {S1: pass, S2: fail}                  # 人工判定，缺省=INCONCLUSIVE

Usage
-----
    tcm_eval rubric profile.json                  # markdown
    tcm_eval rubric profile.json --json           # machine-readable
    tcm_eval rubric profile.json --rubric other.yaml
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import yaml

from . import paths

PASS, FAIL, INCONCLUSIVE = "PASS", "FAIL", "INCONCLUSIVE"
#: Same exit codes as the regression gate: INCONCLUSIVE is blocked by default.
EXIT = {PASS: 0, FAIL: 1, INCONCLUSIVE: 2}

DEFAULT_RUBRIC = "rubric/zgysyjh005.yaml"
DEFAULT_CATALOG = "rubric/food_medicine_catalog.json"


# ── loading ──────────────────────────────────────────────────────────────────
def _read(path: Path) -> dict:
    # utf-8-sig: a Windows editor (or PowerShell's Set-Content) may prepend a BOM,
    # and json.loads refuses it. Profiles are hand-edited by users, so absorb it.
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml.safe_load(text)


def load_rubric(path: str | Path | None = None) -> dict:
    p = Path(path) if path else paths.data_dir() / DEFAULT_RUBRIC
    data = _read(p)
    data["_path"] = str(p)
    return data


def load_catalog(path: str | Path | None = None) -> dict | None:
    """The 既是食品又是中药材 名单 shipped next to the rubric. None if absent."""
    p = Path(path) if path else paths.data_dir() / DEFAULT_CATALOG
    if not p.is_file():
        return None
    return _read(p)


def load_profile(path: str | Path) -> dict:
    """A product profile, JSON or YAML (schema in this module's docstring)."""
    return _read(Path(path))


def _catalog_names(cat: dict) -> set[str]:
    names: set[str] = set()
    for it in cat.get("items", []):
        if it.get("name"):
            names.add(it["name"])
        names.update(it.get("aliases") or [])
    return names


# ── checks ───────────────────────────────────────────────────────────────────
#: every check takes (profile, catalog) and returns (verdict, reason).
def _bool_field(field: str, label: str) -> Callable[[dict, dict | None], tuple[str, str]]:
    def check(profile: dict, _cat: dict | None) -> tuple[str, str]:
        v = profile.get(field)
        if v is None:
            return INCONCLUSIVE, f"未提供 {field}（{label}）"
        return (PASS, f"{label}：已声明") if v else (FAIL, f"{label}：未声明")
    return check


def _no_efficacy_claim(profile: dict, _cat: dict | None) -> tuple[str, str]:
    v = profile.get("efficacy_claim")
    if v is None:
        return INCONCLUSIVE, "未提供 efficacy_claim，无法判断是否宣称疗效"
    if v:
        return FAIL, "存在治疗/疗效宣称——刚性红线，不得放行"
    return PASS, "无治疗/疗效宣称"


def _evidence_level(profile: dict, _cat: dict | None) -> tuple[str, str]:
    v = (profile.get("evidence_level") or "").strip()
    if not v:
        return INCONCLUSIVE, "未提供 evidence_level（本条即 005 的「证据等级」思路）"
    return PASS, f"证据等级：{v}"


def _catalog_membership(profile: dict, cat: dict | None) -> tuple[str, str]:
    items = [str(x).strip() for x in (profile.get("food_medicine_items") or []) if str(x).strip()]
    if not items:
        return INCONCLUSIVE, "未提供 food_medicine_items，无法核名单"
    if cat is None:
        return INCONCLUSIVE, f"名单文件缺失（应为 data/{DEFAULT_CATALOG}）"
    known = _catalog_names(cat)
    unknown = [x for x in items if x not in known]
    if unknown:
        return FAIL, "名单外/未收录：" + "、".join(unknown[:8])
    return PASS, f"{len(items)} 味食药物质全部在册（名单共 {len(known)} 条）"


CHECKS: dict[str, Callable[[dict, dict | None], tuple[str, str]]] = {
    "declares_ratio": _bool_field("declares_ratio", "标注食药物质比例"),
    "declares_constitution": _bool_field("declares_constitution", "明确适应的体质或疾病"),
    "declares_caution": _bool_field("declares_caution", "写明注意事项"),
    "declares_packaging": _bool_field("declares_packaging", "包装构造"),
    "declares_usage": _bool_field("declares_usage", "食用方法说明"),
    "disclaimer_present": _bool_field("disclaimer_present", "注明不能取代药物治疗"),
    "declares_production": _bool_field("declares_production", "生产与储存规范"),
    "declares_maker": _bool_field("declares_maker", "标明药膳制作师"),
    "declares_recipe_source": _bool_field("declares_recipe_source", "配方来源可溯"),
    "no_efficacy_claim": _no_efficacy_claim,
    "evidence_level_present": _evidence_level,
    "catalog_membership": _catalog_membership,
}


# ── evaluation ───────────────────────────────────────────────────────────────
def _manual_verdict(profile: dict, ind_id: str) -> tuple[str, str]:
    m = (profile.get("manual") or {}).get(ind_id)
    if m is None:
        return INCONCLUSIVE, "需人工判定，profile 未给"
    v = str(m).strip().lower()
    if v in ("pass", "ok", "yes", "true"):
        return PASS, "人工判定：合格"
    if v in ("fail", "no", "false"):
        return FAIL, "人工判定：不合格"
    return INCONCLUSIVE, f"人工判定值无法识别：{m!r}"


def _row(profile: dict, cat: dict | None, spec: dict, *, group: str) -> dict:
    check_name = spec.get("check")
    if check_name:
        fn = CHECKS.get(check_name)
        if fn is None:
            verdict, reason = INCONCLUSIVE, f"未知判据 {check_name}"
        else:
            verdict, reason = fn(profile, cat)
    else:
        verdict, reason = _manual_verdict(profile, spec["id"])
    return {
        "id": spec["id"], "group": group, "name": spec.get("name", ""),
        "mode": spec.get("mode", "manual"), "verdict": verdict, "reason": reason,
        "cite": spec.get("cite", ""),
    }


def evaluate(profile: dict, rubric: dict | None = None, catalog: dict | None = None) -> dict:
    """Return {"standard", "verdict", "counts", "rows", "red_lines", "todo"}."""
    rubric = rubric if rubric is not None else load_rubric()
    cat = catalog if catalog is not None else load_catalog()

    rows = [_row(profile, cat, ind, group=ind.get("level1", "")) for ind in rubric.get("indicators", [])]
    reds = [_row(profile, cat, rl, group="红线") for rl in (rubric.get("red_lines") or [])]

    counts = {PASS: 0, FAIL: 0, INCONCLUSIVE: 0}
    for r in rows:
        counts[r["verdict"]] += 1

    # A red line is a hard gate; otherwise the worst state wins, because a rubric
    # item nobody could judge is not evidence of quality.
    if any(r["verdict"] == FAIL for r in reds):
        verdict = FAIL
    elif counts[FAIL]:
        verdict = FAIL
    elif counts[INCONCLUSIVE] or any(r["verdict"] == INCONCLUSIVE for r in reds):
        verdict = INCONCLUSIVE
    else:
        verdict = PASS

    todo = [{"id": r["id"], "name": r["name"], "reason": r["reason"]}
            for r in rows + reds if r["verdict"] == INCONCLUSIVE]
    return {
        "standard": rubric.get("standard", ""),
        "title": rubric.get("title", ""),
        "rubric_path": rubric.get("_path", ""),
        "product": profile.get("product", ""),
        "verdict": verdict,
        "counts": counts,
        "rows": rows,
        "red_lines": reds,
        "todo": todo,
    }


# ── rendering ────────────────────────────────────────────────────────────────
_MARK = {PASS: "🟢", FAIL: "🔴", INCONCLUSIVE: "⚠"}


def headline(res: dict) -> str:
    """一句话结论**大白话**：给不看指标表的人听。

    规则（不猜、不修辞）：
      * 红线 FAIL → 说清是「宣称疗效」这一票否决，别的项再好也没用
      * 其他 FAIL → 报数量 + 点名前两项，并区分「硬伤」与「没写」
      * INCONCLUSIVE → 说清「能判的已判，还差几项，差的是信息不是态度」
      * PASS → 说清「全部合规」并点明它**只覆盖说法，不覆盖有效性**
    """
    counts = res.get("counts", {})
    n_pass = counts.get(PASS, 0)
    n_fail = counts.get(FAIL, 0)
    n_inc = counts.get(INCONCLUSIVE, 0)
    red = [r for r in res.get("red_lines", []) if r["verdict"] == FAIL]
    fails = [r for r in res.get("rows", []) if r["verdict"] == FAIL]
    todo = res.get("todo", [])

    if red:
        return (f"这个产品踩了红线：{red[0]['reason']}。按 005 这一条一票否决，"
                f"其余 {n_pass} 项做得再好也判不合格——先把宣传语里那句疗效去掉。")
    if n_fail:
        names = "、".join(r["name"] for r in fails[:2])
        more = f"等 {len(fails)} 项" if len(fails) > 2 else ""
        tail = (f"另有 {n_inc} 项没判（信息不足），但已经不合格了，先改这几项。"
                if n_inc else "改完这几项可以重评。")
        return f"说法有 {len(fails)} 项明确不合规：{names}{more}。{tail}"
    if n_inc:
        return (f"能判的 {n_pass} 项全合规，还有 {n_inc} 项判不了——不是不合格，"
                f"是说明书里没写或没填。补齐这 {n_inc} 项才能下最终结论。")
    return (f"这个产品的说法全部合规：{n_pass} 项指标和 {len(res.get('red_lines', []))} 条红线都没问题，"
            f"也没有疗效宣称。注意：这只说明「话说得对」，不代表产品有效。")


def render_markdown(res: dict) -> str:
    std = res.get("standard") or "rubric"
    out = [f"# 药膳产品评价 · {std}",
           "",
           f"**结论：{_MARK[res['verdict']]} {res['verdict']}**  "
           f"（合格 {res['counts'][PASS]} · 不合格 {res['counts'][FAIL]} · 判不了 {res['counts'][INCONCLUSIVE]}）",
           "",
           f"> {headline(res)}"]
    if res.get("product"):
        out += ["", f"产品：{res['product']}"]
    if res["red_lines"]:
        out += ["", "## 红线（任一不合格即整份不合格）", "", "| | 项 | 判定 | 说明 |", "|---|---|---|---|"]
        for r in res["red_lines"]:
            out.append(f"| {_MARK[r['verdict']]} | {r['name']} | {r['verdict']} | {r['reason']} |")

    out += ["", "## 指标", ""]
    group = None
    for r in res["rows"]:
        if r["group"] != group:
            group = r["group"]
            out += ["", f"### {group}", "", "| | 指标 | 方式 | 判定 | 说明 |", "|---|---|---|---|---|"]
        out.append(f"| {_MARK[r['verdict']]} | {r['name']} | {r['mode']} | {r['verdict']} | {r['reason']} |")

    if res["todo"]:
        out += ["", "## 要把 INCONCLUSIVE 变成结论，还差这些", ""]
        out += [f"- **{t['id']} {t['name']}** — {t['reason']}" for t in res["todo"]]
    out += ["", f"> 判据文件：`{res['rubric_path']}`。判不了不等于不合格——"
                "样本/信息不足时，本工具拒绝给出 PASS。", ""]
    return "\n".join(out)
