from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

GateStatus = Literal["PASS", "FAIL", "WARN", "INCOMPLETE"]
Medium = Literal["report", "ppt", "web-persuade", "web-operate"]


@dataclass
class GateResult:
    gate_id: str
    title: str
    status: GateStatus
    blocking: bool
    evidence: str
    metrics: dict[str, Any] = field(default_factory=dict)
    fix_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StyleFingerprint:
    bg_hex: str | None = None
    text_hex: str | None = None
    accent_hex: str | None = None
    primary_font: str = ""
    cjk_font_present: bool = False
    radius_px: float | None = None
    nearest_known_id: str | None = None
    hue_diff_deg: float | None = None
    similarity_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SampleAudit:
    sample_id: str
    title: str
    medium: Medium
    path: str
    exists: bool
    gates: list[GateResult] = field(default_factory=list)
    hard_pass: bool = False
    incomplete_count: int = 0
    fail_count: int = 0
    warn_count: int = 0
    auto_score_100: float = 0.0
    score_breakdown: dict[str, float] = field(default_factory=dict)
    fingerprint: StyleFingerprint = field(default_factory=StyleFingerprint)
    screenshot_path: str = ""
    contact_sheet_path: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d
