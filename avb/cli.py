from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from .brief_helper import render_brief
from .dashboard import build_dashboard_html
from .gates_html import audit_html_file
from .gates_pptx import audit_pptx_file
from .scoring import REQUIRED_BLOCKING_GATES, score_sample, summarize_corpus


def _run_single(path: Path, medium: str, shots_dir: Path, font_floor: str, sample_id: str, title: str, notes: str = ""):
    if path.suffix.lower() == ".pptx" or medium == "ppt":
        audit = audit_pptx_file(sample_id, title, path, shots_dir, font_floor_mode=font_floor, notes=notes)
    else:
        audit = audit_html_file(sample_id, title, medium, path, shots_dir, notes=notes)  # type: ignore[arg-type]
    return score_sample(audit)


def cmd_check(args: argparse.Namespace) -> int:
    target = Path(args.file).expanduser().resolve()
    out_dir = Path(args.out).expanduser().resolve()
    shots_dir = out_dir / "shots"
    audit = _run_single(target, args.medium, shots_dir, args.font_floor, target.stem, target.name)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "check_result.json").write_text(json.dumps(audit.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[{audit.sample_id}] medium={audit.medium} hard_pass={audit.hard_pass} score={audit.auto_score_100}")
    for g in audit.gates:
        print(f"  - {g.gate_id}: {g.status} | {g.evidence}")
    if audit.hard_pass:
        return 0
    return 2 if audit.incomplete_count > 0 and audit.fail_count == 0 else 1


def format_summary_markdown(audits: list, summary: dict) -> str:
    md_lines = [
        "# AVB 真实历史项目评测报告",
        "",
        f"- 样本总数：{summary['total_samples']}",
        f"- L0 硬门全过：{summary['hard_pass_count']} / {summary['total_samples']} ({summary['hard_pass_rate']*100:.1f}%)",
        "",
        "## 各样本明细",
        "| ID | 媒介 | 裁定状态 | 代理分 | 失败 | 未测 | 警告 | 关键问题 |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    for a in audits:
        by_id = {g.gate_id: g for g in a.gates}
        issues = [f"{g.gate_id}({g.status})" for g in a.gates if g.status in ("FAIL", "INCOMPLETE")]
        for req_id in REQUIRED_BLOCKING_GATES.get(a.medium, ()):
            if req_id not in by_id:
                issues.append(f"MISSING_REQUIRED_GATE({req_id})")
        if a.hard_pass:
            verdict = "PASS"
        elif a.fail_count == 0 and a.incomplete_count > 0 and not any(x.startswith("MISSING_REQUIRED_GATE") for x in issues):
            verdict = "INCOMPLETE"
        else:
            verdict = "BLOCKED"
        md_lines.append(
            f"| `{a.sample_id}` | {a.medium} | {verdict} | {a.auto_score_100:.1f} | {a.fail_count} | {a.incomplete_count} | {a.warn_count} | {', '.join(issues) or '-'} |"
        )
    return "\n".join(md_lines) + "\n"


def cmd_run(args: argparse.Namespace) -> int:
    corpus_path = Path(args.corpus).expanduser().resolve()
    out_dir = Path(args.out).expanduser().resolve()
    shots_dir = out_dir / "shots"
    data = yaml.safe_load(corpus_path.read_text(encoding="utf-8")) or {}
    samples = data.get("samples", [])

    audits = []
    for item in samples:
        a = _run_single(
            Path(item["path"]).expanduser(),
            item["medium"],
            shots_dir,
            item.get("font_floor_mode", "read"),
            item["id"],
            item.get("title", item["id"]),
            item.get("notes", ""),
        )
        audits.append(a)

    summary = summarize_corpus(audits)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps({"summary": summary, "samples": [a.to_dict() for a in audits]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (out_dir / "summary.md").write_text(format_summary_markdown(audits, summary), encoding="utf-8")

    dash_path = build_dashboard_html(audits, summary, out_dir / "benchmark_dashboard.html")
    print(json.dumps({"summary": summary, "dashboard": str(dash_path)}, ensure_ascii=False))
    return 0


def cmd_brief(args: argparse.Namespace) -> int:
    print(render_brief(args.medium, args.goal, direction=args.direction))
    return 0


def cmd_doctor(_args: argparse.Namespace) -> int:
    import importlib
    import shutil

    checks: list[tuple[str, bool, str]] = []
    py_ok = sys.version_info >= (3, 10)
    checks.append(("python>=3.10", py_ok, sys.version.split()[0]))

    for mod in ("playwright", "pptx", "yaml", "PIL"):
        try:
            importlib.import_module(mod)
            checks.append((f"module:{mod}", True, "installed"))
        except Exception as exc:
            checks.append((f"module:{mod}", False, str(exc)))

    pw_ok = False
    pw_msg = "not checked"
    try:
        from playwright.sync_api import sync_playwright
        from .gates_html import _launch_browser

        with sync_playwright() as p:
            b = _launch_browser(p)
            b.close()
        pw_ok = True
        pw_msg = "chromium launch ok"
    except Exception as exc:
        pw_msg = f"{exc} (run: python3 -m playwright install chromium)"
    checks.append(("playwright:chromium", pw_ok, pw_msg))

    soffice = shutil.which("soffice") or ("/Applications/LibreOffice.app/Contents/MacOS/soffice" if Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").exists() else "")
    checks.append(("binary:soffice (PPTX)", bool(soffice), soffice or "missing (optional for --medium ppt; brew install --cask libreoffice)"))

    pdftoppm = shutil.which("pdftoppm") or ""
    checks.append(("binary:pdftoppm (PPTX)", bool(pdftoppm), pdftoppm or "missing (optional for --medium ppt; brew install poppler)"))

    core_ok = True
    for name, ok, detail in checks:
        tag = "PASS" if ok else ("WARN" if "(optional" in detail else "FAIL")
        print(f"[{tag}] {name:24s} -> {detail}")
        if tag == "FAIL":
            core_ok = False
    return 0 if core_ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="avb", description="Aesthetic Visual Benchmark CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Check a single HTML or PPTX deliverable")
    p_check.add_argument("file")
    p_check.add_argument("--medium", choices=["report", "ppt", "web-persuade", "web-operate"], required=True)
    p_check.add_argument("--font-floor", choices=["talk", "read"], default="read")
    p_check.add_argument("--out", default="runs/single_check")
    p_check.set_defaults(func=cmd_check)

    p_run = sub.add_parser("run", help="Run benchmark over a corpus.yaml")
    p_run.add_argument("--corpus", default="corpus.yaml")
    p_run.add_argument("--out", default="runs/latest")
    p_run.set_defaults(func=cmd_run)

    p_brief = sub.add_parser("brief", help="Generate anti-slop brief template for a medium")
    p_brief.add_argument("--medium", choices=["report", "ppt", "web-persuade", "web-operate"], required=True)
    p_brief.add_argument("--direction", default="", help="Optional direction id from dashboard selector")
    p_brief.add_argument("--goal", default="[填写本次交付目标]")
    p_brief.set_defaults(func=cmd_brief)

    p_doc = sub.add_parser("doctor", help="Check Python, Playwright Chromium, LibreOffice & poppler readiness")
    p_doc.set_defaults(func=cmd_doctor)

    ns = ap.parse_args(argv)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())
