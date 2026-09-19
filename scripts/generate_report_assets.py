"""Generate reproducible report figures and measured quality/performance data."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
from pathlib import Path
from statistics import mean
from time import perf_counter

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from photo_editor.advanced.dehaze import dehaze
from photo_editor.advanced.face import FaceDetector, beautify_faces, draw_face_boxes
from photo_editor.operations.basic import apply_adjustments, apply_detail


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "docs" / "report_assets"


def font(size: int, bold: bool = False):
    names = ("msyhbd.ttc", "msyh.ttc") if bold else ("msyh.ttc", "simhei.ttf")
    for name in names:
        path = Path("C:/Windows/Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def save_rgb(path: Path, pixels: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).save(path)


def clean_test_image(height: int = 512, width: int = 768) -> np.ndarray:
    """Return a deterministic image with gradients, edges and smooth regions."""

    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    red = np.broadcast_to(45 + 175 * x, (height, width))
    green = np.broadcast_to(40 + 155 * y, (height, width))
    blue = 65 + 125 * (1 - x) * (1 - y)
    image = np.stack((red, green, blue), axis=2)
    image = np.clip(image, 0, 255).astype(np.uint8)
    cv2.rectangle(image, (55, 60), (265, 235), (220, 75, 55), -1)
    cv2.circle(image, (535, 155), 105, (55, 185, 105), -1, cv2.LINE_AA)
    cv2.line(image, (65, 405), (705, 315), (242, 225, 90), 18, cv2.LINE_AA)
    cv2.putText(image, "DSP", (295, 390), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (245, 245, 245), 5, cv2.LINE_AA)
    return image


def psnr(reference: np.ndarray, candidate: np.ndarray) -> float:
    mse = float(np.mean((reference.astype(np.float32) - candidate.astype(np.float32)) ** 2))
    return float("inf") if mse == 0 else 10.0 * math.log10((255.0**2) / mse)


def global_ssim(reference: np.ndarray, candidate: np.ndarray) -> float:
    """Compute the standard global SSIM formula on luminance."""

    ref = cv2.cvtColor(reference, cv2.COLOR_RGB2GRAY).astype(np.float64)
    out = cv2.cvtColor(candidate, cv2.COLOR_RGB2GRAY).astype(np.float64)
    mu_x, mu_y = float(ref.mean()), float(out.mean())
    var_x, var_y = float(ref.var()), float(out.var())
    covariance = float(np.mean((ref - mu_x) * (out - mu_y)))
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    return ((2 * mu_x * mu_y + c1) * (2 * covariance + c2)) / (
        (mu_x**2 + mu_y**2 + c1) * (var_x + var_y + c2)
    )


def entropy(pixels: np.ndarray) -> float:
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
    histogram = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    probabilities = histogram[histogram > 0] / histogram.sum()
    return float(-np.sum(probabilities * np.log2(probabilities)))


def average_gradient(pixels: np.ndarray) -> float:
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return float(np.mean(np.hypot(gx, gy)))


def contrast(pixels: np.ndarray) -> float:
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY).astype(np.float32)
    return float(gray.std())


def comparison_figure(path: Path, panels: list[tuple[str, np.ndarray]]) -> None:
    thumb_width, thumb_height = 640, 426
    margin, label_height = 28, 62
    canvas = Image.new(
        "RGB",
        (margin + len(panels) * (thumb_width + margin), thumb_height + label_height + margin * 2),
        "#F3F4F6",
    )
    draw = ImageDraw.Draw(canvas)
    label_font = font(26, bold=True)
    for index, (label, pixels) in enumerate(panels):
        thumb = Image.fromarray(pixels).resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
        left = margin + index * (thumb_width + margin)
        canvas.paste(thumb, (left, margin + label_height))
        box = draw.textbbox((0, 0), label, font=label_font)
        draw.text(
            (left + (thumb_width - (box[2] - box[0])) / 2, margin + 8),
            label,
            fill="#111827",
            font=label_font,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)


def architecture_figure(path: Path) -> None:
    width, height = 1500, 850
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    title_font, node_font, detail_font = font(40, True), font(28, True), font(22)
    draw.text((width / 2, 55), "数字暗房系统架构", anchor="ma", font=title_font, fill="#111827")
    nodes = [
        ("界面交互层", "PySide6  画布  参数面板  状态反馈"),
        ("文档与历史层", "ImageDocument  QUndoStack  非破坏式操作序列"),
        ("图像处理层", "OpenCV  NumPy  Pillow  基础算法与高级算法"),
        ("资源与输出层", "YuNet ONNX  字体  图片编解码  PyInstaller"),
    ]
    top, node_h, gap = 145, 125, 58
    for index, (name, detail) in enumerate(nodes):
        y = top + index * (node_h + gap)
        fill = "#172033" if index % 2 == 0 else "#26344D"
        draw.rounded_rectangle((215, y, 1285, y + node_h), radius=18, fill=fill, outline="#CF9F55", width=3)
        draw.text((270, y + 30), name, font=node_font, fill="#F5C97A")
        draw.text((570, y + 36), detail, font=detail_font, fill="white")
        if index < len(nodes) - 1:
            arrow_y = y + node_h
            draw.line((750, arrow_y + 8, 750, arrow_y + gap - 12), fill="#64748B", width=5)
            draw.polygon([(738, arrow_y + gap - 22), (762, arrow_y + gap - 22), (750, arrow_y + gap - 5)], fill="#64748B")
    canvas.save(path)


def workflow_figure(path: Path) -> None:
    width, height = 1800, 480
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    title_font, node_font = font(38, True), font(25, True)
    draw.text((width / 2, 48), "非破坏式处理流程", anchor="ma", font=title_font, fill="#111827")
    labels = ["读取原图", "记录参数", "预览渲染", "撤销重做", "原尺寸导出"]
    colors = ["#172033", "#26344D", "#34506C", "#26344D", "#172033"]
    start_x, box_w, box_h, gap, y = 95, 275, 100, 65, 195
    for index, label in enumerate(labels):
        x = start_x + index * (box_w + gap)
        draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=18, fill=colors[index], outline="#CF9F55", width=3)
        draw.text((x + box_w / 2, y + box_h / 2), label, anchor="mm", font=node_font, fill="white")
        if index < len(labels) - 1:
            x1, x2, mid_y = x + box_w + 10, x + box_w + gap - 12, y + box_h / 2
            draw.line((x1, mid_y, x2, mid_y), fill="#64748B", width=5)
            draw.polygon([(x2 - 12, mid_y - 12), (x2 - 12, mid_y + 12), (x2 + 5, mid_y)], fill="#64748B")
    draw.text((width / 2, 375), "原图始终保留  ·  操作以参数序列表示  ·  导出时重算", anchor="mm", font=font(23), fill="#475569")
    canvas.save(path)


def benchmark(function, repeats: int = 3) -> tuple[float, object]:
    timings, result = [], None
    for _ in range(repeats):
        started = perf_counter()
        result = function()
        timings.append((perf_counter() - started) * 1000)
    return mean(timings), result


def generate(output: Path, face_image: Path | None) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    clean = clean_test_image()
    rng = np.random.default_rng(20260918)

    noisy = np.clip(clean.astype(np.float32) + rng.normal(0, 18, clean.shape), 0, 255).astype(np.uint8)
    gaussian = apply_detail(noisy, smooth=80, smooth_mode="高斯")
    bilateral = apply_detail(noisy, smooth=80, smooth_mode="双边")
    comparison_figure(
        output / "denoise_comparison.png",
        [("含噪图像", noisy), ("高斯平滑", gaussian), ("双边平滑", bilateral)],
    )

    haze = np.clip(clean.astype(np.float32) * 0.52 + 235.0 * 0.48, 0, 255).astype(np.uint8)
    restored = dehaze(haze, strength=72, window=15, min_transmission=12)
    comparison_figure(
        output / "dehaze_comparison.png",
        [("人工有雾图", haze), ("暗通道去雾", restored), ("无雾参考图", clean)],
    )

    face_box = [215, 90, 310, 350]
    beauty_source = clean_test_image(540, 760)
    beauty_source[90:440, 215:525] = cv2.resize(clean[40:390, 230:540], (310, 350))
    beautified = beautify_faces(beauty_source, [face_box], smooth=60, brighten=8)
    comparison_figure(
        output / "beauty_comparison.png",
        [("美颜前", beauty_source), ("仅人脸区域美颜", beautified)],
    )
    box_mask = np.zeros(beauty_source.shape[:2], dtype=bool)
    x, y, w, h = face_box
    box_mask[y : y + h, x : x + w] = True
    absolute_difference = np.abs(beautified.astype(np.float32) - beauty_source.astype(np.float32))

    performance = []
    for label, (height, width) in {
        "1 MP": (1000, 1000),
        "4 MP": (2000, 2000),
        "12 MP": (3000, 4000),
    }.items():
        sample = cv2.resize(clean, (width, height), interpolation=cv2.INTER_LINEAR)
        elapsed, result = benchmark(
            lambda sample=sample: apply_adjustments(
                sample, brightness=8, exposure=3, contrast=12, saturation=10, light=8
            ),
            repeats=3,
        )
        assert isinstance(result, np.ndarray) and result.shape == sample.shape
        performance.append({"size": label, "pixels": width * height, "tone_pipeline_ms": round(elapsed, 2)})

    dehaze_time, _ = benchmark(lambda: dehaze(haze, strength=72, window=15, min_transmission=12), repeats=3)
    face_result = {"executed": False, "detected_faces": None, "elapsed_ms": None}
    if face_image and face_image.exists():
        encoded = np.fromfile(face_image, dtype=np.uint8)
        bgr = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if bgr is not None:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            started = perf_counter()
            boxes = FaceDetector().detect(rgb)
            elapsed = (perf_counter() - started) * 1000
            save_rgb(output / "face_detection.png", draw_face_boxes(rgb, boxes))
            if boxes:
                beauty_source = rgb
                beautified = beautify_faces(beauty_source, boxes, smooth=60, brighten=8)
                comparison_figure(
                    output / "beauty_comparison.png",
                    [("美颜前", beauty_source), ("仅人脸区域美颜", beautified)],
                )
                box_mask = np.zeros(beauty_source.shape[:2], dtype=bool)
                for x, y, w, h in boxes:
                    box_mask[y : y + h, x : x + w] = True
                absolute_difference = np.abs(
                    beautified.astype(np.float32) - beauty_source.astype(np.float32)
                )
                face_box = boxes[0]
            face_result = {
                "executed": True,
                "source": face_image.name,
                "detected_faces": len(boxes),
                "boxes": boxes,
                "elapsed_ms": round(elapsed, 2),
            }

    architecture_figure(output / "architecture.png")
    workflow_figure(output / "workflow.png")
    metrics = {
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "logical_cpu_count": os.cpu_count(),
        },
        "denoise": {
            "noise_sigma": 18,
            "noisy_psnr_db": round(psnr(clean, noisy), 3),
            "gaussian_psnr_db": round(psnr(clean, gaussian), 3),
            "bilateral_psnr_db": round(psnr(clean, bilateral), 3),
            "noisy_global_ssim": round(global_ssim(clean, noisy), 5),
            "gaussian_global_ssim": round(global_ssim(clean, gaussian), 5),
            "bilateral_global_ssim": round(global_ssim(clean, bilateral), 5),
        },
        "dehaze": {
            "synthetic_transmission": 0.52,
            "strength": 72,
            "window": 15,
            "min_transmission": 12,
            "hazy_entropy": round(entropy(haze), 4),
            "restored_entropy": round(entropy(restored), 4),
            "hazy_average_gradient": round(average_gradient(haze), 4),
            "restored_average_gradient": round(average_gradient(restored), 4),
            "hazy_contrast_std": round(contrast(haze), 4),
            "restored_contrast_std": round(contrast(restored), 4),
            "hazy_psnr_to_reference_db": round(psnr(clean, haze), 3),
            "restored_psnr_to_reference_db": round(psnr(clean, restored), 3),
            "mean_elapsed_ms": round(dehaze_time, 2),
        },
        "beauty": {
            "face_box": face_box,
            "inside_mean_absolute_error": round(float(absolute_difference[box_mask].mean()), 5),
            "outside_mean_absolute_error": round(float(absolute_difference[~box_mask].mean()), 5),
        },
        "face_detection": face_result,
        "performance": performance,
        "method_note": "所有数据均由本脚本在当前机器上生成；无参考去雾指标仅作辅助观察。",
    }
    (output / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--face-image", type=Path)
    args = parser.parse_args()
    metrics = generate(args.output.resolve(), args.face_image.resolve() if args.face_image else None)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
