---
name: visual-benchmark
description: 实战派审美视觉 Benchmark 与细节工艺硬门（AVB）。在做 PPT、HTML 报告、数据看板或前端 UI 时，作为独立 CLI 工具按需验收：守住字体协调、字号地板、间距对齐、对比度、越界裁切与死交互等细节底线，同时不占用创作期上下文。
---

# Visual Benchmark (AVB)

## 核心定位：创作零束缚，事后纯工具

- **不在创作期塞紧箍咒**：写前端、做报告、排 PPT 时不注入成堆审美教条，让模型原生发挥。
- **交付前按需跑一次真机尺**：像跑 `pytest` 一样运行 `avb-check`（或 `python3 -m avb check`），只拦截工程与工艺硬伤。

## 1. 单文件交付体检
```bash
# HTML 报告 / 数据分析页
./avb-check check path/to/report.html --medium report

# 交互式工作台 / Dashboard（真机 Playwright 点击控件 + 对比度 + 溢出校验）
./avb-check check path/to/app.html --medium web-operate

# 原生 PPTX（演讲大屏型 talk >=18pt / 预读型 read >=10.5pt）
./avb-check check path/to/deck.pptx --medium ppt --font-floor talk
```

## 2. 环境自检
```bash
./avb-check doctor
```

## 3. 批量回归与方向选择看板
```bash
./avb-check run --corpus ./corpus.yaml --out runs/latest
```
