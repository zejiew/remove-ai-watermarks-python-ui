"""Main PySide6 window for Remove AI Watermarks Studio."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.backend import (
    ActionResult,
    default_clean_path,
    run_batch_task,
    run_image_classify_source,
    run_image_erase,
    run_image_identify,
    run_image_metadata,
    run_image_visible,
    run_video_task,
)
from gui.canvas import ImageCanvas
from gui.worker import QtLogEmitter, QtLogHandler, TaskWorker

VIDEO_MARKS = [
    "auto",
    "sora",
    "veo",
    "seedance",
    "doubao",
    "dola",
    "hailuo",
    "vidu",
    "wan",
    "qwen",
    "pixverse",
    "luma",
    "heygen",
    "sync_labs",
    "tiktok_ai",
    "kling",
]


class MainWindow(QMainWindow):
    """Primary desktop window for Remove AI Watermarks Studio."""

    def __init__(self) -> None:
        super().__init__()
        self._worker: TaskWorker | None = None
        self._last_output_path: str | None = None
        self._action_buttons: list[QPushButton] = []

        self.setWindowTitle("Remove AI Watermarks Studio - 构建 by 星汐 & zejiew")
        self.resize(1260, 820)
        self.setMinimumSize(980, 660)

        self._setup_logging()
        self._build_ui()

    def _setup_logging(self) -> None:
        self._log_emitter = QtLogEmitter()
        self._log_emitter.message.connect(self._append_log)
        handler = QtLogHandler(self._log_emitter)
        handler.setLevel(logging.INFO)
        pkg_logger = logging.getLogger("remove_ai_watermarks")
        pkg_logger.setLevel(logging.INFO)
        pkg_logger.addHandler(handler)

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── Header Bar ──
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(56)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(18, 0, 18, 0)
        title = QLabel("Remove AI Watermarks Studio")
        title.setObjectName("AppTitle")
        badge = QLabel("v0.93.7")
        badge.setObjectName("VersionBadge")
        subtitle = QLabel("图片 / 视频 AI 水印检测、可见水印去除、框选擦除与元数据清理")
        subtitle.setStyleSheet("color: #94a3b8; font-size: 12px; margin-left: 8px;")
        author_badge = QLabel("构建 by 星汐 & zejiew")
        author_badge.setStyleSheet(
            "background-color: #1e3a5f; color: #bae6fd; border: 1px solid #0284c7; "
            "border-radius: 10px; padding: 2px 10px; font-size: 11px; font-weight: 600;"
        )

        self._open_out_btn = QPushButton("打开输出位置")
        self._open_out_btn.setEnabled(False)
        self._open_out_btn.clicked.connect(self._open_last_output)

        h_layout.addWidget(title)
        h_layout.addWidget(badge)
        h_layout.addWidget(subtitle)
        h_layout.addStretch()
        h_layout.addWidget(author_badge)
        h_layout.addSpacing(8)
        h_layout.addWidget(self._open_out_btn)
        root_layout.addWidget(header)

        # ── Main Splitter (Tabs on top, Log Console on bottom) ──
        main_splitter = QSplitter(Qt.Orientation.Vertical)
        main_splitter.setContentsMargins(12, 10, 12, 10)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_image_tab(), "  图片处理  ")
        self._tabs.addTab(self._build_video_tab(), "  视频处理  ")
        self._tabs.addTab(self._build_batch_tab(), "  批量处理  ")
        main_splitter.addWidget(self._tabs)

        # ── Bottom Log Console ──
        log_frame = QWidget()
        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(0, 6, 0, 0)
        log_layout.setSpacing(4)

        log_header = QHBoxLayout()
        log_label = QLabel("运行日志与状态")
        log_label.setStyleSheet("font-weight: 600; color: #94a3b8;")
        self._status_label = QLabel("就绪")
        self._status_label.setStyleSheet("color: #38bdf8; font-weight: 600;")
        clear_log_btn = QPushButton("清空日志")
        clear_log_btn.setFixedHeight(26)
        clear_log_btn.clicked.connect(lambda: self._log_view.clear())
        log_header.addWidget(log_label)
        log_header.addSpacing(12)
        log_header.addWidget(self._status_label)
        log_header.addStretch()
        log_header.addWidget(clear_log_btn)

        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMaximumBlockCount(1000)
        self._log_view.setPlaceholderText("操作日志和进度将在此实时显示...")

        log_layout.addLayout(log_header)
        log_layout.addWidget(self._log_view)
        main_splitter.addWidget(log_frame)
        main_splitter.setStretchFactor(0, 5)
        main_splitter.setStretchFactor(1, 1)

        root_layout.addWidget(main_splitter)
        self.setCentralWidget(root)

    # ══════════════════════════════════════════════════════════════════════
    # Tab 1: Image Studio
    # ══════════════════════════════════════════════════════════════════════
    def _build_image_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Canvas + View Toolbar
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        toolbar = QHBoxLayout()
        self._btn_view_before = QPushButton("原图")
        self._btn_view_after = QPushButton("处理后")
        self._btn_view_split = QPushButton("左右对比")
        self._btn_view_after.setEnabled(False)
        self._btn_view_split.setEnabled(False)

        self._btn_view_before.clicked.connect(lambda: self._canvas.set_view_mode("before"))
        self._btn_view_after.clicked.connect(lambda: self._canvas.set_view_mode("after"))
        self._btn_view_split.clicked.connect(lambda: self._canvas.set_view_mode("split"))

        self._btn_draw_mode = QPushButton("框选擦除区域: 关")
        self._btn_draw_mode.setCheckable(True)
        self._btn_draw_mode.toggled.connect(self._toggle_draw_mode)

        self._btn_undo_box = QPushButton("撤销框选")
        self._btn_undo_box.clicked.connect(lambda: self._canvas.pop_box())
        self._btn_clear_box = QPushButton("清空框选")
        self._btn_clear_box.clicked.connect(lambda: self._canvas.clear_boxes())

        toolbar.addWidget(self._btn_view_before)
        toolbar.addWidget(self._btn_view_after)
        toolbar.addWidget(self._btn_view_split)
        toolbar.addStretch()
        toolbar.addWidget(self._btn_draw_mode)
        toolbar.addWidget(self._btn_undo_box)
        toolbar.addWidget(self._btn_clear_box)

        self._canvas = ImageCanvas()
        self._canvas.file_dropped.connect(self._set_image_source)
        self._canvas.boxes_changed.connect(self._on_boxes_changed)

        left_layout.addLayout(toolbar)
        left_layout.addWidget(self._canvas, 1)
        splitter.addWidget(left_panel)

        # Right: Scrollable Controls + Result Viewer
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setMinimumWidth(380)
        right_scroll.setMaximumWidth(480)

        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(4, 0, 8, 4)
        right_layout.setSpacing(10)

        # 1. File paths
        file_group = QGroupBox("1. 文件选择")
        fg_layout = QVBoxLayout(file_group)

        src_row = QHBoxLayout()
        self._img_src_edit = QLineEdit()
        self._img_src_edit.setPlaceholderText("选择或拖拽源图片...")
        btn_pick_img = QPushButton("选择图片")
        btn_pick_img.clicked.connect(self._pick_image_source)
        src_row.addWidget(self._img_src_edit)
        src_row.addWidget(btn_pick_img)

        out_row = QHBoxLayout()
        self._img_out_edit = QLineEdit()
        self._img_out_edit.setPlaceholderText("输出文件路径（自动生成）")
        btn_pick_out = QPushButton("另存为")
        btn_pick_out.clicked.connect(self._pick_image_output)
        out_row.addWidget(self._img_out_edit)
        out_row.addWidget(btn_pick_out)

        fg_layout.addLayout(src_row)
        fg_layout.addLayout(out_row)
        right_layout.addWidget(file_group)

        # 2. Detection & Classification
        detect_group = QGroupBox("2. 检测与来源分析")
        dg_layout = QHBoxLayout(detect_group)
        btn_identify = QPushButton("检测水印与元数据")
        btn_identify.setObjectName("PrimaryBtn")
        btn_identify.clicked.connect(self._action_image_identify)

        btn_classify = QPushButton("AI 来源模型分类")
        btn_classify.clicked.connect(self._action_image_classify)

        self._action_buttons.extend([btn_identify, btn_classify])
        dg_layout.addWidget(btn_identify)
        dg_layout.addWidget(btn_classify)
        right_layout.addWidget(detect_group)

        # 3. Visible & Erase & Metadata Options
        proc_group = QGroupBox("3. 去除水印与清理元数据")
        pg_layout = QVBoxLayout(proc_group)

        opts_form = QFormLayout()
        self._img_backend_combo = QComboBox()
        self._img_backend_combo.addItems(["auto", "lama", "cv2"])
        self._img_sens_combo = QComboBox()
        self._img_sens_combo.addItems(["auto", "strict"])
        self._img_dilate_spin = QSpinBox()
        self._img_dilate_spin.setRange(0, 30)
        self._img_dilate_spin.setValue(3)
        self._img_dilate_spin.setSuffix(" px")
        self._img_strip_meta_cb = QCheckBox("同时剥离 AI 元数据（C2PA / EXIF / PNG 块）")
        self._img_strip_meta_cb.setChecked(True)

        opts_form.addRow("修复后端:", self._img_backend_combo)
        opts_form.addRow("检测灵敏度:", self._img_sens_combo)
        opts_form.addRow("框选膨胀半径:", self._img_dilate_spin)
        pg_layout.addLayout(opts_form)
        pg_layout.addWidget(self._img_strip_meta_cb)

        self._boxes_info_label = QLabel("已框选区域: 0 个（开启上方“框选擦除区域”后在图上拖拽）")
        self._boxes_info_label.setWordWrap(True)
        self._boxes_info_label.setStyleSheet("color: #94a3b8; font-size: 12px;")
        pg_layout.addWidget(self._boxes_info_label)

        btn_row1 = QHBoxLayout()
        btn_visible = QPushButton("自动去除可见水印")
        btn_visible.setObjectName("AccentBtn")
        btn_visible.clicked.connect(self._action_image_visible)

        btn_erase = QPushButton("擦除框选区域")
        btn_erase.setObjectName("PrimaryBtn")
        btn_erase.clicked.connect(self._action_image_erase)
        btn_row1.addWidget(btn_visible)
        btn_row1.addWidget(btn_erase)

        btn_row2 = QHBoxLayout()
        btn_meta_check = QPushButton("仅检查元数据")
        btn_meta_check.clicked.connect(lambda: self._action_image_metadata(remove=False))
        btn_meta_strip = QPushButton("仅清除元数据")
        btn_meta_strip.clicked.connect(lambda: self._action_image_metadata(remove=True))
        btn_row2.addWidget(btn_meta_check)
        btn_row2.addWidget(btn_meta_strip)

        self._action_buttons.extend([btn_visible, btn_erase, btn_meta_check, btn_meta_strip])
        pg_layout.addLayout(btn_row1)
        pg_layout.addLayout(btn_row2)
        right_layout.addWidget(proc_group)

        # 4. Result Display
        res_group = QGroupBox("4. 处理结果详情")
        rg_layout = QVBoxLayout(res_group)
        self._img_result_text = QPlainTextEdit()
        self._img_result_text.setReadOnly(True)
        self._img_result_text.setMinimumHeight(180)
        self._img_result_text.setPlaceholderText("执行检测或去除水印后，详细报告将显示在此处...")
        rg_layout.addWidget(self._img_result_text)
        right_layout.addWidget(res_group, 1)

        right_scroll.setWidget(right_container)
        splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)
        return page

    # ══════════════════════════════════════════════════════════════════════
    # Tab 2: Video Studio
    # ══════════════════════════════════════════════════════════════════════
    def _build_video_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        file_group = QGroupBox("视频文件与输出设置")
        fg = QFormLayout(file_group)

        v_src_row = QHBoxLayout()
        self._vid_src_edit = QLineEdit()
        self._vid_src_edit.setPlaceholderText("选择视频文件（MP4 / MOV / MKV / WebM / AVI）...")
        btn_v_src = QPushButton("选择视频")
        btn_v_src.clicked.connect(self._pick_video_source)
        v_src_row.addWidget(self._vid_src_edit)
        v_src_row.addWidget(btn_v_src)

        v_out_row = QHBoxLayout()
        self._vid_out_edit = QLineEdit()
        self._vid_out_edit.setPlaceholderText("输出视频路径（自动生成）")
        btn_v_out = QPushButton("另存为")
        btn_v_out.clicked.connect(self._pick_video_output)
        v_out_row.addWidget(self._vid_out_edit)
        v_out_row.addWidget(btn_v_out)

        fg.addRow("源视频:", v_src_row)
        fg.addRow("输出视频:", v_out_row)
        layout.addWidget(file_group)

        opt_group = QGroupBox("处理模式与参数")
        og = QFormLayout(opt_group)

        self._vid_mode_combo = QComboBox()
        self._vid_mode_combo.addItem("一键清理（可见水印 + AI 元数据）", "all")
        self._vid_mode_combo.addItem("仅检测视频水印与溯源（Identify）", "identify")
        self._vid_mode_combo.addItem("仅去除已知可见水印（Visible）", "visible")
        self._vid_mode_combo.addItem("仅无损剥离 AI 元数据（Metadata）", "metadata")

        self._vid_mark_combo = QComboBox()
        self._vid_mark_combo.addItems(VIDEO_MARKS)

        self._vid_backend_combo = QComboBox()
        self._vid_backend_combo.addItems(["cv2", "lama"])

        self._vid_temporal_cb = QCheckBox("启用时序一致性（减少逐帧闪烁）")
        self._vid_temporal_cb.setChecked(True)
        self._vid_keep_std_cb = QCheckBox("保留普通媒体元数据（仅移除 AI 溯源字段）")
        self._vid_keep_std_cb.setChecked(True)

        og.addRow("处理模式:", self._vid_mode_combo)
        og.addRow("目标水印:", self._vid_mark_combo)
        og.addRow("修复后端:", self._vid_backend_combo)
        og.addRow("", self._vid_temporal_cb)
        og.addRow("", self._vid_keep_std_cb)
        layout.addWidget(opt_group)

        action_row = QHBoxLayout()
        self._vid_progress = QProgressBar()
        self._vid_progress.setValue(0)
        btn_run_vid = QPushButton("开始处理视频")
        btn_run_vid.setObjectName("AccentBtn")
        btn_run_vid.setFixedWidth(160)
        btn_run_vid.clicked.connect(self._action_run_video)
        self._action_buttons.append(btn_run_vid)
        action_row.addWidget(self._vid_progress, 1)
        action_row.addWidget(btn_run_vid)
        layout.addLayout(action_row)

        res_group = QGroupBox("视频处理报告")
        rg = QVBoxLayout(res_group)
        self._vid_result_text = QPlainTextEdit()
        self._vid_result_text.setReadOnly(True)
        self._vid_result_text.setPlaceholderText("视频检测或处理结果将显示在此处...")
        rg.addWidget(self._vid_result_text)
        layout.addWidget(res_group, 1)

        return page

    # ══════════════════════════════════════════════════════════════════════
    # Tab 3: Batch Studio
    # ══════════════════════════════════════════════════════════════════════
    def _build_batch_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        cfg_group = QGroupBox("批量处理设置")
        cg = QFormLayout(cfg_group)

        in_row = QHBoxLayout()
        self._batch_in_edit = QLineEdit()
        self._batch_in_edit.setPlaceholderText("选择待处理的输入文件夹...")
        btn_b_in = QPushButton("选择目录")
        btn_b_in.clicked.connect(self._pick_batch_input)
        in_row.addWidget(self._batch_in_edit)
        in_row.addWidget(btn_b_in)

        out_row = QHBoxLayout()
        self._batch_out_edit = QLineEdit()
        self._batch_out_edit.setPlaceholderText("输出目录（自动生成 <输入目录>_clean）")
        btn_b_out = QPushButton("选择目录")
        btn_b_out.clicked.connect(self._pick_batch_output)
        out_row.addWidget(self._batch_out_edit)
        out_row.addWidget(btn_b_out)

        self._batch_target_combo = QComboBox()
        self._batch_target_combo.addItem("图片 / 混合媒体目录 (batch)", "media")
        self._batch_target_combo.addItem("视频目录 (video batch)", "video")

        self._batch_mode_combo = QComboBox()
        self._batch_mode_combo.addItem("可见水印 + 元数据 (visible / all)", "visible")
        self._batch_mode_combo.addItem("仅清除 AI 元数据 (metadata)", "metadata")
        self._batch_mode_combo.addItem("完整清理 (all)", "all")

        self._batch_backend_combo = QComboBox()
        self._batch_backend_combo.addItems(["auto", "lama", "cv2"])

        cg.addRow("输入目录:", in_row)
        cg.addRow("输出目录:", out_row)
        cg.addRow("批处理对象:", self._batch_target_combo)
        cg.addRow("处理模式:", self._batch_mode_combo)
        cg.addRow("修复后端:", self._batch_backend_combo)
        layout.addWidget(cfg_group)

        run_row = QHBoxLayout()
        self._batch_progress = QProgressBar()
        self._batch_progress.setValue(0)
        btn_run_batch = QPushButton("开始批量处理")
        btn_run_batch.setObjectName("AccentBtn")
        btn_run_batch.setFixedWidth(160)
        btn_run_batch.clicked.connect(self._action_run_batch)
        self._action_buttons.append(btn_run_batch)
        run_row.addWidget(self._batch_progress, 1)
        run_row.addWidget(btn_run_batch)
        layout.addLayout(run_row)

        table_group = QGroupBox("批量处理明细")
        tg = QVBoxLayout(table_group)
        self._batch_table = QTableWidget(0, 3)
        self._batch_table.setHorizontalHeaderLabels(["文件名", "状态", "结果 / 说明"])
        self._batch_table.setAlternatingRowColors(True)
        self._batch_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._batch_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._batch_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tg.addWidget(self._batch_table)
        layout.addWidget(table_group, 1)

        return page

    # ══════════════════════════════════════════════════════════════════════
    # Helpers & Pickers
    # ══════════════════════════════════════════════════════════════════════
    def _append_log(self, text: str) -> None:
        self._log_view.appendPlainText(text)

    def _set_busy(self, busy: bool, status_text: str = "") -> None:
        for btn in self._action_buttons:
            btn.setEnabled(not busy)
        self._status_label.setText(status_text if status_text else ("处理中..." if busy else "就绪"))

    def _run_in_worker(
        self,
        status_text: str,
        fn: Callable[..., ActionResult],
        on_done: Callable[[ActionResult], None],
        progress_bar: QProgressBar | None = None,
        **kwargs: Any,
    ) -> None:
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.warning(self, "提示", "当前有任务正在运行，请等待完成后再试。")
            return

        self._set_busy(True, status_text)
        self._append_log(f"▶ {status_text}")

        worker = TaskWorker(fn, **kwargs)
        if progress_bar is not None:
            progress_bar.setValue(0)
            worker.progress.connect(lambda val, msg: (progress_bar.setValue(val), self._status_label.setText(msg)))

        def _handle_ok(res: ActionResult) -> None:
            self._set_busy(False, res.summary)
            self._append_log(f"✔ {res.title}: {res.summary}")
            if res.output_path:
                self._last_output_path = res.output_path
                self._open_out_btn.setEnabled(True)
            on_done(res)

        def _handle_fail(err: str) -> None:
            self._set_busy(False, "执行失败")
            first_line = err.splitlines()[0] if err else "未知错误"
            self._append_log(f"✖ 错误: {err}")
            QMessageBox.critical(self, "执行失败", first_line)

        worker.finished_ok.connect(_handle_ok)
        worker.failed.connect(_handle_fail)
        self._worker = worker
        worker.start()

    def _open_last_output(self) -> None:
        if not self._last_output_path:
            return
        p = Path(self._last_output_path)
        target = p if p.is_dir() else p.parent
        if target.exists():
            os.startfile(str(target))  # type: ignore[attr-defined]

    def _set_image_source(self, path: str) -> None:
        self._img_src_edit.setText(path)
        self._img_out_edit.setText(default_clean_path(path))
        ok = self._canvas.load_before(path)
        self._btn_view_after.setEnabled(False)
        self._btn_view_split.setEnabled(False)
        if ok:
            self._append_log(f"已加载图片: {path}")
        else:
            self._append_log(f"警告: 无法预览图片 {path}")

    def _pick_image_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择图片",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.heic *.avif);;所有文件 (*.*)",
        )
        if path:
            self._set_image_source(path)

    def _pick_image_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "选择输出图片路径",
            self._img_out_edit.text() or "clean.png",
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;所有文件 (*.*)",
        )
        if path:
            self._img_out_edit.setText(path)

    def _toggle_draw_mode(self, checked: bool) -> None:
        self._btn_draw_mode.setText(f"框选擦除区域: {'开' if checked else '关'}")
        self._canvas.set_draw_mode(checked)
        if checked:
            self._canvas.set_view_mode("before")

    def _on_boxes_changed(self, boxes: list[tuple[int, int, int, int]]) -> None:
        if not boxes:
            self._boxes_info_label.setText("已框选区域: 0 个（开启上方“框选擦除区域”后在图上拖拽）")
        else:
            coords = "  ".join(f"#{i + 1}({x},{y},{w},{h})" for i, (x, y, w, h) in enumerate(boxes))
            self._boxes_info_label.setText(f"已框选区域 ({len(boxes)} 个): {coords}")

    def _pick_video_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择视频",
            "",
            "视频文件 (*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.flv);;所有文件 (*.*)",
        )
        if path:
            self._vid_src_edit.setText(path)
            self._vid_out_edit.setText(default_clean_path(path))

    def _pick_video_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "选择输出视频路径",
            self._vid_out_edit.text() or "clean.mp4",
            "MP4 (*.mp4);;MKV (*.mkv);;MOV (*.mov);;WebM (*.webm);;所有文件 (*.*)",
        )
        if path:
            self._vid_out_edit.setText(path)

    def _pick_batch_input(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输入目录")
        if folder:
            self._batch_in_edit.setText(folder)
            self._batch_out_edit.setText(f"{folder}_clean")

    def _pick_batch_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if folder:
            self._batch_out_edit.setText(folder)

    # ══════════════════════════════════════════════════════════════════════
    # Actions
    # ══════════════════════════════════════════════════════════════════════
    def _require_image_source(self) -> str | None:
        src = self._img_src_edit.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "提示", "请先选择或拖拽一张有效的源图片。")
            return None
        return src

    def _on_image_processed(self, res: ActionResult) -> None:
        self._img_result_text.setPlainText(res.details)
        if res.output_path and Path(res.output_path).is_file():
            if self._canvas.load_after(res.output_path):
                self._btn_view_after.setEnabled(True)
                self._btn_view_split.setEnabled(True)

    def _action_image_identify(self) -> None:
        src = self._require_image_source()
        if not src:
            return
        self._run_in_worker(
            f"正在检测图片水印与元数据: {Path(src).name}",
            run_image_identify,
            lambda res: self._img_result_text.setPlainText(res.details),
            source=src,
        )

    def _action_image_classify(self) -> None:
        src = self._require_image_source()
        if not src:
            return
        self._run_in_worker(
            f"正在进行 AI 来源模型分类（首次运行会自动下载 ONNX 权重）: {Path(src).name}",
            run_image_classify_source,
            lambda res: self._img_result_text.setPlainText(res.details),
            source=src,
        )

    def _action_image_visible(self) -> None:
        src = self._require_image_source()
        if not src:
            return
        out = self._img_out_edit.text().strip() or default_clean_path(src)
        self._img_out_edit.setText(out)
        self._run_in_worker(
            f"正在去除可见水印 ({self._img_backend_combo.currentText()}): {Path(src).name}",
            run_image_visible,
            self._on_image_processed,
            source=src,
            output=out,
            backend=self._img_backend_combo.currentText(),
            sensitivity=self._img_sens_combo.currentText(),
            strip_metadata=self._img_strip_meta_cb.isChecked(),
        )

    def _action_image_erase(self) -> None:
        src = self._require_image_source()
        if not src:
            return
        boxes = self._canvas.boxes()
        if not boxes:
            QMessageBox.warning(self, "提示", "请先开启“框选擦除区域”，在左侧图片上鼠标拖拽画出至少一个区域。")
            return
        out = self._img_out_edit.text().strip() or default_clean_path(src)
        self._img_out_edit.setText(out)
        self._run_in_worker(
            f"正在擦除 {len(boxes)} 个框选区域: {Path(src).name}",
            run_image_erase,
            self._on_image_processed,
            source=src,
            output=out,
            boxes=boxes,
            backend=self._img_backend_combo.currentText(),
            dilate=self._img_dilate_spin.value(),
            strip_metadata=self._img_strip_meta_cb.isChecked(),
        )

    def _action_image_metadata(self, *, remove: bool) -> None:
        src = self._require_image_source()
        if not src:
            return
        out = self._img_out_edit.text().strip() or default_clean_path(src)
        if remove:
            self._img_out_edit.setText(out)
        self._run_in_worker(
            f"正在{'清除' if remove else '检查'}元数据: {Path(src).name}",
            run_image_metadata,
            self._on_image_processed if remove else (lambda res: self._img_result_text.setPlainText(res.details)),
            source=src,
            output=out,
            remove=remove,
            keep_standard=True,
        )

    def _action_run_video(self) -> None:
        src = self._vid_src_edit.text().strip()
        if not src or not Path(src).is_file():
            QMessageBox.warning(self, "提示", "请先选择一个有效的源视频文件。")
            return
        mode = str(self._vid_mode_combo.currentData())
        out = self._vid_out_edit.text().strip() or default_clean_path(src)
        if mode != "identify":
            self._vid_out_edit.setText(out)

        def _runner() -> ActionResult:
            assert self._worker is not None
            return run_video_task(
                src,
                out,
                mode=mode,
                mark=self._vid_mark_combo.currentText(),
                backend=self._vid_backend_combo.currentText(),
                temporal_consistency=self._vid_temporal_cb.isChecked(),
                keep_standard=self._vid_keep_std_cb.isChecked(),
                progress_cb=lambda pct, msg: self._worker.progress.emit(pct, msg),  # type: ignore[union-attr]
            )

        self._run_in_worker(
            f"正在处理视频 ({mode}): {Path(src).name}",
            _runner,
            lambda res: self._vid_result_text.setPlainText(res.details),
            progress_bar=self._vid_progress,
        )

    def _action_run_batch(self) -> None:
        in_dir = self._batch_in_edit.text().strip()
        if not in_dir or not Path(in_dir).is_dir():
            QMessageBox.warning(self, "提示", "请先选择一个有效的输入目录。")
            return
        out_dir = self._batch_out_edit.text().strip() or f"{in_dir}_clean"
        self._batch_out_edit.setText(out_dir)
        target = str(self._batch_target_combo.currentData())
        mode = str(self._batch_mode_combo.currentData())
        backend = self._batch_backend_combo.currentText()

        def _runner() -> ActionResult:
            assert self._worker is not None
            return run_batch_task(
                in_dir,
                out_dir,
                target=target,
                mode=mode,
                backend=backend,
                progress_cb=lambda pct, msg: self._worker.progress.emit(pct, msg),  # type: ignore[union-attr]
            )

        def _on_batch_done(res: ActionResult) -> None:
            rows = res.extra_rows or []
            self._batch_table.setRowCount(len(rows))
            for r_idx, (fname, st, detail) in enumerate(rows):
                self._batch_table.setItem(r_idx, 0, QTableWidgetItem(fname))
                self._batch_table.setItem(r_idx, 1, QTableWidgetItem(st))
                self._batch_table.setItem(r_idx, 2, QTableWidgetItem(detail))

        self._run_in_worker(
            f"正在批量处理 ({target} / {mode}): {in_dir}",
            _runner,
            _on_batch_done,
            progress_bar=self._batch_progress,
        )
