from __future__ import annotations

import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from .schema import GateResult, Medium, SampleAudit


def _resolve_font_size_pt(run: Any, para: Any, shape: Any, slide: Any) -> float | None:
    if run.font.size is not None:
        return run.font.size.pt
    if para.font.size is not None:
        return para.font.size.pt
    lvl = getattr(para, "level", 0) or 0
    try:
        if getattr(shape, "is_placeholder", False) and shape.placeholder_format is not None:
            ph_type = shape.placeholder_format.type
            if ph_type in (1, 3):  # TITLE or CENTER_TITLE
                return 28.0
    except Exception:
        pass
    try:
        tx_styles = slide.slide_layout.slide_master.element.find(
            ".//{http://schemas.openxmlformats.org/presentationml/2006/main}txStyles"
        )
        if tx_styles is not None:
            body_style = tx_styles.find("{http://schemas.openxmlformats.org/presentationml/2006/main}bodyStyle")
            if body_style is not None:
                lvl_tag = f"{{http://schemas.openxmlformats.org/drawingml/2006/main}}lvl{lvl + 1}pPr"
                ppr = body_style.find(lvl_tag)
                if ppr is not None:
                    def_rpr = ppr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}defRPr")
                    if def_rpr is not None and def_rpr.get("sz"):
                        return int(def_rpr.get("sz")) / 100.0
    except Exception:
        pass
    return None


def _build_contact_sheet(png_paths: list[Path], out_path: Path) -> bool:
    if not png_paths:
        return False
    from PIL import Image, ImageDraw

    cols = min(3, len(png_paths))
    rows = (len(png_paths) + cols - 1) // cols
    thumb_w, thumb_h = 480, 270
    pad = 16
    canvas = Image.new("RGB", (cols * (thumb_w + pad) + pad, rows * (thumb_h + pad) + pad), (242, 242, 240))
    draw = ImageDraw.Draw(canvas)

    for idx, p in enumerate(png_paths[:9]):
        img = Image.open(p).convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + pad)
        canvas.paste(img, (x, y))
        draw.text((x + 8, y + 8), f"P{idx + 1}", fill=(220, 40, 40))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return True


def _iter_shapes_with_coords(shapes: Any, offset_x: float = 0.0, offset_y: float = 0.0):
    """Yield (shape, abs_left_in, abs_top_in, abs_width_in, abs_height_in) applying group offset/scale."""
    for sh in shapes:
        lx = sh.left.inches if sh.left is not None else 0.0
        ty = sh.top.inches if sh.top is not None else 0.0
        w = sh.width.inches if sh.width is not None else 0.0
        h = sh.height.inches if sh.height is not None else 0.0
        if sh.shape_type == 6:  # MSO_SHAPE_TYPE.GROUP
            # Read group child coordinate transform if present
            grp_off_x, grp_off_y, scale_x, scale_y = 0.0, 0.0, 1.0, 1.0
            try:
                xfrm = sh._element.grpSpPr.xfrm
                if xfrm is not None and xfrm.chOff is not None and xfrm.chExt is not None:
                    ch_x = xfrm.chOff.x / 914400.0
                    ch_y = xfrm.chOff.y / 914400.0
                    ch_w = (xfrm.chExt.cx or 1) / 914400.0
                    ch_h = (xfrm.chExt.cy or 1) / 914400.0
                    scale_x = w / ch_w if ch_w > 0 else 1.0
                    scale_y = h / ch_h if ch_h > 0 else 1.0
                    grp_off_x = (offset_x + lx) - ch_x * scale_x
                    grp_off_y = (offset_y + ty) - ch_y * scale_y
            except Exception:
                grp_off_x = offset_x + lx
                grp_off_y = offset_y + ty

            for child, cl, ct, cw, ch in _iter_shapes_with_coords(sh.shapes, 0.0, 0.0):
                yield child, grp_off_x + cl * scale_x, grp_off_y + ct * scale_y, cw * scale_x, ch * scale_y
        else:
            yield sh, offset_x + lx, offset_y + ty, w, h


