from __future__ import annotations

from typing import Any

from .schema import GateResult, SampleAudit


# AVB v1 非补偿式门控评分：
# 1. 任何 blocking=True 且 status in ("FAIL", "INCOMPLETE") 均阻断放行（hard_pass=False, score=0.0）。
# 2. 只有全部阻断门真正执行且 PASS 后，才计算 L1+L2 代理分（仍仅作回归对比与排序，不可替代人眼终审）。

REQUIRED_BLOCKING_GATES: dict[str, tuple[str, ...]] = {
    "report": ("G1_RUNTIME", "G1_CONTENT_PRESENT", "G1_MEDIA_CHARTS", "G3_OVERFLOW_X", "G3_CONTRAST", "G3_CJK_FONT", "G3_WIDE_VOID"),
    "ppt": ("PPT_G0_RENDER", "PPT_G2_TITLE_CHAIN", "PPT_G2_OVERFLOW", "PPT_G3_FONT_FLOOR"),
    "web-persuade": ("G1_RUNTIME", "G1_CONTENT_PRESENT", "G1_MEDIA_CHARTS", "G3_OVERFLOW_X", "G3_CONTRAST", "G3_CJK_FONT"),
    "web-operate": ("G1_RUNTIME", "G1_CONTENT_PRESENT", "G1_MEDIA_CHARTS", "G2_INTERACTION", "G3_OVERFLOW_X", "G3_CONTRAST", "G3_CJK_FONT"),
}

WEIGHT_PROFILES: dict[str, dict[str, float]] = {
    "report": {
        "L1_contrast_readability": 15.0,
        "L1_typography_cjk": 15.0,
        "L1_layout_density": 15.0,
        "L1_anti_slop_fingerprint": 15.0,
        "L2_charts_evidence": 25.0,
        "L2_wide_composition": 15.0,
    },
    "ppt": {
        "L1_contrast_readability": 15.0,
        "L1_typography_font": 20.0,
        "L1_layout_rhythm": 15.0,
        "L1_content_honesty": 10.0,
        "L2_title_narrative": 25.0,
        "L2_bounds_render": 15.0,
    },
    "web-persuade": {
        "L1_contrast_readability": 15.0,
        "L1_typography_cjk": 15.0,
        "L1_layout_density": 15.0,
        "L1_anti_slop_fingerprint": 20.0,
        "L2_hero_first_fold": 20.0,
        "L2_media_integrity": 15.0,
    },
    "web-operate": {
        "L1_contrast_readability": 15.0,
        "L1_typography_cjk": 10.0,
        "L1_layout_density": 15.0,
        "L1_anti_slop_fingerprint": 10.0,
        "L2_interactive_state": 35.0,
        "L2_error_empty_resilience": 15.0,
    },
}


def _gate_to_ratio(g: GateResult | None) -> float:
    if g is None:
        return 0.0
    if g.status == "PASS":
        return 1.0
    if g.status == "WARN":
        return 0.65
    return 0.0


