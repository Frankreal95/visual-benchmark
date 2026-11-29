from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any

from .schema import SampleAudit


def _img_to_data_uri(img_path: str) -> str:
    if not img_path:
        return ""
    p = Path(img_path)
    if not p.exists():
        return ""
    data = p.read_bytes()
    # Keep high-resolution clarity (up to 1280x800) so text and charts are readable
    if len(data) > 950_000:
        try:
            import io
            from PIL import Image

            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((1280, 800))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=88)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            pass
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/png;base64,{b64}"


DIRECTION_CARDS = [
    {
        "id": "research-house",
        "name": "家族 8 · 主流研究机构范式（Report 默认）",
        "when": "商业/行业/数据长报告，给业务决策者或高管独立阅读",
        "tokens": "纯白底 #ffffff · 深藏青/电蓝强调 #2251ff · 衬线标题 + 无衬线正文 · 大数字不装箱",
        "avoid": "避免自创小众学术/报纸实验色（曾被全票否决）",
        "bg": "#ffffff",
        "fg": "#1d2939",
        "accent": "#2251ff",
    },
    {
        "id": "swiss-triage",
        "name": "家族 1+3 · 瑞士精密分诊台（工作台/交互 HTML 默认）",
        "when": "每日高频扫描、筛选、对比、操作的工具界面",
        "tokens": "中性浅灰/暗黑基底 · 4/8pt 紧栅格 · 左侧 3px 分诊色条 · 高频零动画",
        "avoid": "避免暖纸编辑风或花哨装饰动画，避免隐藏淘汰条件",
        "bg": "#0f1419",
        "fg": "#eef2f6",
        "accent": "#2ee6c4",
    },
    {
        "id": "editorial-warm",
        "name": "家族 2 · 暖编辑印刷感（叙事型长文/品牌故事）",
        "when": "需要阅读温度与沉稳呼吸感的深度特写、复盘、宣言",
        "tokens": "暖纸底 #fbf9f3 · 炭黑正文 #1a1a1a · 单一金/绿/赤陶强调 · 45-75ch 行长",
        "avoid": "避免连续两单同主题直接换皮（须查指纹），避免用于高频工作台",
        "bg": "#fbf9f3",
        "fg": "#1a1a1a",
        "accent": "#b8893a",
    },
    {
        "id": "ppt-dual-track",
        "name": "双轨结构 · 汇报型 PPT（talk / read 分档）",
        "when": "投影决策汇报（talk >=18pt）或会后独立预读（read >=10.5pt）",
        "tokens": "每页结论式标题可连读 · 3 页节奏交替 (anchor/dense/breathing) · 原生可编辑图表",
        "avoid": "避免页页均分卡片墙、名词短语标题、画布越界",
        "bg": "#f7f8fa",
        "fg": "#111827",
        "accent": "#0f4c81",
    },
    {
        "id": "brand-persuade",
        "name": "克制产品流 · 营销页 / 视觉画廊（Persuade）",
        "when": "首次访客 5 秒理解价值、落地页转化或视觉方向画廊展示",
        "tokens": "100dvh 首屏 <=4 文本元素 · 真实产品图/截图 · 单一品牌强调色 · Eyebrow <= sections/3",
        "avoid": "避免 Inter+紫渐变+居中三卡、<div> 假截图、同页重复意图 CTA",
        "bg": "#ffffff",
        "fg": "#0f172a",
        "accent": "#0f766e",
    },
]


def _human_verdict_summary(a: SampleAudit) -> str:
    fails = [g for g in a.gates if g.status == "FAIL"]
    incomps = [g for g in a.gates if g.status == "INCOMPLETE"]
    warns = [g for g in a.gates if g.status == "WARN"]
    if a.hard_pass and not warns:
        return "✅ 全部硬门通过且无警告，可直接作为该类目的高分参考基准。"
    if a.hard_pass:
        warn_names = "、".join(g.title for g in warns[:2])
        return f"✅ 硬门全过（可交付），另有 {len(warns)} 项体验提醒：{warn_names}。"
    if fails:
        fail_names = "、".join(f"{g.title}（{g.evidence[:42]}）" for g in fails[:2])
        return f"❌ 被拦截：{fail_names}"
    inc_names = "、".join(g.title for g in incomps[:2]) or "缺必检门"
    return f"⚠️ 无法完成验收：{inc_names}，缺实测环境或必要证据。"