def audit_pptx_file(
    sample_id: str,
    title: str,
    path: Path,
    shots_dir: Path,
    font_floor_mode: str = "read",
    notes: str = "",
) -> SampleAudit:
    medium: Medium = "ppt"
    audit = SampleAudit(sample_id=sample_id, title=title, medium=medium, path=str(path), exists=path.exists(), notes=notes)
    if not path.exists():
        audit.gates.append(GateResult("PPT_G0_EXISTS", "PPTX 文件存在性", "FAIL", True, f"路径不存在: {path}"))
        return audit

    try:
        from pptx import Presentation
    except ImportError as exc:
        audit.gates.append(GateResult("PPT_G0_ENV", "python-pptx 环境", "INCOMPLETE", True, str(exc)))
        return audit

    try:
        prs = Presentation(str(path))
    except Exception as exc:
        audit.gates.append(GateResult("PPT_G1_CONTENT_HONESTY", "PPTX 结构完整", "FAIL", True, f"文件损坏无法打开: {exc}"))
        return audit

    slide_w = prs.slide_width.inches
    slide_h = prs.slide_height.inches
    body_floor = 18.0 if font_floor_mode == "talk" else 10.5
    table_floor = 14.0 if font_floor_mode == "talk" else 9.0

    per_slide_candidates: list[list[tuple[bool, float, str]]] = []
    overflow_items: list[str] = []
    undersized_runs: list[str] = []
    unresolved_font_runs = 0
    declared_fonts: set[str] = set()
    placeholder_hits: list[str] = []
    slide_char_counts: list[int] = []
    image_only_slides = 0

    for s_idx, slide in enumerate(prs.slides, 1):
        s_chars = 0
        has_picture = False
        top_texts: list[tuple[bool, float, str]] = []
        for shape, abs_l, abs_t, abs_w, abs_h in _iter_shapes_with_coords(slide.shapes):
            if shape.shape_type == 13:  # PICTURE
                has_picture = True
            if abs_l < -0.15 or abs_t < -0.15 or (abs_l + abs_w) > slide_w + 0.15 or (abs_t + abs_h) > slide_h + 0.15:
                overflow_items.append(f"P{s_idx}:{shape.name}")

            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                s_chars += len(txt)
                is_title_ph = False
                try:
                    if getattr(shape, "is_placeholder", False) and shape.placeholder_format is not None:
                        is_title_ph = shape.placeholder_format.type in (1, 3)
                except Exception:
                    pass

                if any(tok in txt for tok in ("TBD", "Lorem ipsum", "[PLACEHOLDER]")):
                    placeholder_hits.append(f"P{s_idx}:{txt[:30]}")

                is_footer = abs_t > (slide_h - 0.65)
                max_shape_sz = 0.0
                for para in shape.text_frame.paragraphs:
                    for run in para.runs:
                        r_txt = run.text.strip()
                        if not r_txt:
                            continue
                        if run.font.name:
                            declared_fonts.add(run.font.name)
                        sz = _resolve_font_size_pt(run, para, shape, slide)
                        if sz is None:
                            unresolved_font_runs += 1
                        else:
                            max_shape_sz = max(max_shape_sz, sz)
                            if not is_footer and sz < body_floor:
                                undersized_runs.append(f"P{s_idx}({sz:.1f}pt):{r_txt[:15]}")

                if txt and (is_title_ph or abs_t < 2.2):
                    first_line = txt.splitlines()[0].strip()[:60]
                    top_texts.append((is_title_ph, max_shape_sz, first_line))

            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        c_txt = cell.text.strip()
                        s_chars += len(c_txt)
                        for para in cell.text_frame.paragraphs:
                            for run in para.runs:
                                if not run.text.strip():
                                    continue
                                if run.font.name:
                                    declared_fonts.add(run.font.name)
                                sz = _resolve_font_size_pt(run, para, shape, slide)
                                if sz is None:
                                    unresolved_font_runs += 1
                                elif sz < table_floor:
                                    undersized_runs.append(f"P{s_idx}-tbl({sz:.1f}pt)")

        if s_chars == 0 and has_picture:
            image_only_slides += 1
        per_slide_candidates.append(top_texts)
        slide_char_counts.append(s_chars)

    # Filter out repeated header/kicker strings (>50% of slides) when choosing titles
    all_top_strings = [t for cands in per_slide_candidates for (_, _, t) in cands]
    freq = Counter(all_top_strings)
    n_slides = max(1, len(prs.slides))
    repeated_headers = {t for t, cnt in freq.items() if n_slides >= 3 and cnt > n_slides * 0.5}

    titles: list[str] = []
    for s_idx, cands in enumerate(per_slide_candidates, 1):
        non_header = [c for c in cands if c[2] not in repeated_headers]
        ph_titles = [c for c in non_header if c[0]]
        if ph_titles:
            titles.append(ph_titles[0][2])
            continue
        if non_header:
            non_header.sort(key=lambda x: x[1], reverse=True)
            titles.append(non_header[0][2])
        elif slide_char_counts[s_idx - 1] == 0:
            titles.append("[IMAGE_ONLY_SLIDE]")
        else:
            titles.append(f"[MISSING_TITLE_P{s_idx}]")

    # PPT_G1_CONTENT_HONESTY
    if image_only_slides == len(prs.slides) and len(prs.slides) > 0:
        audit.gates.append(
            GateResult("PPT_G1_CONTENT_HONESTY", "原生可编辑性与无占位符", "FAIL", True, f"全部 {len(prs.slides)} 页为纯图片导出，不可原生编辑")
        )
    elif placeholder_hits:
        audit.gates.append(GateResult("PPT_G1_CONTENT_HONESTY", "原生可编辑性与无占位符", "WARN", False, f"存在占位词: {placeholder_hits[:3]}"))
    else:
        audit.gates.append(GateResult("PPT_G1_CONTENT_HONESTY", "原生可编辑性与无占位符", "PASS", False, f"共 {len(prs.slides)} 页，原生文本完整且无残余占位文本"))

    # PPT_G2_TITLE_CHAIN
    missing_titles = [t for t in titles if t.startswith("[MISSING_TITLE") or t == "[IMAGE_ONLY_SLIDE]"]
    if missing_titles:
        audit.gates.append(
            GateResult("PPT_G2_TITLE_CHAIN", "标题连读与叙事链", "FAIL", True, f"{len(missing_titles)} 页缺失独立主标题（排除重复页眉后）: {missing_titles[:3]}", {"titles": titles[:8]})
        )
    else:
        audit.gates.append(
            GateResult("PPT_G2_TITLE_CHAIN", "标题连读与叙事链", "PASS", True, f"{len(titles)} 页提取到非重复候选标题: {' -> '.join(titles[:3])}", {"titles": titles})
        )

    # PPT_G2_OVERFLOW
    if overflow_items:
        audit.gates.append(GateResult("PPT_G2_OVERFLOW", "画布边界零越界", "FAIL", True, f"{len(overflow_items)} 个元素超出画布: {overflow_items[:4]}"))
    else:
        audit.gates.append(GateResult("PPT_G2_OVERFLOW", "画布边界零越界", "PASS", True, "全部元素（含组合内坐标）均在画布安全区内"))

    # PPT_G3_FONT_FLOOR
    if len(undersized_runs) > 3:
        audit.gates.append(
            GateResult("PPT_G3_FONT_FLOOR", f"字号地板 ({font_floor_mode}: >={body_floor}pt)", "FAIL", True, f"发现 {len(undersized_runs)} 处低于 {body_floor}pt: {undersized_runs[:4]}")
        )
    elif undersized_runs or unresolved_font_runs > 0:
        audit.gates.append(
            GateResult("PPT_G3_FONT_FLOOR", f"字号地板 ({font_floor_mode})", "WARN", False, f"偏小 {len(undersized_runs)} 处, 未解析字号 {unresolved_font_runs} 处")
        )
    else:
        audit.gates.append(GateResult("PPT_G3_FONT_FLOOR", f"字号地板 ({font_floor_mode})", "PASS", True, f"抽检正文/表格均达到 {font_floor_mode} 字号地板"))

    # PPT_G3_FONT_FAMILY (real font inspection, no hardcoded PASS)
    if not declared_fonts:
        audit.gates.append(GateResult("PPT_G3_FONT_FAMILY", "PPT 字体显式声明", "WARN", False, "未检测到显式 run 字体声明（依赖主题继承）"))
    else:
        audit.gates.append(GateResult("PPT_G3_FONT_FAMILY", "PPT 字体显式声明", "PASS", False, f"已声明字体: {sorted(declared_fonts)[:5]}"))

    # PPT_G4_RHYTHM
    if len(slide_char_counts) >= 3:
        spread = max(slide_char_counts) - min(slide_char_counts)
        if spread < 30:
            audit.gates.append(GateResult("PPT_G4_RHYTHM", "页面疏密节奏起伏", "WARN", False, f"各页字数过于均匀 (spread={spread})"))
        else:
            audit.gates.append(GateResult("PPT_G4_RHYTHM", "页面疏密节奏起伏", "PASS", False, f"字数分布 {min(slide_char_counts)}~{max(slide_char_counts)} 字，存在节奏起伏"))
    else:
        audit.gates.append(GateResult("PPT_G4_RHYTHM", "页面疏密节奏起伏", "PASS", False, "页数 <=2"))

    # PPT_G0_RENDER: Real LibreOffice + pdftoppm contact sheet (blocking INCOMPLETE if missing/failed)
    lo_bin = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    soffice = str(lo_bin) if lo_bin.exists() else None
    pdftoppm = shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        audit.gates.append(
            GateResult(
                "PPT_G0_RENDER",
                "PPT 真机渲染接触表",
                "INCOMPLETE",
                True,
                f"缺少渲染器: LibreOffice={bool(soffice)}, pdftoppm={bool(pdftoppm)}，无法完成视觉渲染核验",
                fix_hint="安装 LibreOffice.app 与 poppler (pdftoppm) 后重测",
            )
        )
    else:
        render_dir = shots_dir / f"{sample_id}_slides"
        render_dir.mkdir(parents=True, exist_ok=True)
        try:
            lo_profile = (render_dir / "lo_profile").resolve()
            subprocess.run(
                [soffice, "--headless", f"-env:UserInstallation=file://{lo_profile}", "--convert-to", "pdf", "--outdir", str(render_dir), str(path)],
                check=True,
                capture_output=True,
                timeout=60,
            )
            pdf_file = render_dir / (path.stem + ".pdf")
            if not pdf_file.exists():
                raise RuntimeError("PDF 未生成")
            subprocess.run(
                [pdftoppm, "-png", "-r", "100", str(pdf_file), str(render_dir / "slide")],
                check=True,
                capture_output=True,
                timeout=60,
            )
            pngs = sorted(render_dir.glob("slide-*.png"))
            sheet_path = shots_dir / f"{sample_id}_contact.png"
            if _build_contact_sheet(pngs, sheet_path):
                audit.contact_sheet_path = str(sheet_path)
                audit.screenshot_path = str(pngs[0])
                audit.gates.append(GateResult("PPT_G0_RENDER", "PPT 真机渲染接触表", "PASS", True, f"已渲染 {len(pngs)} 页 PNG 并生成接触表"))
            else:
                raise RuntimeError("PNG 接触表生成为空")
        except Exception as exc:
            audit.gates.append(GateResult("PPT_G0_RENDER", "PPT 真机渲染接触表", "INCOMPLETE", True, f"渲染失败: {exc}"))

    return audit
