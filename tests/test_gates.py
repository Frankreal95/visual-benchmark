from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

from avb.brief_helper import render_brief
from avb.gates_html import audit_html_file
from avb.gates_pptx import audit_pptx_file
from avb.schema import GateResult, SampleAudit
from avb.scoring import score_sample


def _gate(audit, gid: str):
    return next(g for g in audit.gates if g.gate_id == gid)


def test_mutant_incomplete_gate_blocks_hard_pass():
    a = SampleAudit(
        sample_id="missing_env",
        title="Missing Env",
        medium="report",
        path="/tmp/x.html",
        exists=True,
        gates=[GateResult("G0_ENV", "Playwright 环境", "INCOMPLETE", True, "Playwright 未安装")],
    )
    s = score_sample(a)
    assert not s.hard_pass
    assert s.auto_score_100 == 0.0


def test_mutant_blank_html_fails_content_present(tmp_path: Path):
    html = tmp_path / "empty.html"
    html.write_text("<!DOCTYPE html><html><body></body></html>", encoding="utf-8")
    a = score_sample(audit_html_file("empty", "Empty", "report", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G1_CONTENT_PRESENT").status == "FAIL"


def test_mutant_dead_interaction_fails_operate(tmp_path: Path):
    html = tmp_path / "dead.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <button id="f1">筛选</button>
        <div id="count">显示 0 / 0 条</div>
        <div class="card">Item A</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("dead", "Dead UI", "web-operate", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "FAIL"
    assert a.auto_score_100 == 0.0


def test_mutant_partial_dead_control_fails_operate(tmp_path: Path):
    html = tmp_path / "partial_dead.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <button id="live" onclick="document.getElementById('out').textContent='已切换'">活按钮</button>
        <button id="dead">死筛选</button>
        <div id="out">初始</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("pd", "Partial Dead", "web-operate", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "FAIL"


def test_control_live_interaction_passes_operate(tmp_path: Path):
    html = tmp_path / "live.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <button id="f1" onclick="document.getElementById('count').textContent='显示 1 / 2 条';document.getElementById('b').style.display='none'">仅看高优</button>
        <div id="count">显示 2 / 2 条</div>
        <div id="a" class="card">Item A</div>
        <div id="b" class="card">Item B</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("live", "Live UI", "web-operate", html, tmp_path / "shots"))
    assert a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "PASS"
    assert a.auto_score_100 > 80.0


def test_mutant_low_contrast_and_20px_threshold_fail(tmp_path: Path):
    # 20px normal text with ratio ~3.5:1 must FAIL under WCAG 24px large-text rule
    html = tmp_path / "low_contrast.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#ffffff">
        <p style="color:#888888;font-size:20px">二十像素正文对比度不足测试一</p>
        <p style="color:#888888;font-size:20px">二十像素正文对比度不足测试二</p>
        <p style="color:#888888;font-size:20px">二十像素正文对比度不足测试三</p>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("lc", "Low Contrast 20px", "report", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G3_CONTRAST").status == "FAIL"


def test_mutant_fullwidth_section_narrow_text_fails_wide_void(tmp_path: Path):
    # Full-width section wrapper, but text ink locked inside left 560px
    html = tmp_path / "wide_void_fullsec.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="margin:0;font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <section style="width:100%;padding:24px">
          <div style="width:520px">
            <h1>满宽容器内的窄栏左挤正文</h1>
            <p>这段文字虽然包在 width:100% 的 section 里，但真实文本墨迹被限制在左侧 520px，1440px 屏幕右侧全是死白。</p>
            <p>第二段依然挤在左边，没有任何右侧图表或批注栏，必须被真实墨迹检测拦住。</p>
          </div>
        </section>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("wv", "Wide Void FullSec", "report", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G3_WIDE_VOID").status == "FAIL"


def test_mutant_solid_white_canvas_and_empty_svg_fail(tmp_path: Path):
    html = tmp_path / "solid_canvas.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <h1>纯白假填充 Canvas 与空 SVG 测试</h1>
        <canvas id="c1" width="400" height="240"></canvas>
        <svg width="300" height="200"></svg>
        <script>
          const ctx = document.getElementById('c1').getContext('2d');
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, 400, 240);
        </script>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("sc", "Solid Canvas", "report", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G1_MEDIA_CHARTS").status == "FAIL"


def test_mutant_pptx_repeated_header_and_tiny_5pt_fail(tmp_path: Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for i in range(3):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        hdr = slide.shapes.add_textbox(Inches(0.5), Inches(0.2), Inches(4.0), Inches(0.4))
        r_hdr = hdr.text_frame.paragraphs[0].add_run()
        r_hdr.text = "QUARTERLY BRIEF · 2026"
        r_hdr.font.size = Pt(11)

        body = slide.shapes.add_textbox(Inches(10.5), Inches(2.5), Inches(4.0), Inches(2.0))
        r_b = body.text_frame.paragraphs[0].add_run()
        r_b.text = f"极小 5pt 越界文本 {i}"
        r_b.font.size = Pt(5)

    p_path = tmp_path / "bad_header.pptx"
    prs.save(p_path)
    a = score_sample(audit_pptx_file("bad_ppt", "Bad PPT", p_path, tmp_path / "shots", font_floor_mode="talk"))
    assert not a.hard_pass
    assert _gate(a, "PPT_G2_OVERFLOW").status == "FAIL"
    assert _gate(a, "PPT_G3_FONT_FLOOR").status == "FAIL"
    assert _gate(a, "PPT_G2_TITLE_CHAIN").status == "FAIL"


def test_regression_punctuation_skip_in_p_vs_real_text(tmp_path: Path):
    # <p>·</p> is skipped as punctuation, but meaningful short <p>低</p> with same color triggers FAIL
    html_punct = tmp_path / "punct_only.html"
    html_punct.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p style="color:#cccccc">·</p>
        <p style="color:#111111">正常对比度主段落文本，确保内容门通过。</p>
        </body></html>""",
        encoding="utf-8",
    )
    a1 = score_sample(audit_html_file("p1", "Punct Skip", "report", html_punct, tmp_path / "shots"))
    assert _gate(a1, "G3_CONTRAST").status == "PASS"

    html_real = tmp_path / "real_low.html"
    html_real.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff">
        <p style="color:#cccccc">低对比度</p>
        <p style="color:#cccccc">依然太淡</p>
        <p style="color:#cccccc">不可读文本</p>
        </body></html>""",
        encoding="utf-8",
    )
    a2 = score_sample(audit_html_file("p2", "Real Low", "report", html_real, tmp_path / "shots"))
    assert _gate(a2, "G3_CONTRAST").status == "FAIL"


def test_regression_select_control(tmp_path: Path):
    html = tmp_path / "select_ui.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>按站点筛选市场数据结果，当前展示如下：</p>
        <select id="sel" onchange="document.getElementById('out').textContent=this.value">
          <option value="all">全部</option>
          <option value="mx">墨西哥</option>
        </select>
        <div id="out">all</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("sel", "Select UI", "web-operate", html, tmp_path / "shots"))
    assert a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "PASS"


def test_brief_direction_differentiation():
    b_house = render_brief("report", "测试", direction="research-house")
    b_warm = render_brief("report", "测试", direction="editorial-warm")
    assert "McKinsey" not in b_warm
    assert "#2251ff" in b_house
    assert "#fbf9f3" in b_warm


def test_incomplete_consistency_cli_and_dashboard(tmp_path: Path):
    from avb.dashboard import build_dashboard_html
    from avb.scoring import summarize_corpus

    a = score_sample(
        SampleAudit(
            sample_id="ppt_no_lo",
            title="PPT No LO",
            medium="ppt",
            path="/tmp/x.pptx",
            exists=True,
            gates=[
                GateResult("PPT_G0_RENDER", "PPT 真机渲染", "INCOMPLETE", True, "缺少 LibreOffice"),
                GateResult("PPT_G2_TITLE_CHAIN", "标题链", "PASS", True, "ok"),
                GateResult("PPT_G2_OVERFLOW", "越界", "PASS", True, "ok"),
                GateResult("PPT_G3_FONT_FLOOR", "字号", "PASS", True, "ok"),
            ],
        )
    )
    assert not a.hard_pass
    assert a.auto_score_100 == 0.0
    assert a.incomplete_count == 1
    dash = build_dashboard_html([a], summarize_corpus([a]), tmp_path / "dash.html")
    txt = dash.read_text(encoding="utf-8")
    assert "INCOMPLETE (1 未测)" in txt
    assert 'data-status="incomplete"' in txt
    assert "BLOCKED (0 FAIL)" not in txt


def test_mutant_tiny_empty_svg_persuade_fails(tmp_path: Path):
    html = tmp_path / "tiny_svg.html"
    html.write_text(
        """<!DOCTYPE html><html><body><svg width="24" height="24"></svg></body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("tsvg", "Tiny Empty SVG", "web-persuade", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G1_CONTENT_PRESENT").status == "FAIL"


def test_mutant_semitransparent_bg_layer_contrast_fails(tmp_path: Path):
    # White text on rgba(255,255,255,0.5) over black parent -> actual gray bg (#808080), ratio ~3.95 < 4.5
    html = tmp_path / "alpha_bg.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="background:#000000;font-family:'PingFang SC',sans-serif">
        <div style="background:rgba(255,255,255,0.5)">
          <p style="color:#ffffff">半透明背景层叠加导致对比度不足一</p>
          <p style="color:#ffffff">半透明背景层叠加导致对比度不足二</p>
          <p style="color:#ffffff">半透明背景层叠加导致对比度不足三</p>
        </div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("abg", "Alpha BG", "report", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G3_CONTRAST").status == "FAIL"


def test_mutant_occluded_button_fails_operate(tmp_path: Path):
    html = tmp_path / "occluded.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>正文内容说明文字，确保最低内容门通过。</p>
        <div style="position:relative">
          <button id="b1" onclick="document.getElementById('out').textContent='ok'">被遮挡按钮</button>
          <div style="position:absolute;inset:0;background:rgba(0,0,0,0.01)"></div>
        </div>
        <div id="out">init</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("occ", "Occluded Btn", "web-operate", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "FAIL"


def test_mutant_tiny_canvas_persuade_fails(tmp_path: Path):
    html = tmp_path / "tiny_canvas.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>OK</p>
        <canvas id="c1" width="24" height="24"></canvas>
        <script>
          const ctx = document.getElementById('c1').getContext('2d');
          ctx.fillStyle = '#000'; ctx.fillRect(0, 0, 12, 24);
          ctx.fillStyle = '#fff'; ctx.fillRect(12, 0, 12, 24);
        </script>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("tcanv", "Tiny Canvas", "web-persuade", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G1_CONTENT_PRESENT").status == "FAIL"


def test_mutant_35_buttons_31st_dead_fails_operate(tmp_path: Path):
    btns = [
        f'<button onclick="document.getElementById(\'out\').textContent=\'b{i}\'">B{i}</button>'
        for i in range(30)
    ]
    btns.append('<button id="dead31">Dead31</button>')
    btns.extend(
        f'<button onclick="document.getElementById(\'out\').textContent=\'b{i}\'">B{i}</button>'
        for i in range(31, 35)
    )
    html = tmp_path / "many_btns_35.html"
    html.write_text(
        f"""<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>35 按钮全量覆盖回归测试页面。</p>
        {''.join(btns)}
        <div id="out">init</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("mbtns", "35 Buttons", "web-operate", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "FAIL"
    assert _gate(a, "G2_INTERACTION").metrics["tested"] == 35


def test_mutant_85_controls_incomplete_and_dead_fail(tmp_path: Path):
    # Case 1: 85 live buttons -> hits 80 cap -> INCOMPLETE blocking
    live_85 = "\n".join(
        f'<button onclick="document.getElementById(\'out\').textContent=\'b{i}\'">B{i}</button>'
        for i in range(85)
    )
    h1 = tmp_path / "live85.html"
    h1.write_text(
        f"""<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>85 控件超限测试。</p>{live_85}<div id="out">init</div></body></html>""",
        encoding="utf-8",
    )
    a1 = score_sample(audit_html_file("l85", "85 Live", "web-operate", h1, tmp_path / "shots"))
    assert not a1.hard_pass
    assert _gate(a1, "G2_INTERACTION").status == "INCOMPLETE"

    # Case 2: 85 buttons with #50 dead -> caught as FAIL
    btns_dead50 = [
        ('<button id="dead50">Dead50</button>' if i == 49 else f'<button onclick="document.getElementById(\'out\').textContent=\'b{i}\'">B{i}</button>')
        for i in range(85)
    ]
    h2 = tmp_path / "dead50_85.html"
    h2.write_text(
        f"""<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>85 控件第 50 个死按钮测试。</p>{''.join(btns_dead50)}<div id="out">init</div></body></html>""",
        encoding="utf-8",
    )
    a2 = score_sample(audit_html_file("d50", "85 Dead50", "web-operate", h2, tmp_path / "shots"))
    assert not a2.hard_pass
    assert _gate(a2, "G2_INTERACTION").status == "FAIL"


def test_mutant_dom_reorder_does_not_skip_dead_control(tmp_path: Path):
    # Clicking first button prepends a new button at top of container; 2nd dead button must still be tested & caught
    html = tmp_path / "reorder.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <p>DOM 头部动态插入回归测试。</p>
        <div id="box">
          <button id="b1" onclick="const n=document.createElement('button');n.textContent='New';document.getElementById('box').prepend(n);document.getElementById('out').textContent='added';">插入</button>
          <button id="b2_dead">死按钮</button>
        </div>
        <div id="out">init</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("reord", "DOM Reorder", "web-operate", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G2_INTERACTION").status == "FAIL"
    assert "死按钮" in _gate(a, "G2_INTERACTION").metrics["dead_controls"]


def test_cli_summary_reports_missing_required_gate_alongside_other_fail(tmp_path: Path):
    from avb.cli import format_summary_markdown
    from avb.scoring import summarize_corpus

    a = score_sample(
        SampleAudit(
            sample_id="combo_err",
            title="Combo Error",
            medium="web-operate",
            path="/tmp/x.html",
            exists=True,
            gates=[
                GateResult("G1_RUNTIME", "运行时", "FAIL", True, "js error"),
                GateResult("G1_CONTENT_PRESENT", "内容", "PASS", True, "ok"),
                # G1_MEDIA_CHARTS intentionally omitted
                GateResult("G2_INTERACTION", "交互", "PASS", True, "ok"),
                GateResult("G3_OVERFLOW_X", "溢出", "PASS", True, "ok"),
                GateResult("G3_CONTRAST", "对比", "PASS", True, "ok"),
                GateResult("G3_CJK_FONT", "字体", "PASS", True, "ok"),
            ],
        )
    )
    md = format_summary_markdown([a], summarize_corpus([a]))
    assert "G1_RUNTIME(FAIL)" in md
    assert "MISSING_REQUIRED_GATE(G1_MEDIA_CHARTS)" in md
    assert "| BLOCKED |" in md
    assert not a.hard_pass


def test_scoring_web_operate_requires_media_and_missing_gate_dashboard(tmp_path: Path):
    from avb.dashboard import build_dashboard_html
    from avb.scoring import summarize_corpus

    a = score_sample(
        SampleAudit(
            sample_id="op_no_media",
            title="Op No Media",
            medium="web-operate",
            path="/tmp/x.html",
            exists=True,
            gates=[
                GateResult("G1_RUNTIME", "运行时", "PASS", True, "ok"),
                GateResult("G1_CONTENT_PRESENT", "内容", "PASS", True, "ok"),
                GateResult("G2_INTERACTION", "交互", "PASS", True, "ok"),
                GateResult("G3_OVERFLOW_X", "溢出", "PASS", True, "ok"),
                GateResult("G3_CONTRAST", "对比", "PASS", True, "ok"),
                GateResult("G3_CJK_FONT", "字体", "PASS", True, "ok"),
            ],
        )
    )
    assert not a.hard_pass
    assert a.auto_score_100 == 0.0
    dash = build_dashboard_html([a], summarize_corpus([a]), tmp_path / "dash_missing.html").read_text(encoding="utf-8")
    assert "BLOCKED (缺必检门)" in dash
    assert 'data-status="fail"' in dash


def test_mutant_zero_contrast_samples_incomplete(tmp_path: Path):
    # Only <div> text, not in contrast sampling selector -> measured_count == 0 -> INCOMPLETE blocking
    html = tmp_path / "div_only.html"
    html.write_text(
        """<!DOCTYPE html><html><body style="font-family:'PingFang SC',sans-serif;background:#fff;color:#111">
        <div>这是一段超过二十个字的纯 div 文本内容，用于验证零采样时对比度门报 INCOMPLETE。</div>
        </body></html>""",
        encoding="utf-8",
    )
    a = score_sample(audit_html_file("divo", "Div Only", "web-persuade", html, tmp_path / "shots"))
    assert not a.hard_pass
    assert _gate(a, "G3_CONTRAST").status == "INCOMPLETE"


def test_mutant_pptx_repeated_title_placeholder_fails(tmp_path: Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for _ in range(3):
        slide = prs.slides.add_slide(prs.slide_layouts[0])  # Title Slide with TITLE placeholder
        slide.shapes.title.text = "REPEATED DECK HEADER"
    p_path = tmp_path / "rep_ph.pptx"
    prs.save(p_path)
    a = score_sample(audit_pptx_file("rep_ph", "Repeated PH", p_path, tmp_path / "shots", font_floor_mode="read"))
    assert not a.hard_pass
    assert _gate(a, "PPT_G2_TITLE_CHAIN").status == "FAIL"




