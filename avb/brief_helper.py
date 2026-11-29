from __future__ import annotations

TRANSLATION_TABLE = {
    "高级 / Premium": "高图底对比(≥4.5:1)、低饱和中性面(60/30/10)、克制单一强调色、无装饰性霓虹/镀铬",
    "清爽 / Clean": "最多 2 种字体、8pt 基准栅格、组内间距 < 组间间距、无多余边框与分割线",
    "现代 / Modern": "无衬线几何标题 + 等宽数字(tabular-nums)、字号阶比 ≥1.25、清晰留白",
    "有气势 / Bold": "单一焦点主视觉 + 2.0-3.0x 标题/正文比 + 真实内容证据，而非虚胖留白",
}

MEDIUM_BRIEFS = {
    "report": {
        "default_anchor": "主流权威研究机构范式（McKinsey / OWID / Stanford HAI / Apple ML Research）",
        "forbidden": [
            "禁止左边挤字（如 max-width:70ch）导致 1440px 宽屏右半边大片死白",
            "禁止未授权紫蓝荧光渐变或每节八股均匀结构",
            "禁止裸数字（须带样本量 N / 时间窗 / 来源）与编造占位数据",
            "禁止柱状图断轴或面积直接映射数值（必须 sqrt 换算半径）",
            "禁止为凑指标硬塞无意义 Sankey/Radar 或 Pull-quote",
            "禁止在同一页面混用两套以上色彩预设",
            "禁止使用中文伪斜体或缺少 CJK 回退链的字体栈",
        ],
        "acceptance": [
            "遮住结论标题，读者仍能从图表读出正确的比较方向（ONS 遮标题测试）",
            "1440px 实机截图无右半边死白、无空白 canvas、对比度过 WCAG AA",
            "与近期同系列报告做风格指纹查重，避免机械重复",
        ],
    },
    "ppt": {
        "default_anchor": "双轨内容先行：先写可连读结论标题大纲，再做单页代表样稿确认",
        "forbidden": [
            "禁止只写名词短语标题（必须写结论句，只读标题能讲通全篇）",
            "禁止讲述版(talk)正文 <18pt 或表格/图表 <14pt（预读版 read 正文 <10.5pt）",
            "禁止文本框或图表元素超出 16:9 画布边界",
            "禁止连续 3 页以上使用完全相同的均分卡片网格（须安排 anchor/dense/breathing 节奏）",
            "禁止手工文本框叠加合计覆盖原生图表而不注明同步风险",
            "禁止缺少数据来源标注(.src)与页码/页脚",
            "禁止未跑真实渲染 PNG 接触表就声明完成",
        ],
        "acceptance": [
            "标题连读测试：只看每页标题能完整复述故事线",
            "导出后实改 1 个标题与 1 个图表数值并验证联动（无 PowerPoint 时显式标 blocked-todo）",
            "连续 3 页缩略图并排检查节奏起伏与后排可读性",
        ],
    },
    "web-persuade": {
        "default_anchor": "Linear / Vercel / Stripe（克制精密）或明确品牌参照，先做黑白/线框构图对照",
        "forbidden": [
            "禁止默认 Inter + 紫蓝渐变 + 居中 Hero + 三张均等图标卡",
            "禁止用 <div> 块拼接假截图或手绘装饰性 SVG 充当真实产品视觉",
            "禁止连续 3 节使用左图右文 Zigzag 交替布局",
            "禁止同页出现两个不同文案但相同意图的 CTA（如 '联系我们' + '预约咨询'）",
            "禁止在未提供真实素材时私自用虚假客户 Logo 或编造指标（缺口标 [PLACEHOLDER]）",
            "禁止 eyebrow 小标签超过 ceil(sections/3)",
            "禁止高端消费品默认套用暖米+黄铜+浓缩咖啡色板",
        ],
        "acceptance": [
            "Swap Test：把 Logo 与品牌名换成竞品，设计若仍毫无违和感则判定失败",
            "5 秒首屏测试：100dvh 内看清给谁、解决什么问题、下一步点哪里",
            "提供正常/满额/结束等全生命周期状态（Lurie Garden 原则）",
        ],
    },
    "web-operate": {
        "default_anchor": "Linear / Superhuman / GitHub Issue List 分诊工作台 + GOV.UK Check Answers",
        "forbidden": [
            "禁止套用暖纸报告模板做高频操作工作台",
            "禁止死交互控件（点击筛选/Tab 后可见卡片数与计数器不变，如 0/0 假状态）",
            "禁止把『查到零条结果』与『数据加载失败/未载入』混为一谈",
            "禁止日看 100+ 次的高频快捷键/筛选/Tab 切换添加装饰性动画（emil 铁律）",
            "禁止隐藏决定用户能否完成任务的硬约束字段（如地区/资格限制）",
            "禁止离线单文件 HTML 依赖未内联的外链脚本导致断网白屏",
            "禁止直接套用仅面向营销页的 design-taste-frontend 规则",
        ],
        "acceptance": [
            "60 秒真实点击任务测试：每个可见控件点前/点后状态必变",
            "按改错代价设计恢复路径：简单筛选提供一键清除，提交表单提供核对摘要返回环",
            "复制到异地目录断网打开（若承诺离线）并测试键盘焦点可达",
        ],
    },
}