def build_dashboard_html(audits: list[SampleAudit], summary: dict[str, Any], out_html: Path) -> Path:
    cards_html: list[str] = []
    for idx, a in enumerate(audits):
        img_uri = _img_to_data_uri(a.contact_sheet_path or a.screenshot_path)
        if a.hard_pass:
            badge_cls = "pass"
            badge_txt = "HARD PASS"
        elif a.fail_count == 0 and a.incomplete_count > 0:
            badge_cls = "incomplete"
            badge_txt = f"INCOMPLETE ({a.incomplete_count} 未测)"
        elif a.fail_count == 0:
            badge_cls = "fail"
            badge_txt = "BLOCKED (缺必检门)"
        else:
            badge_cls = "fail"
            inc_part = f" · {a.incomplete_count} 未测" if a.incomplete_count > 0 else ""
            badge_txt = f"BLOCKED ({a.fail_count} FAIL{inc_part})"

        issue_items = []
        all_rows = []
        for g in a.gates:
            g_cls = g.status.lower()
            if g.status != "PASS":
                issue_items.append(
                    f"<li><span class='pill {g_cls}'>{g.status}</span> <strong>{html.escape(g.title)}</strong>：{html.escape(g.evidence[:140])}</li>"
                )
            all_rows.append(
                f"<tr><td><code>{html.escape(g.gate_id)}</code></td>"
                f"<td><span class='pill {g_cls}'>{g.status}</span></td>"
                f"<td>{html.escape(g.evidence[:160])}</td></tr>"
            )

        issues_block = (
            f"<ul class='issue-list'>{''.join(issue_items)}</ul>"
            if issue_items
            else "<p class='clean-note'>未检出任何阻塞缺陷或警告，渲染与规范全部达标。</p>"
        )

        fp = a.fingerprint
        fp_line = f"底色 {fp.bg_hex or '-'} · 文字 {fp.text_hex or '-'} · 强调 {fp.accent_hex or '-'} · 字体 {fp.primary_font or '-'}"
        if fp.similarity_note:
            fp_line += f" · {fp.similarity_note}"

        media_block = (
            f"""
            <div class="shot-wrap" id="shot-{idx}">
              <img src='{img_uri}' alt='{html.escape(a.title)}' loading='lazy' />
              <div class="shot-bar">
                <span class="shot-hint">当前为大图预览，看不清细节可点右侧切换 1:1 通栏大图</span>
                <button type="button" class="zoom-btn" onclick="toggleZoom('shot-{idx}', this)">🔍 放大看全图</button>
              </div>
            </div>
            """
            if img_uri
            else "<div class='no-shot'>无渲染截图（缺少对应渲染环境）</div>"
        )

        cards_html.append(
            f"""
            <article class="sample-card" data-medium="{html.escape(a.medium)}" data-status="{badge_cls}">
              <div class="card-head">
                <div>
                  <span class="medium-tag">{html.escape(a.medium.upper())} · {html.escape(a.sample_id)}</span>
                  <h3>{html.escape(a.title)}</h3>
                </div>
                <div class="score-box">
                  <span class="pill {badge_cls}">{badge_txt}</span>
                  <strong class="score-num">{a.auto_score_100:.1f}</strong>
                </div>
              </div>
              <div class="human-verdict {badge_cls}">{html.escape(_human_verdict_summary(a))}</div>
              <div class="card-body">
                {media_block}
                <div class="detail-wrap">
                  <p class="fp-meta">{html.escape(fp_line)}</p>
                  {issues_block}
                  <details class="tech-details">
                    <summary>展开全部技术门禁明细 ({len(a.gates)} 项)</summary>
                    <table class="gate-table">
                      <thead><tr><th>Gate</th><th>状态</th><th>实测证据</th></tr></thead>
                      <tbody>{''.join(all_rows)}</tbody>
                    </table>
                  </details>
                </div>
              </div>
            </article>
            """
        )

    dir_cards_html = []
    for d in DIRECTION_CARDS:
        dir_cards_html.append(
            f"""
            <div class="dir-card" data-dir="{d['id']}" style="background:{d['bg']};color:{d['fg']};border-left:5px solid {d['accent']}">
              <div class="dir-head">
                <h4>{html.escape(d['name'])}</h4>
                <button type="button" class="select-dir-btn" onclick="selectDirection('{d['id']}', '{html.escape(d['name'])}')">选定此方向</button>
              </div>
              <p><strong>适用：</strong>{html.escape(d['when'])}</p>
              <p><strong>Token：</strong>{html.escape(d['tokens'])}</p>
              <p><strong>避坑：</strong>{html.escape(d['avoid'])}</p>
            </div>
            """
        )

    top_fails_html = "".join(
        f"<li><code>{html.escape(k)}</code>：{v} 个样本命中</li>" for k, v in summary.get("top_failing_gates", [])
    ) or "<li>暂无失败门禁</li>"

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AVB 实战派审美视觉 Benchmark 看板</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --surface: #ffffff;
      --ink: #111827;
      --muted: #4b5563;
      --border: #d1d5db;
      --accent: #0f4c81;
      --pass-bg: #dcfce7; --pass-fg: #14532d;
      --fail-bg: #fee2e2; --fail-fg: #7f1d1d;
      --warn-bg: #fef3c7; --warn-fg: #78350f;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
      line-height: 1.6;
    }}
    .wrap {{ max-width: 1380px; margin: 0 auto; padding: 28px 24px 72px; }}
    header {{
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 20px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 22px 24px;
      margin-bottom: 16px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 24px; }}
    .sub {{ margin: 0; color: var(--muted); font-size: 14px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
      align-items: center;
    }}
    .kpi {{
      background: #f9fafb;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
    }}
    .kpi .num {{ display: block; font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--accent); }}
    .kpi .lbl {{ font-size: 12px; color: var(--muted); }}
    .guide-strip {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      border-radius: 10px;
      padding: 14px 18px;
      margin-bottom: 18px;
      font-size: 13px;
      color: #1e3a8a;
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 22px;
      margin-bottom: 18px;
    }}
    .dir-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
      margin-top: 12px;
    }}
    .dir-card {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px 16px;
      font-size: 13px;
    }}
    .dir-head {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 8px; }}
    .dir-head h4 {{ margin: 0; font-size: 15px; }}
    .select-dir-btn {{
      background: #111827; color: #ffffff; border: 0; border-radius: 6px;
      padding: 6px 12px; font-size: 12px; cursor: pointer;
    }}
    .dir-banner {{
      margin-top: 12px; padding: 10px 14px; border-radius: 6px;
      background: #f0f9ff; color: #0c4a6e; border: 1px solid #bae6fd; font-size: 13px;
    }}
    .toolbar {{
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
      margin-bottom: 16px;
    }}
    .btn-group {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .filter-btn {{
      background: var(--surface); color: var(--ink); border: 1px solid var(--border);
      border-radius: 6px; padding: 7px 12px; font-size: 13px; cursor: pointer;
    }}
    .filter-btn.active {{ background: var(--accent); color: #ffffff; border-color: var(--accent); }}
    .count-badge {{ font-size: 14px; font-weight: 600; color: var(--ink); }}
    .sample-card {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
      padding: 20px 22px; margin-bottom: 20px;
    }}
    .card-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 10px; }}
    .card-head h3 {{ margin: 4px 0 0; font-size: 18px; }}
    .medium-tag {{ font-size: 11px; font-weight: 700; color: var(--accent); letter-spacing: 0.04em; }}
    .score-box {{ display: flex; align-items: center; gap: 10px; }}
    .score-num {{ font-size: 22px; font-variant-numeric: tabular-nums; }}
    .human-verdict {{
      padding: 10px 14px; border-radius: 8px; font-size: 14px; font-weight: 600; margin-bottom: 14px;
    }}
    .human-verdict.pass {{ background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; }}
    .human-verdict.fail {{ background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }}
    .human-verdict.incomplete {{ background: #f3f4f6; color: #374151; border: 1px solid #d1d5db; }}
    .card-body {{ display: grid; grid-template-columns: 680px 1fr; gap: 22px; align-items: start; }}
    .shot-wrap {{ border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: #fff; }}
    .shot-wrap.zoomed {{ grid-column: 1 / -1; }}
    .shot-wrap img {{ width: 100%; height: auto; display: block; }}
    .shot-bar {{
      display: flex; justify-content: space-between; align-items: center;
      padding: 8px 12px; background: #f9fafb; border-top: 1px solid var(--border); font-size: 12px; color: var(--muted);
    }}
    .zoom-btn {{
      background: var(--accent); color: #ffffff; border: 0; border-radius: 5px;
      padding: 5px 10px; font-size: 12px; cursor: pointer;
    }}
    .no-shot {{ background: #f3f4f6; color: var(--muted); padding: 64px 16px; text-align: center; border-radius: 8px; font-size: 13px; }}
    .fp-meta {{ margin: 0 0 12px; font-size: 13px; color: var(--muted); }}
    .issue-list {{ margin: 0 0 12px; padding-left: 18px; font-size: 13px; }}
    .issue-list li {{ margin-bottom: 6px; }}
    .clean-note {{ font-size: 13px; color: #166534; margin: 0 0 12px; }}
    .tech-details summary {{ cursor: pointer; font-size: 13px; font-weight: 600; color: var(--accent); margin-bottom: 8px; }}
    .gate-table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }}
    .gate-table th, .gate-table td {{ border-bottom: 1px solid #e5e7eb; padding: 6px 8px; text-align: left; vertical-align: top; }}
    .pill {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700; }}
    .pill.pass {{ background: var(--pass-bg); color: var(--pass-fg); }}
    .pill.fail {{ background: var(--fail-bg); color: var(--fail-fg); }}
    .pill.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .pill.incomplete {{ background: #e5e7eb; color: #374151; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>AVB 实战派审美视觉 Benchmark 看板</h1>
        <p class="sub">基于本机真实历史 Report / PPT / 工作台 / 网页原型实测生成 · 非补偿式硬门一票否决（代理分仅反映硬门全过后的 WARN 扣减，不替代人眼选方向）</p>
      </div>
      <div class="kpi-grid">
        <div class="kpi"><span class="num">{summary.get('total_samples', 0)}</span><span class="lbl">实测历史样本</span></div>
        <div class="kpi"><span class="num">{summary.get('hard_pass_count', 0)}/{summary.get('total_samples', 0)}</span><span class="lbl">L0 硬门全过数</span></div>
        <div class="kpi"><span class="num">{round(summary.get('hard_pass_rate', 0)*100, 1)}%</span><span class="lbl">真实通过率</span></div>
      </div>
    </header>

    <div class="guide-strip">
      <div><strong>第 1 步 · 看图对比</strong>：左侧直接看 680px 大图，点右下角「🔍 放大看全图」可切换 1:1 通栏看清文字与图表。</div>
      <div><strong>第 2 步 · 读人话结论</strong>：绿框代表硬门全过；红框直接告诉你被哪条硬伤（低对比度/死按钮/空图表）拦住。</div>
      <div><strong>第 3 步 · 选视觉方向</strong>：在下方 5 张真实家族卡里选定风格，直接复制生成好的开工简报命令。</div>
    </div>

    <section class="panel">
      <h3>高频失败门禁统计（自我修正锚点）</h3>
      <ul>{top_fails_html}</ul>
    </section>

    <section class="panel">
      <h3>User 视觉方向选择器（不猜形容词，按场景直接选真家族）</h3>
      <div class="dir-grid">{''.join(dir_cards_html)}</div>
      <div id="dirBanner" class="dir-banner">当前未选定方向：点击上方任意卡片「选定此方向」即可生成对应开工约束提示。</div>
    </section>

    <section class="toolbar">
      <div class="btn-group">
        <button type="button" class="filter-btn" onclick="filterCards('report', this)">Report</button>
        <button type="button" class="filter-btn" onclick="filterCards('ppt', this)">PPT</button>
        <button type="button" class="filter-btn" onclick="filterCards('web-operate', this)">工作台 Operate</button>
        <button type="button" class="filter-btn" onclick="filterCards('web-persuade', this)">营销原型 Persuade</button>
        <button type="button" class="filter-btn" onclick="filterStatus('fail', this)">只看被拦 FAIL</button>
        <button type="button" class="filter-btn" onclick="filterStatus('incomplete', this)">只看未测 INCOMPLETE</button>
        <button type="button" class="filter-btn active" onclick="filterCards('all', this)">显示全部</button>
      </div>
      <div id="visibleCount" class="count-badge">显示 {len(audits)} / {len(audits)} 项</div>
    </section>

    <main id="cardsRoot">
      {''.join(cards_html)}
    </main>
  </div>

  <script>
    function filterCards(medium, btn) {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      if (btn) btn.classList.add('active');
      const cards = document.querySelectorAll('.sample-card');
      let shown = 0;
      cards.forEach(c => {{
        const match = (medium === 'all' || c.dataset.medium === medium);
        c.style.display = match ? 'block' : 'none';
        if (match) shown++;
      }});
      document.getElementById('visibleCount').textContent = '显示 ' + shown + ' / ' + cards.length + ' 项';
    }}
    function filterStatus(status, btn) {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      if (btn) btn.classList.add('active');
      const cards = document.querySelectorAll('.sample-card');
      let shown = 0;
      cards.forEach(c => {{
        const match = (c.dataset.status === status);
        c.style.display = match ? 'block' : 'none';
        if (match) shown++;
      }});
      document.getElementById('visibleCount').textContent = '显示 ' + shown + ' / ' + cards.length + ' 项';
    }}
    function selectDirection(id, name) {{
      var mediumMap = {{
        'research-house': 'report',
        'editorial-warm': 'report',
        'swiss-triage': 'web-operate',
        'ppt-dual-track': 'ppt',
        'brand-persuade': 'web-persuade'
      }};
      var m = mediumMap[id] || 'report';
      document.getElementById('dirBanner').textContent = '已选定视觉方向：' + name + '（命令：python3 -m avb brief --medium ' + m + ' --direction ' + id + '）';
    }}
    function toggleZoom(wrapId, btn) {{
      var el = document.getElementById(wrapId);
      if (!el) return;
      var zoomed = el.classList.toggle('zoomed');
      btn.textContent = zoomed ? '🗗 收回标准视图' : '🔍 放大看全图';
    }}
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(page_html, encoding="utf-8")
    return out_html
