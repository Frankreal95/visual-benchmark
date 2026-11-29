# Visual Benchmark (`avb-check`)

> **别再往 AI 提示词里塞成堆审美教条了。**
> 把「自由创作」还给模型，把「底线质检」交给独立真机脚本。

`visual-benchmark` 是一套 **零上下文占用（Zero-Context-Bloat）** 的实战派视觉与交互质检 CLI 工具，专门针对 AI 生成的 **HTML 商业报告、数据看板/Web 工具、落地页、原生 16:9 PPTX** 做交付前真机体检。

![Before vs After Showcase](assets/showcase-overview.png)

---

## 为什么做这个项目？（核心设计哲学）

用 AI 写前端页面、做商业报告或生成 PPT 时，很多人会往系统提示词里塞入十几套审美规范和 Skill，结果反而越装越丑：

1. **上下文预算挤爆**：上百条常驻规则占用推理注意力，甚至挤掉关键工具。
2. **规则互搏导致平庸**：模型生成时只顾着“不踩红线”，放弃大胆构图，最终产出千篇一律的黑底紫渐变 AI 模板。
3. **“嘴上说完成了”但暗坑一堆**：静态看代码和缩略图根本看不出——按钮点了没反应、灰字黑底对比度跌破 WCAG AA、1440px 宽屏右半边大片死白、Canvas 空壳白画、PPT 字号过小或文字飞出画布。

因此，`visual-benchmark` 采用 **「创作零束缚 + 事后 3 秒真机质检」** 架构：

![Workflow Comparison](assets/workflow-comparison.png)

- **创作期 0 占用**：不作为常驻系统指令注入，模型可以原生发挥审美上限。
- **交付前 3 秒拦截**：像跑 `pytest` 一样运行一行 `avb-check check <产物>`，用无头浏览器和 LibreOffice 真机实测，退出码 `0` 才算过门。

---

## 底层原理：双引擎真机质检

![Dual Engine Architecture](assets/dual-engine-architecture.png)

### 1. Web / HTML 报告引擎（Playwright 无头 Chromium · `1440×900`）
针对 `--medium report | web-operate | web-persuade`：
- **G1 运行时与内容完整度**：零控制台/页面报错；拦截空壳 `<canvas>`（全单色/零像素）与空 `<svg>`；拦截常见 AI 套词/假占位符。
- **G2 真实点击交互验证**：自动枚举按钮、Tab、筛选器、复选框，真实点击后比对 DOM/样式签名，**直接抓出“画了按钮但点了没反应”的死交互**。
- **G3 排版几何与可读性**：
  - `G3_CONTRAST`：逐节点实算前景/背景对比度，拦截低于 WCAG AA（正文 `4.5:1` / 大字 `3.0:1`）的灰字黑底。
  - `G3_WIDE_VOID`：在 `1440px` 宽屏下扫描左右半区真实墨迹像素分布，拦截“手机思维写桌面页导致右半死白”。
  - `G3_OVERFLOW_X` & `G3_CJK_FONT`：拦截横向溢出滚动条与中文字体伪斜体回退。
- **G4 Anti-Slop 启发式**：识别默认紫渐变背景、满屏小胶囊 eyebrow 堆砌等廉价 AI 模板特征。

### 2. 原生 PPTX 引擎（LibreOffice + `python-pptx`）
针对 `--medium ppt`（支持 `--font-floor talk` 演讲大屏 `≥18pt` 与 `--font-floor read` 预读材料 `≥10.5pt`）：
- **PPT_G0_RENDER**：调用 LibreOffice headless 真实渲染为 PDF/PNG 并生成接触表，肉眼核查乱码与遮挡。
- **PPT_G2_OVERFLOW**：解析原生 XML 与组合形状（Group）嵌套坐标，拦截元素越界裁切。
- **PPT_G3_FONT_FLOOR & FAMILY**：强卡正文字号地板与声明字体一致性。
- **PPT_G2_TITLE_CHAIN**：检查每页是否具备非重复、可读的标题结构。

---

## 适用人群与边界

### 最适合谁用
- **高频用 AI 生成 HTML 报告 / 数据看板 / 内部小工具的开发者与分析师**（Claude Code、Codex、Antigravity、Cursor 用户）。
- **用 Python / AI 批量生成原生 `.pptx` 汇报材料的产品经理与咨询/运营负责人**。

### 诚实边界（它不做什么）
- **它守的是“下限（不犯蠢、不假完成）”，不替你凭空发明顶级艺术审美**；审美上限依然靠模型在无束缚下的原生发挥与你挑选真实参考锚点。
- 对纯后端/无 UI 脚本无需运行本工具。

---

## 一键安装与使用

### 前置条件
- Python `3.10+`
- 检查 PPTX 时需本机安装 **LibreOffice**（`soffice`）与 **poppler**（`pdftoppm`）；仅检查 HTML/网页可不装。

### 方式一：让你的 AI 编程助手自动装（推荐）
直接把下面这句话发给 Claude Code / Codex / Antigravity：
> 帮我拉取 GitHub 仓库 `Frankreal95/visual-benchmark` 并运行 `python3 install.py` 配置好 `avb-check` 本地视觉质检工具。

### 方式二：手动 3 步安装
```bash
git clone https://github.com/Frankreal95/visual-benchmark.git
cd visual-benchmark
python3 install.py
```

### 日常 3 种高效用法

1. **交付前单文件真机体检（最常用）**：
   ```bash
   # HTML 商业报告
   ./avb-check check examples/report_after.html --medium report

   # 交互式工作台 / Dashboard
   ./avb-check check path/to/workbench.html --medium web-operate

   # 原生 16:9 PPTX（演讲级 >=18pt）
   ./avb-check check examples/ppt_after.pptx --medium ppt --font-floor talk
   ```
2. **用自带 Demo 体验改前 vs 改后批量跑分 & 看板**：
   ```bash
   ./avb-check run --corpus corpus.yaml --out runs/demo
   ```
   打开生成的 `runs/demo/benchmark_dashboard.html`，即可看到 4 个示例样本（`report_before` / `report_after` / `ppt_before` / `ppt_after`）的真实截图与门禁对比。
3. **开工前生成防跑偏简报（可选）**：
   ```bash
   ./avb-check brief --medium report --goal "开源大模型本地推理基准评测报告"
   ```

---

## 自测与开发

```bash
pytest -q
python3 -m avb doctor
```

## License

[MIT](LICENSE)