def score_sample(audit: SampleAudit) -> SampleAudit:
    by_id: dict[str, GateResult] = {g.gate_id: g for g in audit.gates}
    audit.fail_count = sum(1 for g in audit.gates if g.status == "FAIL")
    audit.warn_count = sum(1 for g in audit.gates if g.status == "WARN")
    audit.incomplete_count = sum(1 for g in audit.gates if g.status == "INCOMPLETE")

    blocking_blockers = [g for g in audit.gates if g.blocking and g.status in ("FAIL", "INCOMPLETE")]
    req_gates = REQUIRED_BLOCKING_GATES.get(audit.medium, ())
    missing_req = [gid for gid in req_gates if gid not in by_id or by_id[gid].status in ("FAIL", "INCOMPLETE")]

    audit.hard_pass = audit.exists and len(blocking_blockers) == 0 and len(missing_req) == 0

    weights = WEIGHT_PROFILES.get(audit.medium, WEIGHT_PROFILES["report"])
    breakdown: dict[str, float] = {}

    if audit.medium == "ppt":
        mapping = {
            "L1_contrast_readability": _gate_to_ratio(by_id.get("PPT_G3_FONT_FLOOR")),
            "L1_typography_font": _gate_to_ratio(by_id.get("PPT_G3_FONT_FAMILY")),
            "L1_layout_rhythm": _gate_to_ratio(by_id.get("PPT_G4_RHYTHM")),
            "L1_content_honesty": _gate_to_ratio(by_id.get("PPT_G1_CONTENT_HONESTY")),
            "L2_title_narrative": _gate_to_ratio(by_id.get("PPT_G2_TITLE_CHAIN")),
            "L2_bounds_render": min(_gate_to_ratio(by_id.get("PPT_G2_OVERFLOW")), _gate_to_ratio(by_id.get("PPT_G0_RENDER"))),
        }
    elif audit.medium == "web-operate":
        mapping = {
            "L1_contrast_readability": _gate_to_ratio(by_id.get("G3_CONTRAST")),
            "L1_typography_cjk": _gate_to_ratio(by_id.get("G3_CJK_FONT")),
            "L1_layout_density": _gate_to_ratio(by_id.get("G3_OVERFLOW_X")),
            "L1_anti_slop_fingerprint": _gate_to_ratio(by_id.get("G4_ANTI_SLOP")),
            "L2_interactive_state": _gate_to_ratio(by_id.get("G2_INTERACTION")),
            "L2_error_empty_resilience": _gate_to_ratio(by_id.get("G1_RUNTIME")),
        }
    elif audit.medium == "web-persuade":
        mapping = {
            "L1_contrast_readability": _gate_to_ratio(by_id.get("G3_CONTRAST")),
            "L1_typography_cjk": _gate_to_ratio(by_id.get("G3_CJK_FONT")),
            "L1_layout_density": _gate_to_ratio(by_id.get("G3_OVERFLOW_X")),
            "L1_anti_slop_fingerprint": _gate_to_ratio(by_id.get("G4_ANTI_SLOP")),
            "L2_hero_first_fold": _gate_to_ratio(by_id.get("G3_HERO_DENSITY")),
            "L2_media_integrity": _gate_to_ratio(by_id.get("G1_MEDIA_CHARTS")),
        }
    else:  # report
        mapping = {
            "L1_contrast_readability": _gate_to_ratio(by_id.get("G3_CONTRAST")),
            "L1_typography_cjk": _gate_to_ratio(by_id.get("G3_CJK_FONT")),
            "L1_layout_density": _gate_to_ratio(by_id.get("G3_HERO_DENSITY")),
            "L1_anti_slop_fingerprint": _gate_to_ratio(by_id.get("G4_ANTI_SLOP")),
            "L2_charts_evidence": _gate_to_ratio(by_id.get("G1_MEDIA_CHARTS")),
            "L2_wide_composition": _gate_to_ratio(by_id.get("G3_WIDE_VOID")),
        }

    total = 0.0
    for dim, w in weights.items():
        pts = round(w * mapping.get(dim, 0.0), 2)
        breakdown[dim] = pts
        total += pts

    audit.score_breakdown = breakdown
    audit.auto_score_100 = round(total, 1) if audit.hard_pass else 0.0
    return audit


def summarize_corpus(audits: list[SampleAudit]) -> dict[str, Any]:
    total = len(audits)
    passed = sum(1 for a in audits if a.hard_pass)
    by_medium: dict[str, dict[str, Any]] = {}
    for a in audits:
        m = by_medium.setdefault(a.medium, {"total": 0, "hard_pass": 0, "avg_score": 0.0, "scores": []})
        m["total"] += 1
        if a.hard_pass:
            m["hard_pass"] += 1
        m["scores"].append(a.auto_score_100)
    for m, info in by_medium.items():
        scores = info.pop("scores")
        info["avg_score"] = round(sum(scores) / len(scores), 1) if scores else 0.0

    gate_fail_counts: dict[str, int] = {}
    for a in audits:
        for g in a.gates:
            if g.status in ("FAIL", "INCOMPLETE"):
                k = f"{g.gate_id} ({g.status})"
                gate_fail_counts[k] = gate_fail_counts.get(k, 0) + 1

    return {
        "total_samples": total,
        "hard_pass_count": passed,
        "hard_pass_rate": round(passed / total, 3) if total else 0.0,
        "by_medium": by_medium,
        "top_failing_gates": sorted(gate_fail_counts.items(), key=lambda kv: -kv[1]),
    }
