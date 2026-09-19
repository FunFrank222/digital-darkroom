"""Build the course report from the supplied Jimei University template."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / ".codex_tmp" / "converted" / "数字信号与图像处理大作业模板.docx"
ASSETS = ROOT / "docs" / "report_assets"
OUTPUT = ROOT / "docs" / "数字暗房课程设计报告初稿.docx"
UI_SCREENSHOT = ROOT / ".codex_tmp" / "ui_qa" / "advanced-dehaze.png"


def set_run_font(run, east_asia: str = "宋体", western: str = "Times New Roman", size: float = 12, bold: bool = False) -> None:
    run.font.name = western
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)
    r_pr = run._element.get_or_add_rPr()
    fonts = r_pr.get_or_add_rFonts()
    fonts.set(qn("w:ascii"), western)
    fonts.set(qn("w:hAnsi"), western)
    fonts.set(qn("w:eastAsia"), east_asia)


def replace_paragraph_text_preserving_shapes(paragraph, text: str) -> None:
    text_nodes = paragraph._p.xpath(".//w:t")
    if text_nodes:
        text_nodes[0].text = text
        for node in text_nodes[1:]:
            node.text = ""
        return
    run = paragraph.add_run(text)
    set_run_font(run)


def remove_element(element) -> None:
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def configure_styles(document: Document) -> None:
    styles = document.styles
    body = styles.add_style("Report Body", 1)
    body.font.name = "Times New Roman"
    body.font.size = Pt(12)
    body._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    body.paragraph_format.first_line_indent = Pt(24)
    body.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    body.paragraph_format.space_after = Pt(0)
    body.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for name, size, outline in (("Heading 1", 15, 0), ("Heading 2", 13, 1), ("Heading 3", 12, 2)):
        try:
            style = styles[name]
        except KeyError:
            style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH, builtin=True)
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        style.paragraph_format.space_before = Pt(10 if outline else 14)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.keep_with_next = True
        p_pr = style._element.get_or_add_pPr()
        outline_element = p_pr.find(qn("w:outlineLvl"))
        if outline_element is None:
            outline_element = OxmlElement("w:outlineLvl")
            p_pr.append(outline_element)
        outline_element.set(qn("w:val"), str(outline))

    caption = styles.add_style("Report Caption", 1)
    caption.font.name = "Times New Roman"
    caption.font.size = Pt(10.5)
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(4)
    caption.paragraph_format.space_after = Pt(8)
    caption.paragraph_format.keep_with_next = False


def add_page_break(document: Document) -> None:
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def add_body(document: Document, text: str, *, indent: bool = True) -> None:
    paragraph = document.add_paragraph(style="Report Body")
    if not indent:
        paragraph.paragraph_format.first_line_indent = Pt(0)
    run = paragraph.add_run(text)
    set_run_font(run)


def add_heading(document: Document, text: str, level: int = 1) -> None:
    paragraph = document.add_paragraph(style=f"Heading {level}")
    run = paragraph.add_run(text)
    set_run_font(run, east_asia="黑体", size={1: 15, 2: 13, 3: 12}[level], bold=True)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin_name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin_name}"))
        if node is None:
            node = OxmlElement(f"w:{margin_name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "6")
        node.set(qn("w:color"), "D9D9D9")
        borders.append(node)


def add_table(document: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    repeat_table_header(table.rows[0])
    all_rows = [headers] + rows
    for row_index, values in enumerate(all_rows):
        row = table.rows[0] if row_index == 0 else table.add_row()
        for column_index, value in enumerate(values):
            cell = row.cells[column_index]
            if widths:
                cell.width = Cm(widths[column_index])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell)
            set_cell_shading(cell, "26344D" if row_index == 0 else ("F2F6FA" if row_index % 2 == 0 else "FFFFFF"))
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if column_index == 0 or len(value) < 14 else WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.15
            run = paragraph.add_run(value)
            set_run_font(run, size=9.5, bold=row_index == 0)
            if row_index == 0:
                run.font.color.rgb = RGBColor(255, 255, 255)
    document.add_paragraph().paragraph_format.space_after = Pt(1)


def add_figure(document: Document, path: Path, caption: str, width_cm: float = 15.8) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    for properties in run._r.xpath(".//wp:docPr"):
        properties.set("title", caption)
        properties.set("descr", caption)
    cap = document.add_paragraph(style="Report Caption")
    cap_run = cap.add_run(caption)
    set_run_font(cap_run, size=10.5)


def add_reference(document: Document, number: int, text: str) -> None:
    paragraph = document.add_paragraph(style="Report Body")
    paragraph.paragraph_format.first_line_indent = Pt(0)
    paragraph.paragraph_format.left_indent = Pt(24)
    paragraph.paragraph_format.first_line_indent = Pt(-24)
    paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.line_spacing = 1.15
    run = paragraph.add_run(f"[{number}] {text}")
    set_run_font(run, size=10.5)


def add_abstract_page(document: Document) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(14)
    run = title.add_run("基于 PySide6 和 OpenCV 的非破坏式修图软件设计与实现")
    set_run_font(run, east_asia="黑体", size=18, bold=True)
    paragraph = document.add_paragraph(style="Report Body")
    paragraph.paragraph_format.first_line_indent = Pt(0)
    prefix = paragraph.add_run("摘要：")
    set_run_font(prefix, east_asia="黑体", bold=True)
    body = paragraph.add_run(
        "本报告设计并实现了一款名为“数字暗房”的 Windows 桌面修图软件。"
        "系统使用 Python、PySide6、OpenCV、NumPy 和 Pillow，通过操作序列与 QUndoStack 实现非破坏式编辑。"
        "软件提供裁剪、旋转、光感、亮度、曝光、对比度、曲线、直方图均衡化、饱和度、HSL、色温、色调、锐化、平滑、文字及水印等基础功能，"
        "并实现暗通道先验去雾、YuNet 人脸检测和仅人脸区域美颜。耗时预览在 QThreadPool 中执行，主线程使用代次标识丢弃过期结果。"
        "最终 39 项自动化测试全部通过。在当前机器上，人工有雾图的信息熵由 5.5777 增加到 6.4631，平均梯度由 2.6546 增加到 4.3241；"
        "美颜框外像素平均绝对误差为 0。这些结果说明系统的核心功能、编辑流程与异常边界均可用自动化证据验证。"
    )
    set_run_font(body)
    keywords = document.add_paragraph(style="Report Body")
    keywords.paragraph_format.first_line_indent = Pt(0)
    label = keywords.add_run("关键词：")
    set_run_font(label, east_asia="黑体", bold=True)
    value = keywords.add_run("数字图像处理；非破坏式编辑；暗通道去雾；人脸检测；PySide6")
    set_run_font(value)


def add_english_abstract(document: Document) -> None:
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(14)
    run = title.add_run("Design and Implementation of a Non-destructive Photo Editor with PySide6 and OpenCV")
    set_run_font(run, size=17, bold=True)
    paragraph = document.add_paragraph(style="Report Body")
    paragraph.paragraph_format.first_line_indent = Pt(0)
    label = paragraph.add_run("Abstract: ")
    set_run_font(label, bold=True)
    body = paragraph.add_run(
        "This report presents Digital Darkroom, a Windows desktop photo editor implemented with Python, PySide6, OpenCV, NumPy and Pillow. "
        "The application stores editing parameters as an operation sequence and uses QUndoStack to provide non-destructive undo and redo. "
        "It implements crop, rotation, tonal and color adjustment, curves, histogram equalization, smoothing, sharpening, text and watermark tools. "
        "Advanced functions include dark-channel-prior dehazing, YuNet face detection and feathered face-local beautification. "
        "Time-consuming previews run in QThreadPool workers, while generation tokens prevent stale results from replacing newer previews. "
        "All 39 automated tests passed. On the measured synthetic haze case, entropy increased from 5.5777 to 6.4631 and average gradient increased from 2.6546 to 4.3241. "
        "The mean absolute difference outside the selected face box was exactly zero, confirming the processing boundary."
    )
    set_run_font(body)
    keywords = document.add_paragraph(style="Report Body")
    keywords.paragraph_format.first_line_indent = Pt(0)
    key_label = keywords.add_run("Key words: ")
    set_run_font(key_label, bold=True)
    key_text = keywords.add_run("digital image processing; non-destructive editing; dehazing; face detection; PySide6")
    set_run_font(key_text)


def build() -> Path:
    if not REFERENCE.exists():
        raise FileNotFoundError(f"Missing converted template: {REFERENCE}")
    metrics = json.loads((ASSETS / "metrics.json").read_text(encoding="utf-8"))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCE, OUTPUT)
    document = Document(OUTPUT)
    configure_styles(document)

    cover_values = {
        10: "数字信号与图像处理",
        11: "大作业报告",
        14: "学院  计算机工程学院    班级  ______",
        15: "姓名  ______          学号  ______",
        16: "成    绩                      指导教师  陈杰",
        17: "评    语",
        22: "2026 年 9 月",
    }
    for index, value in cover_values.items():
        replace_paragraph_text_preserving_shapes(document.paragraphs[index], value)

    # Keep the complete template cover (including legacy VML logo and review box),
    # remove only the sample report body, then append the real report.
    for paragraph in list(document.paragraphs[23:]):
        remove_element(paragraph._p)
    add_abstract_page(document)
    add_page_break(document)
    add_english_abstract(document)
    add_page_break(document)

    add_heading(document, "0  引言设计目的与内容")
    add_body(document, "本课程作业的目标不只是调用若干图像处理函数，而是把算法、交互、文件管理、撤销历史、错误处理和实验验证组织成一个完整的修图系统。为此，项目把课程中的灰度变换、颜色空间、直方图、滤波、几何变换和图像恢复知识落地到可视化界面中。")
    add_body(document, "系统名称为“数字暗房”。它以保留原图的非破坏式编辑为核心，将裁剪、旋转、光线、颜色、细节、去雾、水印和人脸美颜统一为可重放的操作管线。本报告介绍开发环境、设计思想、系统结构、核心算法、调试方法和定量实验结果。")

    add_heading(document, "1  开发环境")
    env = metrics["environment"]
    add_table(
        document,
        ["项目", "配置或用途"],
        [
            ["操作系统", env["platform"]],
            ["Python", env["python"]],
            ["PySide6", "Qt 桌面界面、信号槽、撤销栈和线程池"],
            ["OpenCV", f"{env['opencv']}；图像处理、编解码、YuNet DNN 推理"],
            ["NumPy", f"{env['numpy']}；像素数组与数值计算"],
            ["Pillow", "中文文字和透明水印绘制"],
            ["pytest", "39 项功能、边界、回归与界面冒烟测试"],
            ["PyInstaller", "Windows onedir 可执行版本打包"],
            ["逻辑处理器", f"{env['logical_cpu_count']} 个逻辑处理器"],
        ],
        widths=[4.0, 11.0],
    )
    add_body(document, "项目目录使用 src/photo_editor 包组织源码，tests 保存自动化测试，models 保存 YuNet ONNX 模型，docs 保存实验数据、报告和答辩材料。Git 使用功能分支与里程碑标签，可回退到骨架、MVP、基础功能和高级功能等任一稳定状态。")

    add_heading(document, "2  设计思想与系统结构")
    add_heading(document, "2.1  设计思想", 2)
    add_body(document, "第一个设计原则是非破坏式。ImageDocument 始终保留原始像素，已确认的编辑保存为 EditOperation 序列，预览只在内存中生成临时结果。这种结构使撤销和重做只改变操作序列，也避免对同一张图反复压缩和量化。")
    add_body(document, "第二个原则是参数语义明确。亮度用加性偏移，曝光用 2 的 EV 次方缩放，对比度围绕中性点伸缩，光感通过中间调权重减少两端剪切。饱和度、HSL、色温和绿-洋红色调在合适的颜色空间内处理，避免多个按钮实际调用同一公式。")
    add_body(document, "第三个原则是耗时任务与界面分离。去雾、人脸检测和美颜预览使用 QRunnable 提交至 QThreadPool。任务只处理图像副本，通过信号返回结果；主线程比较任务代次，过期结果直接丢弃。")
    add_figure(document, ASSETS / "workflow.png", "图 1  非破坏式编辑流程", 16.0)

    add_heading(document, "2.2  系统结构", 2)
    add_body(document, "系统分为界面交互、文档与历史、图像处理、资源与输出四层。界面层不直接修改图像数组，而是构造操作参数；文档层维护原图、操作序列与缓存；处理层是无 Qt 依赖的纯函数，方便单元测试；资源层负责模型、字体、文件编解码和打包。")
    add_figure(document, ASSETS / "architecture.png", "图 2  数字暗房系统架构", 15.5)
    if UI_SCREENSHOT.exists():
        add_figure(document, UI_SCREENSHOT, "图 3  高级功能界面与去雾预览", 15.5)

    add_heading(document, "2.3  核心功能实现", 2)
    add_heading(document, "2.3.1  光线与颜色调整", 3)
    add_body(document, "调整管线先把 uint8 像素转换为 float32 的 0~1 范围，再按固定顺序执行亮度、曝光、对比度、光感、饱和度和曲线 LUT，最后统一裁剪并转回 uint8。彩色直方图均衡化只处理 LAB 的 L 通道，以减少 RGB 分通道均衡导致的色偏。HSL 工具将色相环分为八个区域，相邻区域采用线性权重过渡。")
    add_heading(document, "2.3.2  锐化平滑和文字水印", 3)
    add_body(document, "锐化采用反遮罩思路，将原图与高斯模糊图之差按强度加回原图。平滑同时提供高斯和双边滤波，前者速度快，后者在空间距离之外还考虑灰度差，更能保留边缘。中文文字与水印由 Pillow 在 RGBA 图层上绘制，再通过 alpha blending 合成；位置和尺寸使用相对参数，从而适配不同分辨率。")
    add_heading(document, "2.3.3  暗通道先验去雾", 3)
    add_body(document, "去雾模块先在局部窗口中对 RGB 三通道取最小值，通过腐蚀得到暗通道；再从最亮的 0.1% 暗通道像素中估计大气光，并估计透射率。透射率优先使用 OpenCV guidedFilter 细化，无该模块时退化为双边滤波。恢复时用最小透射率限制分母，再用强度参数与原图混合，降低过度恢复的风险。")
    add_heading(document, "2.3.4  人脸检测与仅人脸美颜", 3)
    add_body(document, "人脸检测使用 OpenCV Zoo 的 YuNet 2026may ONNX 模型。检测结果先裁剪到画面范围，再以检测框形式预览，该标记不进入导出管线。美颜在每个人脸框内生成椭圆蒙版，高斯羽化后再与检测框相乘。蒙版内使用双边滤波和轻微提亮，蒙版外保持原像素。对含中文的工程路径，模型会复制到 ASCII 临时路径后加载，避免部分 OpenCV Windows 构建的路径兼容问题。")

    add_heading(document, "3  测试与分析")
    add_heading(document, "3.1  测试方法与功能结果", 2)
    add_body(document, "测试分为算法单元测试、文档管线测试、界面冒烟测试、异步任务测试、异常边界测试和定量实验。pytest 在独立临时目录中运行，共 39 项测试，全部通过。此外，每次打包前都由 PowerShell 脚本先运行测试，失败时不生成可执行文件。")
    add_table(
        document,
        ["类别", "核心用例", "结果"],
        [
            ["文件", "中文路径、损坏图片、不支持扩展名、RGBA PNG 往返", "通过"],
            ["基础算法", "参数 0 恒等、最小/最大参数、尺寸与数组类型", "通过"],
            ["高级算法", "去雾、文字/PNG 水印、美颜框外不变", "通过"],
            ["界面", "窗口启动、面板应用、撤销重做、后台美颜预览", "通过"],
            ["模型异常", "YuNet 模型缺失时抛出可理解的 FaceModelError", "通过"],
            ["工程质量", "compileall、git diff --check、模型 SHA256", "通过"],
        ],
        widths=[3.0, 9.7, 2.3],
    )

    add_heading(document, "3.2  平滑图像质量实验", 2)
    denoise = metrics["denoise"]
    add_body(document, f"实验对确定性测试图添加标准差为 {denoise['noise_sigma']} 的高斯噪声，分别使用高斯平滑和双边平滑。含噪图的 PSNR 为 {denoise['noisy_psnr_db']:.3f} dB，高斯平滑后为 {denoise['gaussian_psnr_db']:.3f} dB，双边平滑后为 {denoise['bilateral_psnr_db']:.3f} dB。全局 SSIM 分别为 {denoise['noisy_global_ssim']:.5f}、{denoise['gaussian_global_ssim']:.5f} 和 {denoise['bilateral_global_ssim']:.5f}。两种滤波均显著改善噪声图，双边滤波在该样例上的 PSNR 和 SSIM 更高，对几何边界的保留也更明显。")
    add_figure(document, ASSETS / "denoise_comparison.png", "图 4  高斯平滑与双边平滑对比", 16.0)

    add_heading(document, "3.3  去雾质量实验", 2)
    haze = metrics["dehaze"]
    add_body(document, f"去雾实验使用透射率 {haze['synthetic_transmission']:.2f} 生成人工有雾图，去雾强度为 {haze['strength']}，暗通道窗口为 {haze['window']}，最小透射率为 {haze['min_transmission']}%。处理后信息熵从 {haze['hazy_entropy']:.4f} 提高到 {haze['restored_entropy']:.4f}，平均梯度从 {haze['hazy_average_gradient']:.4f} 提高到 {haze['restored_average_gradient']:.4f}，灰度标准差从 {haze['hazy_contrast_std']:.4f} 提高到 {haze['restored_contrast_std']:.4f}。相对无雾参考图的 PSNR 从 {haze['hazy_psnr_to_reference_db']:.3f} dB 提高到 {haze['restored_psnr_to_reference_db']:.3f} dB。这表明算法在该可控样例上增强了细节和对比度。但信息熵、梯度和对比度都不是主观画质的等价量，因此只作辅助指标。")
    add_figure(document, ASSETS / "dehaze_comparison.png", "图 5  人工有雾图的暗通道去雾结果", 16.0)

    add_heading(document, "3.4  人脸与美颜边界验证", 2)
    beauty = metrics["beauty"]
    face = metrics["face_detection"]
    add_body(document, f"美颜测试在固定人脸框内执行强度 60 的双边平滑和 8% 提亮。人脸框内平均绝对误差为 {beauty['inside_mean_absolute_error']:.5f}，框外平均绝对误差为 {beauty['outside_mean_absolute_error']:.1f}。框外误差为 0 直接证明算法没有修改背景像素。羽化蒙版在框内产生平滑过渡，避免了硬边界。")
    if face["executed"]:
        add_body(document, f"YuNet 在 OpenCV 示例人像上检出 {face['detected_faces']} 张人脸，检测框为 {face['boxes'][0]}，当次耗时 {face['elapsed_ms']:.2f} ms。该结果用于验证模型集成，不代表对复杂多人、遮挡或大角度侧脸场景的完整准确率评估。")
    add_figure(document, ASSETS / "beauty_comparison.png", "图 6  仅人脸框内美颜的边界效果", 16.0)
    if (ASSETS / "face_detection.png").exists():
        add_figure(document, ASSETS / "face_detection.png", "图 7  YuNet 人脸检测集成验证", 8.0)

    add_heading(document, "3.5  性能测试", 2)
    add_body(document, "性能测试将同一张测试图缩放到 1 MP、4 MP 和 12 MP，对包含亮度、曝光、对比度、饱和度和光感的处理管线连续运行 3 次取均值。测试为 CPU 时间数据，将受处理器、内存和 OpenCV 版本影响。")
    perf_rows = [[row["size"], f"{row['pixels']:,}", f"{row['tone_pipeline_ms']:.2f}"] for row in metrics["performance"]]
    perf_rows.append(["0.39 MP 去雾", "393,216", f"{haze['mean_elapsed_ms']:.2f}"])
    add_table(document, ["图像规模", "像素数", "平均耗时 ms"], perf_rows, widths=[5.0, 5.0, 5.0])
    add_body(document, "结果显示色调管线耗时随像素数近似线性增长。12 MP 原图完整重算约需 1 s，因此交互预览应优先使用限尺寸图像，导出时再对原尺寸图像执行管线。去雾、检测和美颜均已放入后台线程，即使单次计算增大，Qt 主事件循环仍可响应。")

    add_heading(document, "3.6  调试过程中的关键问题", 2)
    add_body(document, "第一个问题是 Windows 中文路径。OpenCV 的某些文件 API 和 DNN 构建对非 ASCII 路径支持不一致。图片读写因此改为 numpy.fromfile + cv2.imdecode 与 cv2.imencode + tofile；YuNet 模型则在必要时复制到临时 ASCII 路径。第二个问题是异步任务对象的生命周期，最终由主窗口保留活动任务引用，直到完成信号被主线程处理，消除了测试中的偶发超时。")

    add_heading(document, "4  结束语")
    add_body(document, "项目已完成课程任务书要求的基础修图功能和高级功能，并在功能之外建立了非破坏式文档模型、统一撤销栈、异步任务、自动化测试、可重现实验脚本、Git 里程碑和 Windows 打包配置。这使课程中的图像处理算法与软件工程流程形成了一个可演示、可验证和可回退的完整系统。")
    add_body(document, "当前局限主要有四点：暗通道先验在天空或大面积亮色区域可能估计失败；YuNet 对极小、遮挡和大角度侧脸仍可能漏检；人脸蒙版基于检测框而非像素级分割；项目尚未实现参数工程文件的长期保存。后续可加入多尺度预览缓存、人脸语义分割、GPU 推理和项目文件序列化，并在更多真实有雾与人像数据上完成统计评估。")

    add_page_break(document)
    add_heading(document, "参考文献")
    references = [
        "集美大学. 数字信号与图像处理实践作业任务书[Z].",
        "Qt Company. Qt for Python Documentation[EB/OL]. https://doc.qt.io/qtforpython-6/ (accessed 2026-09-19).",
        "Qt Company. QUndoStack Class[EB/OL]. https://doc.qt.io/qtforpython-6/PySide6/QtGui/QUndoStack.html (accessed 2026-09-19).",
        "OpenCV. OpenCV Documentation[EB/OL]. https://docs.opencv.org/ (accessed 2026-09-19).",
        "He K, Sun J, Tang X. Single Image Haze Removal Using Dark Channel Prior[C]//CVPR. 2009: 1956-1963. DOI: 10.1109/CVPR.2009.5206515.",
        "Wu W, Peng H, Yu S. YuNet: A Tiny Millisecond-level Face Detector[J]. Machine Intelligence Research, 2023, 20(5): 656-665.",
        "OpenCV. YuNet Model Documentation and License[EB/OL]. https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet (accessed 2026-09-19).",
        "Wang Z, Bovik A C, Sheikh H R, et al. Image Quality Assessment: From Error Visibility to Structural Similarity[J]. IEEE Transactions on Image Processing, 2004, 13(4): 600-612. DOI: 10.1109/TIP.2003.819861.",
        "Pillow Contributors. Pillow Documentation[EB/OL]. https://pillow.readthedocs.io/ (accessed 2026-09-19).",
        "PyInstaller Development Team. PyInstaller Manual[EB/OL]. https://pyinstaller.org/en/stable/ (accessed 2026-09-19).",
    ]
    for index, reference in enumerate(references, start=1):
        add_reference(document, index, reference)

    core_properties = document.core_properties
    core_properties.title = "数字暗房课程设计报告初稿"
    core_properties.subject = "数字信号与图像处理大作业"
    core_properties.author = "【请填写】"
    core_properties.keywords = "数字图像处理, PySide6, OpenCV, 去雾, 人脸检测"
    document.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build())
