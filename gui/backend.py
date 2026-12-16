"""Backend service adapters calling remove_ai_watermarks Python APIs cleanly."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ActionResult:
    """Unified GUI result container for any backend operation."""

    title: str
    summary: str
    details: str
    output_path: str | None = None
    extra_rows: list[tuple[str, str, str]] | None = None


def default_clean_path(source: str | Path, suffix: str = "_clean") -> str:
    p = Path(source)
    return str(p.with_name(f"{p.stem}{suffix}{p.suffix}"))


def run_image_identify(source: str) -> ActionResult:
    from remove_ai_watermarks import identify as identify_mod

    report = identify_mod.identify(Path(source), check_visible=True, check_invisible=True)
    lines: list[str] = []
    verdict = "AI 生成" if report.is_ai_generated else ("未检出明确 AI 溯源" if report.is_ai_generated is False else "不确定 / 无溯源")
    lines.append(f"判定结果: {verdict} (置信度: {report.confidence})")
    if report.platform:
        lines.append(f"识别平台: {report.platform}")
    if report.ai_source_kind:
        lines.append(f"来源类型: {report.ai_source_kind}")
    if report.c2pa_validation:
        c2pa = report.c2pa_validation
        lines.append(f"C2PA 校验: {c2pa}")
    if report.watermarks:
        lines.append("\n检测到的水印 / 溯源标记:")
        for wm in report.watermarks:
            lines.append(f"  • {wm}")
    else:
        lines.append("\n未检测到已知可见水印或 AI 溯源元数据。")
    if report.caveats:
        lines.append("\n说明:")
        for cav in report.caveats:
            lines.append(f"  - {cav}")

    summary = f"{verdict} | 平台: {report.platform or '未知'} | 标记数: {len(report.watermarks)}"
    return ActionResult(title="水印与元数据检测完成", summary=summary, details="\n".join(lines))


def run_image_classify_source(source: str) -> ActionResult:
    import remove_ai_watermarks as raiw

    res = raiw.classify_source(source)
    lines = [
        f"预测厂商: {res.label}",
        f"模型子家族: {res.version_subfamily or '未知 / 未细分'}",
        f"是否判定为 AI 合成: {'是' if res.synthetic_detected else '否'}",
        f"合成概率: {res.synthetic_probability:.2%}",
        f"分类置信度: {getattr(res, 'confidence', 'N/A')}",
        f"状态原因: {res.reason}",
        "\n注：来源分类器基于像素统计特征，并非 SynthID 水印解码器。",
    ]
    summary = f"厂商: {res.label} ({res.version_subfamily or '-'}) | AI概率: {res.synthetic_probability:.1%}"
    return ActionResult(title="AI 来源模型分类完成", summary=summary, details="\n".join(lines))


def run_image_visible(
    source: str,
    output: str,
    *,
    backend: str = "auto",
    sensitivity: str = "auto",
    strip_metadata: bool = True,
) -> ActionResult:
    import remove_ai_watermarks as raiw

    report = raiw.remove_visible_detailed(
        source,
        output,
        sensitivity=sensitivity,  # type: ignore[arg-type]
        backend=backend,  # type: ignore[arg-type]
        strip_metadata=strip_metadata,
        write_noop=True,
    )
    lines = [
        f"处理状态: {report.status}",
        f"输出文件: {output}",
        f"去除的可见水印: {', '.join(report.labels) if report.labels else '未检测到已知可见水印（已按设置处理元数据）'}",
    ]
    if getattr(report, "marks", None):
        lines.append("\n逐项检测详情:")
        for m in report.marks:
            lines.append(
                f"  • {m.label}: 状态={m.status}, 修复前={m.confidence_before:.2f}, 修复后={m.confidence_after:.2f}, 后端={m.backend}"
            )
    summary = f"状态: {report.status} | 已去除: {', '.join(report.labels) if report.labels else '无可见水印'}"
    return ActionResult(title="可见水印处理完成", summary=summary, details="\n".join(lines), output_path=output)


def run_image_erase(
    source: str,
    output: str,
    *,
    boxes: list[tuple[int, int, int, int]],
    backend: str = "auto",
    dilate: int = 3,
    strip_metadata: bool = True,
) -> ActionResult:
    from remove_ai_watermarks import image_io, metadata, region_eraser, watermark_registry

    if not boxes:
        raise ValueError("请先在图片上框选至少一个需要擦除的区域。")

    src_path = Path(source)
    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bgr, alpha = image_io.read_bgr_and_alpha(src_path)
    if bgr is None:
        raise ValueError(f"无法读取图片: {source}")

    resolved_backend = watermark_registry.resolve_backend(backend)  # type: ignore[arg-type]
    cleaned = region_eraser.erase(
        bgr,
        boxes=boxes,
        backend=resolved_backend,
        dilate=dilate,
    )
    ok = image_io.write_bgr_with_alpha(
        out_path,
        cleaned,
        alpha,
        display_tags_from=src_path,
        orientation_applied=False,
    )
    if not ok:
        raise OSError(f"写入输出文件失败: {output}")

    if strip_metadata:
        metadata.strip_written_output(out_path)

    box_desc = ", ".join(f"({x},{y},{w},{h})" for x, y, w, h in boxes)
    lines = [
        f"使用后端: {resolved_backend}",
        f"膨胀像素: {dilate} px",
        f"擦除区域 ({len(boxes)} 个): {box_desc}",
        f"清除 AI 元数据: {'是' if strip_metadata else '否'}",
        f"输出文件: {output}",
    ]
    return ActionResult(
        title="框选区域擦除完成",
        summary=f"已擦除 {len(boxes)} 个区域 ({resolved_backend})",
        details="\n".join(lines),
        output_path=output,
    )


def run_image_metadata(source: str, output: str, *, remove: bool = True, keep_standard: bool = True) -> ActionResult:
    from remove_ai_watermarks import metadata

    src_path = Path(source)
    found = metadata.get_ai_metadata(src_path)
    if not remove:
        if found:
            lines = [f"共发现 {len(found)} 条 AI 元数据字段:\n"] + [f"  • {k}: {v}" for k, v in found.items()]
            summary = f"发现 {len(found)} 条 AI 元数据"
        else:
            lines = ["未检测到已知 AI 元数据字段。"]
            summary = "未检测到 AI 元数据"
        return ActionResult(title="元数据检查完成", summary=summary, details="\n".join(lines))

    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    written = metadata.remove_ai_metadata(src_path, out_path, keep_standard=keep_standard)
    lines = [
        f"原文件 AI 元数据字段数: {len(found)}",
        f"保留普通相机/尺寸元数据: {'是' if keep_standard else '否'}",
        f"输出文件: {written}",
    ]
    return ActionResult(
        title="元数据清除完成",
        summary=f"已清除 {len(found)} 条 AI 元数据",
        details="\n".join(lines),
        output_path=str(written),
    )


def run_video_task(
    source: str,
    output: str,
    *,
    mode: str,
    mark: str = "auto",
    backend: str = "cv2",
    temporal_consistency: bool = True,
    keep_standard: bool = True,
    progress_cb: Callable[[int, str], None] | None = None,
) -> ActionResult:
    import remove_ai_watermarks as raiw

    if mode == "identify":
        if progress_cb:
            progress_cb(20, "正在分析视频元数据与帧水印...")
        rep = raiw.identify_video(source, check_visible=True)
        if progress_cb:
            progress_cb(100, "分析完成")
        lines = [
            f"是否 AI 生成: {getattr(rep, 'is_ai_generated', '未知')}",
            f"识别平台: {getattr(rep, 'platform', None) or '未知'}",
            f"置信度: {getattr(rep, 'confidence', '未知')}",
            f"检测到 AI 元数据: {getattr(rep, 'has_ai_metadata', False)}",
            f"可见水印列表: {getattr(rep, 'visible_marks', [])}",
        ]
        summary = f"平台: {getattr(rep, 'platform', None) or '未知'} | AI元数据: {getattr(rep, 'has_ai_metadata', False)}"
        return ActionResult(title="视频检测完成", summary=summary, details="\n".join(lines))

    if mode == "metadata":
        if progress_cb:
            progress_cb(30, "正在无损剥离视频 AI 元数据...")
        res = raiw.remove_video_metadata(source, output, keep_standard=keep_standard)
        if progress_cb:
            progress_cb(100, "元数据清理完成")
        return ActionResult(
            title="视频元数据清除完成",
            summary=f"已输出: {Path(output).name}",
            details=f"结果详情:\n{res}\n\n输出文件: {output}",
            output_path=output,
        )

    if mode == "visible":
        if progress_cb:
            progress_cb(20, "正在去除视频可见水印...")
        res = raiw.remove_video_visible(
            source,
            output,
            mark=mark,
            backend=backend,
            strip_metadata=True,
            temporal_consistency=temporal_consistency,
        )
        if progress_cb:
            progress_cb(100, "视频可见水印处理完成")
        return ActionResult(
            title="视频可见水印处理完成",
            summary=f"已输出: {Path(output).name}",
            details=f"结果详情:\n{res}\n\n输出文件: {output}",
            output_path=output,
        )

    # mode == "all"
    def _cb(stage: str, frac: float) -> None:
        if progress_cb:
            progress_cb(max(0, min(100, int(frac * 100))), f"处理阶段: {stage}")

    res = raiw.remove_video_all(
        source,
        output,
        mark=mark,
        backend=backend,
        temporal_consistency=temporal_consistency,
        include_invisible=False,
        progress_callback=_cb,
    )
    if progress_cb:
        progress_cb(100, "视频一键清理完成")
    return ActionResult(
        title="视频一键清理完成",
        summary=f"已输出: {Path(output).name}",
        details=f"结果详情:\n{res}\n\n输出文件: {output}",
        output_path=output,
    )


def run_batch_task(
    input_dir: str,
    output_dir: str,
    *,
    target: str,  # "media" | "video"
    mode: str,  # "visible" | "metadata" | "all"
    backend: str = "auto",
    progress_cb: Callable[[int, str], None] | None = None,
) -> ActionResult:
    import remove_ai_watermarks as raiw

    Path(output_dir).mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, str]] = []

    if target == "video":
        if progress_cb:
            progress_cb(10, "正在批量处理视频文件夹...")
        vid_backend = "cv2" if backend == "auto" else backend
        summary = raiw.remove_video_batch(
            input_dir,
            output_dir,
            mode=mode,  # type: ignore[arg-type]
            backend=vid_backend,
            include_invisible=False,
        )
        if progress_cb:
            progress_cb(100, "视频批量处理完成")
        items = getattr(summary, "items", None) or getattr(summary, "results", None) or []
        for item in items:
            src = Path(str(getattr(item, "source", getattr(item, "input_path", "")))).name
            status = str(getattr(item, "status", "ok"))
            detail = str(getattr(item, "error", None) or getattr(item, "output", ""))
            rows.append((src, status, detail))
        return ActionResult(
            title="视频批量处理完成",
            summary=f"共处理 {len(rows)} 个视频，输出目录: {output_dir}",
            details=str(summary),
            output_path=output_dir,
            extra_rows=rows,
        )

    # Image / Media batch
    seen = 0

    def _on_progress(path: Path, stage: str, msg: str) -> None:
        nonlocal seen
        seen += 1
        if progress_cb:
            progress_cb(min(95, 5 + seen * 5), f"{path.name}: {stage} {msg}")

    summary_obj = raiw.remove_batch(
        input_dir,
        output_dir,
        mode=mode,  # type: ignore[arg-type]
        backend=backend,  # type: ignore[arg-type]
        include_invisible=False,
        progress=_on_progress,
    )
    if progress_cb:
        progress_cb(100, "批量处理完成")

    for item in getattr(summary_obj, "items", []):
        src_name = Path(str(item.source)).name
        st = getattr(item, "status", "ok")
        msg = getattr(item, "error", None) or getattr(item, "visible_status", None) or str(getattr(item, "output", ""))
        rows.append((src_name, str(st), str(msg)))

    return ActionResult(
        title="批量处理完成",
        summary=f"共处理 {len(rows)} 个文件，输出目录: {output_dir}",
        details=f"输入目录: {input_dir}\n输出目录: {output_dir}\n模式: {mode}\n文件数: {len(rows)}",
        output_path=output_dir,
        extra_rows=rows,
    )
