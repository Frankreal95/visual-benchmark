from __future__ import annotations

import colorsys
import json
import math
import re
from pathlib import Path
from typing import Any

from .schema import GateResult, Medium, SampleAudit, StyleFingerprint

AI_CLICHE_PATTERNS = [
    "综上所述",
    "值得关注的是",
    "前景广阔",
    "巨大潜力",
    "Lorem ipsum",
    "Jane Doe",
    "Acme Corp",
    "Build the future of",
    "Scale without limits",
]

CJK_FONT_HINTS = (
    "pingfang",
    "noto sans sc",
    "noto serif sc",
    "noto sans cjk",
    "microsoft yahei",
    "hiragino",
    "source han",
    "stheiti",
    "songti",
    "kaiti",
    "heiti",
    "simsun",
    "simhei",
)

FINGERPRINTS_PATH = Path.home() / ".agents/skills/aesthetic-director/insights/style-fingerprints.jsonl"


def _parse_rgb(s: str) -> tuple[int, int, int, float] | None:
    if not s:
        return None
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)", s.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4)) if m.group(4) is not None else 1.0


def _composite_fg(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> tuple[int, int, int]:
    a = max(0.0, min(1.0, fg[3]))
    return (
        round(fg[0] * a + bg[0] * (1.0 - a)),
        round(fg[1] * a + bg[1] * (1.0 - a)),
        round(fg[2] * a + bg[2] * (1.0 - a)),
    )


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _hex_to_hue(hex_str: str) -> float | None:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return None
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    hue, _, _ = colorsys.rgb_to_hls(r, g, b)
    return round(hue * 360.0, 1)


def _hue_diff(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


def _luminance(r: int, g: int, b: int) -> float:
    def ch(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _contrast(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    l1, l2 = _luminance(*fg), _luminance(*bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _compare_fingerprint(fp: StyleFingerprint) -> StyleFingerprint:
    if not fp.accent_hex or not FINGERPRINTS_PATH.exists():
        return fp
    accent_hue = _hex_to_hue(fp.accent_hex)
    if accent_hue is None:
        return fp

    best_id = None
    best_diff = 999.0
    best_status = ""
    for line in FINGERPRINTS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        p_hue = row.get("primary_hue_deg")
        if p_hue is None:
            continue
        diff = _hue_diff(accent_hue, float(p_hue))
        if diff < best_diff:
            best_diff = diff
            best_id = row.get("id")
            best_status = row.get("status", "")
    if best_id:
        fp.nearest_known_id = best_id
        fp.hue_diff_deg = round(best_diff, 1)
        fp.similarity_note = f"最近指纹 {best_id} ({best_status}), hue_diff={best_diff:.1f}°"
    return fp


def _launch_browser(p: Any):
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        cache_dir = Path.home() / "Library/Caches/ms-playwright"
        if cache_dir.exists():
            shells = sorted(
                cache_dir.glob("chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell"),
                reverse=True,
            )
            for sh in shells:
                if sh.exists():
                    return p.chromium.launch(headless=True, executable_path=str(sh))
        return p.chromium.launch(headless=True, channel="chrome")


def audit_html_file(
    sample_id: str,
    title: str,
    medium: Medium,
    path: Path,
    shots_dir: Path,
    notes: str = "",
) -> SampleAudit:
    audit = SampleAudit(sample_id=sample_id, title=title, medium=medium, path=str(path), exists=path.exists(), notes=notes)
    if not path.exists():
        audit.gates.append(
            GateResult("G0_EXISTS", "文件存在性", "FAIL", True, f"路径不存在: {path}", fix_hint="检查语料路径或生成目标文件")
        )
        return audit

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        audit.gates.append(
            GateResult("G0_ENV", "Playwright 环境", "INCOMPLETE", True, f"Playwright 未安装: {exc}")
        )
        return audit

    shots_dir.mkdir(parents=True, exist_ok=True)
    shot_path = shots_dir / f"{sample_id}.png"

    console_errors: list[str] = []
    page_errors: list[str] = []
    dom_metrics: dict[str, Any] = {}
    interaction_metrics: dict[str, Any] = {}

    with sync_playwright() as p:
        try:
            browser = _launch_browser(p)
        except Exception as exc:
            audit.gates.append(GateResult("G0_ENV", "Chromium 浏览器启动", "INCOMPLETE", True, f"无法启动浏览器: {exc}"))
            return audit

        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        try:
            page.goto("file://" + str(path.resolve()), wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(1200)
        except Exception as exc:
            browser.close()
            audit.gates.append(GateResult("G1_RUNTIME", "页面加载与运行时", "FAIL", True, f"页面打开失败: {exc}"))
            return audit

        page.screenshot(path=str(shot_path), full_page=False)
        audit.screenshot_path = str(shot_path)

        # Scroll down gradually so lazy-rendered / IntersectionObserver charts & images paint
        page.evaluate(
            """async () => {
                const h = document.body.scrollHeight;
                for (let y = 0; y <= h; y += 700) {
                    window.scrollTo(0, y);
                    await new Promise(r => setTimeout(r, 120));
                }
                window.scrollTo(0, 0);
            }"""
        )
        page.wait_for_timeout(500)

        dom_metrics = page.evaluate(
            """() => {
            const vw = window.innerWidth, vh = window.innerHeight;
            const sw = document.documentElement.scrollWidth;
            const cw = document.documentElement.clientWidth;

            const isVisible = (el) => {
                const st = getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };

            const parseRgba = (s) => {
                const m = (s || '').match(/rgba?\\(\\s*(\\d+)\\s*,\\s*(\\d+)\\s*,\\s*(\\d+)(?:\\s*,\\s*([0-9.]+))?\\s*\\)/);
                if (!m) return null;
                return [parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10), m[4] !== undefined ? parseFloat(m[4]) : 1.0];
            };

            const resolveBg = (el) => {
                const layers = [];
                let cur = el;
                while (cur) {
                    const rgba = parseRgba(getComputedStyle(cur).backgroundColor);
                    if (rgba && rgba[3] > 0) {
                        layers.push(rgba);
                        if (rgba[3] >= 0.999) break;
                    }
                    cur = cur.parentElement;
                }
                // Composite from outermost (white page default) inward
                let r = 255, g = 255, b = 255;
                for (let i = layers.length - 1; i >= 0; i--) {
                    const [lr, lg, lb, la] = layers[i];
                    r = Math.round(lr * la + r * (1 - la));
                    g = Math.round(lg * la + g * (1 - la));
                    b = Math.round(lb * la + b * (1 - la));
                }
                return `rgb(${r}, ${g}, ${b})`;
            };

            // 1. Text & contrast sampling (skip 1-2 char decorative punctuation)
            const textSamples = [];
            const candidates = document.querySelectorAll('h1,h2,h3,p,li,td,th,a,button,.btn,.kpi,.badge');
            for (const el of candidates) {
                if (!isVisible(el)) continue;
                const txt = (el.innerText || '').trim();
                if (!txt || (txt.length <= 2 && /^[·•|\\-–—/\\\\]+$/.test(txt))) continue;
                const st = getComputedStyle(el);
                textSamples.push({
                    tag: el.tagName.toLowerCase(),
                    text: txt.slice(0, 30),
                    fg: st.color,
                    bg: resolveBg(el),
                    fontSize: parseFloat(st.fontSize) || 14,
                    fontWeight: parseInt(st.fontWeight, 10) || 400,
                    fontFamily: st.fontFamily || '',
                    fontStyle: st.fontStyle || 'normal',
                    hasCjk: /[\\u4e00-\\u9fff]/.test(txt)
                });
                if (textSamples.length >= 90) break;
            }

            // 2. Broken images, Canvas (16x16 grid distinct-color check), SVG graphics check
            const imgs = Array.from(document.querySelectorAll('img')).filter(isVisible);
            const brokenImgs = imgs.filter(img => !img.complete || img.naturalWidth === 0).map(img => img.src || img.alt || 'img');

            const canvases = Array.from(document.querySelectorAll('canvas')).filter(isVisible);
            let blankCanvases = 0;
            let unverifiedCanvases = 0;
            let largeNonEmptyCanvas = 0;
            for (const c of canvases) {
                const cr = c.getBoundingClientRect();
                if (c.width === 0 || c.height === 0) { blankCanvases++; continue; }
                try {
                    const ctx = c.getContext('2d');
                    if (!ctx) {
                        // Likely WebGL canvas - mark unverified for screenshot fallback
                        unverifiedCanvases++;
                        continue;
                    }
                    const colors = new Set();
                    let nonZeroAlpha = 0;
                    const steps = 16;
                    for (let ix = 1; ix < steps; ix++) {
                        for (let iy = 1; iy < steps; iy++) {
                            const x = Math.floor((c.width * ix) / steps);
                            const y = Math.floor((c.height * iy) / steps);
                            const d = ctx.getImageData(x, y, 1, 1).data;
                            if (d[3] > 0) {
                                nonZeroAlpha++;
                                colors.add((d[0] >> 3) + ',' + (d[1] >> 3) + ',' + (d[2] >> 3));
                            }
                        }
                    }
                    // Blank if completely transparent OR completely uniform solid fill (1 color)
                    if (nonZeroAlpha === 0 || colors.size < 2) blankCanvases++;
                    else if (cr.width >= 60 && cr.height >= 60) largeNonEmptyCanvas++;
                } catch (e) {
                    unverifiedCanvases++;
                }
            }

            const svgs = Array.from(document.querySelectorAll('svg')).filter(isVisible);
            let emptySvgs = 0;
            let largeNonEmptyMedia = largeNonEmptyCanvas;
            for (const img of imgs) {
                const r = img.getBoundingClientRect();
                if (img.complete && img.naturalWidth > 0 && r.width >= 60 && r.height >= 60) largeNonEmptyMedia++;
            }
            for (const s of svgs) {
                const r = s.getBoundingClientRect();
                if (r.width < 60 || r.height < 60) continue; // ignore small icons
                const primitives = s.querySelectorAll('path,rect,circle,line,polygon,polyline,ellipse,text').length;
                if (primitives === 0) emptySvgs++;
                else largeNonEmptyMedia++;
            }

            // 3. First fold visible text chars (clip-aware approximation via Range rect intersection)
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            let firstFoldChars = 0;
            let totalTextChars = 0;
            let inkLeftArea = 0, inkRightArea = 0, inkMaxRightEdge = 0;
            const range = document.createRange();
            let node;
            while ((node = walker.nextNode())) {
                const parent = node.parentElement;
                if (!parent || !isVisible(parent)) continue;
                const val = (node.nodeValue || '').trim();
                if (!val) continue;
                const cleanLen = val.replace(/\\s+/g, '').length;
                totalTextChars += cleanLen;
                range.selectNodeContents(node);
                const rects = range.getClientRects();
                for (const r of rects) {
                    if (r.width <= 0 || r.height <= 0) continue;
                    if (r.top < vh && r.bottom > 0) {
                        firstFoldChars += Math.round(cleanLen / Math.max(1, rects.length));
                    }
                    if (r.top >= 0 && r.top < 2600) {
                        inkMaxRightEdge = Math.max(inkMaxRightEdge, r.right);
                        const lo = Math.max(0, Math.min(r.right, vw * 0.52) - Math.max(r.left, 0));
                        const ro = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, vw * 0.55));
                        inkLeftArea += lo * r.height;
                        inkRightArea += ro * r.height;
                    }
                }
            }

            // Include visual ink of img/canvas/svg/table
            for (const vis of document.querySelectorAll('img, canvas, svg, table')) {
                if (!isVisible(vis)) continue;
                const r = vis.getBoundingClientRect();
                if (r.top >= 0 && r.top < 2600 && r.width >= 40 && r.height >= 40) {
                    inkMaxRightEdge = Math.max(inkMaxRightEdge, r.right);
                    const lo = Math.max(0, Math.min(r.right, vw * 0.52) - Math.max(r.left, 0));
                    const ro = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, vw * 0.55));
                    inkLeftArea += lo * Math.min(r.height, 500);
                    inkRightArea += ro * Math.min(r.height, 500);
                }
            }

            // 5. Anti-slop tells
            const sectionsCount = Math.max(1, document.querySelectorAll('section, .section, article').length);
            let eyebrowCount = 0;
            for (const el of document.querySelectorAll('span, div, p')) {
                if (!isVisible(el)) continue;
                const st = getComputedStyle(el);
                const fs = parseFloat(st.fontSize) || 16;
                const ls = parseFloat(st.letterSpacing) || 0;
                const t = (el.innerText || '').trim();
                if (t.length > 2 && t.length <= 40 && fs <= 13 && st.textTransform === 'uppercase' && ls >= 1.0) {
                    eyebrowCount++;
                }
            }

            const bodySt = getComputedStyle(document.body);
            const firstAccentEl = document.querySelector('a, button, .btn, .badge, [class*="accent"], [class*="primary"]');
            const accentColor = firstAccentEl ? getComputedStyle(firstAccentEl).backgroundColor : '';
            const accentTextColor = firstAccentEl ? getComputedStyle(firstAccentEl).color : '';
            const cardEl = document.querySelector('.card, section, article, button');
            const radiusPx = cardEl ? parseFloat(getComputedStyle(cardEl).borderRadius) || 0 : 0;

            return {
                vw, vh, scrollWidth: sw, clientWidth: cw,
                bodyText: (document.body.innerText || '').slice(0, 30000),
                totalTextChars,
                textSamples,
                imgCount: imgs.length,
                brokenImgs,
                canvasCount: canvases.length,
                blankCanvases,
                unverifiedCanvases,
                svgCount: svgs.length,
                emptySvgs,
                largeNonEmptyMedia,
                firstFoldChars,
                inkLeftArea: Math.round(inkLeftArea),
                inkRightArea: Math.round(inkRightArea),
                inkMaxRightEdge: Math.round(inkMaxRightEdge),
                sectionsCount,
                eyebrowCount,
                bodyBg: resolveBg(document.body),
                bodyFg: bodySt.color,
                bodyFont: bodySt.fontFamily,
                accentColor,
                accentTextColor,
                radiusPx,
                htmlSnippet: document.documentElement.innerHTML.slice(0, 40000)
            };
        }"""
        )

        # 6. Interactive controls test (lock initial elements with unique data-avb-ctrl-id to prevent DOM reorder drift)
        try:
            selector_str = (
                "button:visible, select:visible, [role='tab']:visible, [role='button']:visible, "
                "summary:visible, .chip:visible, .filter-btn:visible, "
                "input[type='search']:visible, input[type='text']:visible, input[type='checkbox']:visible, a[href^='#']:visible"
            )
            total_found = page.locator(selector_str).count()
            page.evaluate(
                """(sel) => {
                    const els = Array.from(document.querySelectorAll(sel));
                    // Filter visibility using same boundingBox/style rule
                    let idx = 0;
                    for (const e of els) {
                        const st = getComputedStyle(e);
                        const r = e.getBoundingClientRect();
                        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0 || r.width <= 0 || r.height <= 0) continue;
                        e.setAttribute('data-avb-ctrl-id', String(idx++));
                    }
                }""",
                "button, select, [role='tab'], [role='button'], summary, .chip, .filter-btn, input[type='search'], input[type='text'], input[type='checkbox'], a[href^='#']",
            )
            tagged_count = page.locator("[data-avb-ctrl-id]").count()
            total_found = tagged_count
            tested = 0
            changed = 0
            excluded_controls: list[str] = []
            dead_controls: list[str] = []
            click_errors: list[str] = []

            sig_expr = (
                "() => document.body.innerText.length + '|' + "
                "document.querySelectorAll('tr:not([style*=\"none\"]), .card:not([style*=\"none\"]), article:not([style*=\"none\"]), li:not([style*=\"none\"])').length + '|' + "
                "window.location.hash + '|' + Math.round(window.scrollY) + '|' + "
                "document.body.innerText.slice(0, 700)"
            )

            for idx in range(total_found):
                if medium != "web-operate" and tested >= 8:
                    break
                if tested >= 80:
                    break
                el = page.locator(f"[data-avb-ctrl-id='{idx}']").first
                try:
                    if el.count() == 0 or not el.is_visible():
                        continue
                    meta = el.evaluate(
                        """e => ({
                            tag: e.tagName.toLowerCase(),
                            label: (e.innerText || e.value || e.getAttribute('aria-label') || e.id || 'ctrl').trim().slice(0, 24),
                            isActive: e.classList.contains('active') || e.getAttribute('aria-selected') === 'true',
                            optCount: e.tagName.toLowerCase() === 'select' ? e.options.length : 0
                        })"""
                    )
                    if meta["tag"] == "select" and meta["optCount"] < 2:
                        excluded_controls.append(meta["label"])
                        continue

                    try:
                        el.scroll_into_view_if_needed(timeout=400)
                    except Exception:
                        pass
                    before_sig = page.evaluate(sig_expr)
                    if meta["tag"] == "input":
                        el_type = el.evaluate("e => (e.type || '').toLowerCase()")
                        if el_type == "checkbox":
                            el.click(timeout=500)
                        else:
                            el.fill("zzzz_nonexistent_query_999")
                    elif meta["tag"] == "select":
                        el.select_option(index=1)
                    else:
                        el.click(timeout=500)

                    page.wait_for_timeout(60)
                    after_sig = page.evaluate(sig_expr)
                    tested += 1
                    if after_sig != before_sig:
                        changed += 1
                    elif not meta["isActive"]:
                        dead_controls.append(meta["label"])
                except Exception as exc:
                    click_errors.append(str(exc)[:60])
                    continue

            eligible_controls = max(0, total_found - len(excluded_controls))
            interaction_metrics = {
                "controls_found": total_found,
                "eligible_controls": eligible_controls,
                "excluded_controls": excluded_controls,
                "tested": tested,
                "state_changed": changed,
                "dead_controls": dead_controls,
                "click_errors": click_errors,
            }
        except Exception as exc:
            interaction_metrics = {"controls_found": 0, "eligible_controls": 0, "excluded_controls": [], "tested": 0, "state_changed": 0, "dead_controls": [], "click_errors": [str(exc)]}

        browser.close()

    # G1_RUNTIME
    if page_errors or len(console_errors) > 3:
        audit.gates.append(
            GateResult("G1_RUNTIME", "运行时零 JS 异常", "FAIL", True, f"pageErrors={len(page_errors)}, consoleErrors={len(console_errors)}: {(page_errors + console_errors)[:2]}", fix_hint="修复页面运行时脚本错误")
        )
    elif console_errors:
        audit.gates.append(
            GateResult("G1_RUNTIME", "运行时零 JS 异常", "WARN", False, f"存在 {len(console_errors)} 条控制台错误: {console_errors[:2]}")
        )
    else:
        audit.gates.append(GateResult("G1_RUNTIME", "运行时零 JS 异常", "PASS", True, "零控制台或页面异常"))

    # G1_CONTENT_PRESENT
    total_chars = dom_metrics.get("totalTextChars", 0)
    large_media = dom_metrics.get("largeNonEmptyMedia", 0)
    if total_chars < 20 and large_media == 0:
        audit.gates.append(
            GateResult("G1_CONTENT_PRESENT", "最低可见内容门", "FAIL", True, f"页面近乎空白 (totalChars={total_chars}, largeMedia={large_media})", fix_hint="补齐真实文本或有效大尺寸媒体")
        )
    else:
        audit.gates.append(GateResult("G1_CONTENT_PRESENT", "最低可见内容门", "PASS", True, f"可见文本 {total_chars} 字符, 有效大图/图表 {large_media} 个"))

    # G1_MEDIA_CHARTS
    broken = dom_metrics.get("brokenImgs", [])
    blank_c = dom_metrics.get("blankCanvases", 0)
    empty_s = dom_metrics.get("emptySvgs", 0)
    unverified_c = dom_metrics.get("unverifiedCanvases", 0)
    if broken or blank_c > 0 or empty_s > 0:
        audit.gates.append(
            GateResult(
                "G1_MEDIA_CHARTS",
                "图片与图表非空渲染",
                "FAIL",
                True,
                f"破损图片={len(broken)}, 空白/单色Canvas={blank_c}/{dom_metrics.get('canvasCount', 0)}, 空SVG={empty_s}",
                {"broken_imgs": len(broken), "blank_canvases": blank_c, "empty_svgs": empty_s},
                fix_hint="修复破损图片、空白 Canvas 或空 SVG 容器",
            )
        )
    elif unverified_c > 0:
        audit.gates.append(
            GateResult("G1_MEDIA_CHARTS", "图片与图表非空渲染", "INCOMPLETE", True, f"{unverified_c} 个 WebGL/跨域 Canvas 无法做像素级读取验证")
        )
    else:
        audit.gates.append(
            GateResult(
                "G1_MEDIA_CHARTS",
                "图片与图表非空渲染",
                "PASS",
                True,
                f"图片 {dom_metrics.get('imgCount', 0)}、Canvas {dom_metrics.get('canvasCount', 0)}、SVG {dom_metrics.get('svgCount', 0)} 均非空渲染",
            )
        )

    # G1_TEXT_HONESTY
    body_text = dom_metrics.get("bodyText", "")
    hits = [pat for pat in AI_CLICHE_PATTERNS if pat.lower() in body_text.lower()]
    if hits:
        audit.gates.append(GateResult("G1_TEXT_HONESTY", "无 AI 套词与假占位", "WARN", False, f"命中套词/占位: {hits}"))
    else:
        audit.gates.append(GateResult("G1_TEXT_HONESTY", "无 AI 套词与假占位", "PASS", False, "未命中常见 AI 套词/假占位"))

    # G2_INTERACTION
    tested = interaction_metrics.get("tested", 0)
    changed = interaction_metrics.get("state_changed", 0)
    dead = interaction_metrics.get("dead_controls", [])
    click_errs = interaction_metrics.get("click_errors", [])
    if medium == "web-operate":
        if tested == 0 and not click_errs:
            audit.gates.append(
                GateResult("G2_INTERACTION", "工作台真交互状态变化", "FAIL", True, "web-operate 页面未发现可测试的可见交互控件", interaction_metrics)
            )
        elif changed == 0 or len(dead) > 0 or len(click_errs) > 0:
            audit.gates.append(
                GateResult(
                    "G2_INTERACTION",
                    "工作台真交互状态变化",
                    "FAIL",
                    True,
                    f"测试 {tested}/{interaction_metrics.get('controls_found', tested)} 个控件，状态变化 {changed} 个，死控件: {dead}，点击异常: {click_errs[:2]}",
                    interaction_metrics,
                    fix_hint="修复无响应或被遮挡无法点击的交互控件",
                )
            )
        elif interaction_metrics.get("eligible_controls", 0) > tested:
            audit.gates.append(
                GateResult(
                    "G2_INTERACTION",
                    "工作台真交互状态变化",
                    "INCOMPLETE",
                    True,
                    f"符合条件的控件总数 {interaction_metrics.get('eligible_controls')} 超过单页测试上限，仅测 {tested} 个",
                    interaction_metrics,
                )
            )
        else:
            audit.gates.append(
                GateResult("G2_INTERACTION", "工作台真交互状态变化", "PASS", True, f"测试 {tested} 个控件，{changed} 个引起可见 DOM 状态变化，无死控件", interaction_metrics)
            )
    else:
        status = "PASS" if (tested == 0 or (changed > 0 and len(dead) == 0)) else "WARN"
        audit.gates.append(GateResult("G2_INTERACTION", "交互控件状态响应", status, False, f"发现 {tested} 个控件，状态变化 {changed} 个", interaction_metrics))

    # G3_OVERFLOW_X
    sw, cw = dom_metrics.get("scrollWidth", 0), dom_metrics.get("clientWidth", 0)
    if sw > cw + 6:
        audit.gates.append(GateResult("G3_OVERFLOW_X", "桌面视口零横向溢出", "FAIL", True, f"scrollWidth={sw} > clientWidth={cw}"))
    else:
        audit.gates.append(GateResult("G3_OVERFLOW_X", "桌面视口零横向溢出", "PASS", True, f"scrollWidth={sw} <= clientWidth={cw}"))

    # G3_CONTRAST (alpha-composited, WCAG 24px / 18.67px bold large text)
    low_contrast = []
    measured_count = 0
    for s in dom_metrics.get("textSamples", []):
        fg_rgba = _parse_rgb(s["fg"])
        bg_rgba = _parse_rgb(s["bg"])
        if not fg_rgba or not bg_rgba:
            continue
        measured_count += 1
        fg_rgb = _composite_fg(fg_rgba, bg_rgba)
        ratio = _contrast(fg_rgb, bg_rgba[:3])
        is_large = s["fontSize"] >= 24.0 or (s["fontSize"] >= 18.67 and s["fontWeight"] >= 700)
        threshold = 3.0 if is_large else 4.5
        if ratio < threshold:
            low_contrast.append({"text": s["text"], "ratio": round(ratio, 2), "need": threshold, "fg": s["fg"], "bg": s["bg"]})

    if measured_count == 0:
        audit.gates.append(GateResult("G3_CONTRAST", "WCAG AA 对比度", "INCOMPLETE", True, "未采样到可解析颜色的文本节点（零文字或无可测量样本）"))
    elif len(low_contrast) >= 3 or (measured_count > 0 and (len(low_contrast) / measured_count) > 0.15):
        audit.gates.append(
            GateResult("G3_CONTRAST", "WCAG AA 对比度", "FAIL", True, f"{len(low_contrast)}/{measured_count} 处文本低于 AA 线，示例: {low_contrast[:2]}")
        )
    elif low_contrast:
        audit.gates.append(GateResult("G3_CONTRAST", "WCAG AA 对比度", "WARN", False, f"发现 {len(low_contrast)} 处轻微低对比度: {low_contrast[:1]}"))
    else:
        audit.gates.append(GateResult("G3_CONTRAST", "WCAG AA 对比度", "PASS", True, f"实测 {measured_count} 处文本全部符合 WCAG AA"))

    # G3_CJK_FONT (consistent with fingerprint.cjk_font_present)
    cjk_samples = [s for s in dom_metrics.get("textSamples", []) if s.get("hasCjk")]
    pseudo_italic = [s for s in cjk_samples if s.get("fontStyle") == "italic"]
    missing_cjk_stack = [s for s in cjk_samples if not any(h in s.get("fontFamily", "").lower() for h in CJK_FONT_HINTS)]
    cjk_ok = len(cjk_samples) == 0 or len(missing_cjk_stack) <= len(cjk_samples) * 0.5
    if pseudo_italic:
        audit.gates.append(GateResult("G3_CJK_FONT", "中文排版与字体回退", "FAIL", True, f"发现 {len(pseudo_italic)} 处中文伪斜体"))
    elif not cjk_ok:
        audit.gates.append(GateResult("G3_CJK_FONT", "中文排版与字体回退", "WARN", False, f"{len(missing_cjk_stack)}/{len(cjk_samples)} 处中文节点缺少显式 CJK 回退栈"))
    else:
        audit.gates.append(GateResult("G3_CJK_FONT", "中文排版与字体回退", "PASS", True, f"中文节点 {len(cjk_samples)} 处无伪斜体且字体栈正常"))

    # G3_WIDE_VOID (true ink bounding box via Range + visual elements)
    la, ra = dom_metrics.get("inkLeftArea", 0), dom_metrics.get("inkRightArea", 0)
    max_r = dom_metrics.get("inkMaxRightEdge", 0)
    if medium == "report":
        if la < 5000 and ra < 5000:
            audit.gates.append(GateResult("G3_WIDE_VOID", "宽版构图均衡（禁右半死白）", "INCOMPLETE", True, f"未能测得足够文本/图形墨迹面积 (inkLeft={la}, inkRight={ra})"))
        elif ra < la * 0.25 or max_r < 1030:
            audit.gates.append(
                GateResult(
                    "G3_WIDE_VOID",
                    "宽版构图均衡（禁右半死白）",
                    "FAIL",
                    True,
                    f"1440px 视口真实墨迹右半区覆盖不足: inkLeft={la}, inkRight={ra}, inkMaxRight={max_r}px",
                    {"ink_left": la, "ink_right": ra, "ink_max_right": max_r},
                    fix_hint="勿将正文墨迹锁死在左侧窄列，改用居中排版或右侧配图表/批注卡",
                )
            )
        else:
            audit.gates.append(
                GateResult("G3_WIDE_VOID", "宽版构图均衡（禁右半死白）", "PASS", True, f"真实墨迹左右均衡 (inkLeft={la}, inkRight={ra}, inkMaxRight={max_r}px)")
            )
    else:
        audit.gates.append(GateResult("G3_WIDE_VOID", "宽版构图均衡", "PASS", False, f"inkLeft={la}, inkRight={ra}, inkMaxRight={max_r}px"))

    # G3_HERO_DENSITY
    ff_chars = dom_metrics.get("firstFoldChars", 0)
    if ff_chars > 900 and medium in ("report", "web-persuade"):
        audit.gates.append(GateResult("G3_HERO_DENSITY", "首屏可见字数上限", "WARN", False, f"首屏剥标签可见字符数偏高: {ff_chars} 字（建议 <=900）"))
    else:
        audit.gates.append(GateResult("G3_HERO_DENSITY", "首屏可见字数上限", "PASS", False, f"首屏可见字符数: {ff_chars}"))

    # G4_ANTI_SLOP
    eyebrows = dom_metrics.get("eyebrowCount", 0)
    secs = dom_metrics.get("sectionsCount", 1)
    eyebrow_limit = math.ceil(secs / 3)
    html_snip = dom_metrics.get("htmlSnippet", "").lower()
    has_purple_slop = any(k in html_snip for k in ("#6366f1", "#8b5cf6", "#a855f7", "bg-indigo-", "bg-purple-"))
    if has_purple_slop or (eyebrows > eyebrow_limit and eyebrows > 4):
        audit.gates.append(GateResult("G4_ANTI_SLOP", "反 AI 模板机械门", "WARN", False, f"eyebrows={eyebrows} (上限 {eyebrow_limit}), purple_gradient_tell={has_purple_slop}"))
    else:
        audit.gates.append(GateResult("G4_ANTI_SLOP", "反 AI 模板机械门", "PASS", False, f"eyebrows={eyebrows}/{eyebrow_limit}, 无默认紫渐变套路"))

    # Fingerprint extraction
    bg_rgb = _parse_rgb(dom_metrics.get("bodyBg", ""))
    fg_rgb = _parse_rgb(dom_metrics.get("bodyFg", ""))
    acc_rgb = _parse_rgb(dom_metrics.get("accentColor", "")) or _parse_rgb(dom_metrics.get("accentTextColor", ""))
    fp = StyleFingerprint(
        bg_hex=_rgb_to_hex(bg_rgb[:3]) if bg_rgb else None,
        text_hex=_rgb_to_hex(fg_rgb[:3]) if fg_rgb else None,
        accent_hex=_rgb_to_hex(acc_rgb[:3]) if acc_rgb else None,
        primary_font=dom_metrics.get("bodyFont", "").split(",")[0].strip().strip("'\""),
        cjk_font_present=cjk_ok,
        radius_px=dom_metrics.get("radiusPx"),
    )
    audit.fingerprint = _compare_fingerprint(fp)
    return audit