DIRECTION_OVERRIDES = {
    "research-house": "家族 8 · 主流研究机构（纯白底 #ffffff · 深藏青/电蓝 #2251ff · 衬线标题 + 无衬线正文 · 大数字不装箱）",
    "editorial-warm": "家族 2 · 暖编辑印刷感（暖纸底 #fbf9f3 · 炭黑 #1a1a1a · 单一金/绿/赤陶强调 · 45-75ch 行长）",
    "swiss-triage": "家族 1+3 · 瑞士精密分诊台（中性浅灰/暗黑基底 · 4/8pt 紧栅格 · 3px 分诊色条 · 高频零动画）",
    "ppt-dual-track": "双轨结构 · 汇报型 PPT（talk >=18pt / read >=10.5pt · 每页结论标题可连读 · 3 页节奏交替）",
    "brand-persuade": "品牌营销页（100dvh 首屏 <=4 文本元素 · Swap Test 换标不成立 · 真实产品图替代假截图）",
}


def render_brief(medium: str, goal: str = "[填写本次交付目标]", direction: str = "") -> str:
    if medium not in MEDIUM_BRIEFS:
        raise ValueError(f"Unsupported medium: {medium}. Choose from {list(MEDIUM_BRIEFS)}")
    spec = MEDIUM_BRIEFS[medium]
    anchor = DIRECTION_OVERRIDES.get(direction, spec["default_anchor"])
    lines = [
        f"# AVB 开工简报（媒介：{medium}" + (f" · 方向：{direction}" if direction else "") + "）",
        "",
        f"- **交付目标**：{goal}",
        f"- **选定审美锚点**：{anchor}",
        "",
        "## 1. 形容词 → 可执行约束翻译（禁用裸形容词）",
    ]
    for k, v in TRANSLATION_TABLE.items():
        lines.append(f"- **{k}**：{v}")
    lines.extend(["", "## 2. 7 条硬禁令（Forbidden）"])
    for idx, f in enumerate(spec["forbidden"], 1):
        lines.append(f"{idx}. {f}")
    lines.extend(["", "## 3. 事实 / 假设 / 待确认三分表（防编造）", "- **已确认事实（带来源）**：", "- **暂定假设**：", "- **待确认项（缺口标 `[PLACEHOLDER]`）**："])
    lines.extend(["", "## 4. 验收通过条件"])
    for a in spec["acceptance"]:
        lines.append(f"- [ ] {a}")
    return "\n".join(lines) + "\n"
