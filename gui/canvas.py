"""Interactive image preview canvas with drag-and-drop, Before/After toggle, and box drawing."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
    ".gif",
    ".avif",
    ".heic",
    ".heif",
}


class ImageCanvas(QWidget):
    """Canvas supporting drag-and-drop, before/after view, and interactive erase-box drawing."""

    file_dropped = Signal(str)
    boxes_changed = Signal(list)  # list[tuple[int, int, int, int]] in original image pixels

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._before_pixmap: QPixmap | None = None
        self._after_pixmap: QPixmap | None = None
        self._view_mode: str = "before"  # "before" | "after" | "split"
        self._draw_mode: bool = False
        self._boxes: list[tuple[int, int, int, int]] = []  # (x, y, w, h) in image coords

        self._dragging_box: bool = False
        self._drag_start_widget: QPoint = QPoint()
        self._drag_curr_widget: QPoint = QPoint()
        self._image_rect: QRect = QRect()
        self._scale_x: float = 1.0
        self._scale_y: float = 1.0

    def load_before(self, path: str | Path) -> bool:
        pix = self._load_pixmap(path)
        if pix is None or pix.isNull():
            return False
        self._before_pixmap = pix
        self._after_pixmap = None
        self._view_mode = "before"
        self._boxes.clear()
        self.boxes_changed.emit([])
        self.update()
        return True

    def load_after(self, path: str | Path) -> bool:
        pix = self._load_pixmap(path)
        if pix is None or pix.isNull():
            return False
        self._after_pixmap = pix
        self._view_mode = "after"
        self.update()
        return True

    @staticmethod
    def _load_pixmap(path: str | Path) -> QPixmap | None:
        p = Path(path)
        if not p.exists():
            return None
        pix = QPixmap(str(p))
        if not pix.isNull():
            return pix
        # Fallback through Pillow (handles HEIC/AVIF/WebP edge cases)
        try:
            from PIL import Image

            try:
                import pillow_heif

                pillow_heif.register_heif_opener()
            except Exception:
                pass
            with Image.open(p) as im:
                rgba = im.convert("RGBA")
                data = rgba.tobytes("raw", "RGBA")
                qimg = QImage(data, rgba.width, rgba.height, QImage.Format.Format_RGBA8888)
                return QPixmap.fromImage(qimg.copy())
        except Exception:
            return None

    def set_view_mode(self, mode: str) -> None:
        if mode in ("before", "after", "split"):
            self._view_mode = mode
            self.update()

    def set_draw_mode(self, enabled: bool) -> None:
        self._draw_mode = enabled
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.update()

    def boxes(self) -> list[tuple[int, int, int, int]]:
        return list(self._boxes)

    def clear_boxes(self) -> None:
        self._boxes.clear()
        self.boxes_changed.emit([])
        self.update()

    def pop_box(self) -> None:
        if self._boxes:
            self._boxes.pop()
            self.boxes_changed.emit(list(self._boxes))
            self.update()

    def has_after(self) -> bool:
        return self._after_pixmap is not None and not self._after_pixmap.isNull()

    def _active_pixmap(self) -> QPixmap | None:
        if self._view_mode == "after" and self._after_pixmap is not None:
            return self._after_pixmap
        return self._before_pixmap

    def _compute_image_rect(self, pix: QPixmap) -> QRect:
        margin = 16
        avail_w = max(1, self.width() - margin * 2)
        avail_h = max(1, self.height() - margin * 2)
        scaled = pix.size().scaled(avail_w, avail_h, Qt.AspectRatioMode.KeepAspectRatio)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())

    def _widget_to_img_pt(self, pt: QPoint, pix: QPixmap) -> tuple[int, int]:
        rect = self._image_rect
        if rect.width() <= 0 or rect.height() <= 0:
            return 0, 0
        rx = max(0.0, min(1.0, (pt.x() - rect.x()) / rect.width()))
        ry = max(0.0, min(1.0, (pt.y() - rect.y()) / rect.height()))
        return int(round(rx * pix.width())), int(round(ry * pix.height()))

    def _img_box_to_widget_rect(self, box: tuple[int, int, int, int], pix: QPixmap) -> QRect:
        bx, by, bw, bh = box
        rect = self._image_rect
        sx = rect.width() / max(1, pix.width())
        sy = rect.height() / max(1, pix.height())
        return QRect(
            int(round(rect.x() + bx * sx)),
            int(round(rect.y() + by * sy)),
            max(1, int(round(bw * sx))),
            max(1, int(round(bh * sy))),
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in IMAGE_EXTENSIONS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                p = Path(url.toLocalFile())
                if p.suffix.lower() in IMAGE_EXTENSIONS:
                    self.file_dropped.emit(str(p))
                    event.acceptProposedAction()
                    return

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            self._draw_mode
            and event.button() == Qt.MouseButton.LeftButton
            and self._before_pixmap is not None
            and self._image_rect.contains(event.position().toPoint())
        ):
            self._dragging_box = True
            self._drag_start_widget = event.position().toPoint()
            self._drag_curr_widget = self._drag_start_widget
            self.update()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging_box:
            self._drag_curr_widget = event.position().toPoint()
            self.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging_box and event.button() == Qt.MouseButton.LeftButton:
            self._dragging_box = False
            pix = self._before_pixmap
            if pix is not None:
                x1, y1 = self._widget_to_img_pt(self._drag_start_widget, pix)
                x2, y2 = self._widget_to_img_pt(event.position().toPoint(), pix)
                lx, rx = min(x1, x2), max(x1, x2)
                ty, by = min(y1, y2), max(y1, y2)
                w, h = rx - lx, by - ty
                if w >= 4 and h >= 4:
                    self._boxes.append((lx, ty, w, h))
                    self.boxes_changed.emit(list(self._boxes))
            self.update()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Background frame
        painter.fillRect(self.rect(), QColor("#0b1120"))
        pen_border = QPen(QColor("#334155"), 1, Qt.PenStyle.DashLine)
        painter.setPen(pen_border)
        painter.drawRoundedRect(self.rect().adjusted(6, 6, -6, -6), 10, 10)

        pix = self._active_pixmap()
        if pix is None or pix.isNull():
            painter.setPen(QColor("#64748b"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "拖拽图片到此处，或点击右侧“选择图片”\n支持 PNG / JPG / WebP / BMP / TIFF / HEIC / AVIF",
            )
            return

        if self._view_mode == "split" and self._before_pixmap is not None and self._after_pixmap is not None:
            self._image_rect = self._compute_image_rect(self._before_pixmap)
            half_w = self._image_rect.width() // 2
            left_rect = QRect(self._image_rect.x(), self._image_rect.y(), half_w, self._image_rect.height())
            right_rect = QRect(
                self._image_rect.x() + half_w,
                self._image_rect.y(),
                self._image_rect.width() - half_w,
                self._image_rect.height(),
            )
            scaled_before = self._before_pixmap.scaled(
                self._image_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled_after = self._after_pixmap.scaled(
                self._image_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.save()
            painter.setClipRect(left_rect)
            painter.drawPixmap(self._image_rect.topLeft(), scaled_before)
            painter.restore()

            painter.save()
            painter.setClipRect(right_rect)
            painter.drawPixmap(self._image_rect.topLeft(), scaled_after)
            painter.restore()

            # Divider line
            painter.setPen(QPen(QColor("#38bdf8"), 2))
            painter.drawLine(
                self._image_rect.x() + half_w,
                self._image_rect.y(),
                self._image_rect.x() + half_w,
                self._image_rect.bottom(),
            )
            # Labels
            painter.setPen(QColor("#f8fafc"))
            painter.fillRect(self._image_rect.x() + 8, self._image_rect.y() + 8, 52, 22, QColor(15, 23, 42, 180))
            painter.drawText(self._image_rect.x() + 16, self._image_rect.y() + 23, "原图")
            painter.fillRect(
                self._image_rect.x() + half_w + 8, self._image_rect.y() + 8, 62, 22, QColor(5, 150, 105, 190)
            )
            painter.drawText(self._image_rect.x() + half_w + 16, self._image_rect.y() + 23, "处理后")
        else:
            self._image_rect = self._compute_image_rect(pix)
            scaled = pix.scaled(
                self._image_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(self._image_rect.topLeft(), scaled)

        # Draw erase boxes on before view (or when draw_mode is active)
        if self._before_pixmap is not None and (self._view_mode == "before" or self._draw_mode):
            box_pen = QPen(QColor("#ef4444"), 2, Qt.PenStyle.SolidLine)
            fill_color = QColor(239, 68, 68, 55)
            for idx, box in enumerate(self._boxes, start=1):
                wrect = self._img_box_to_widget_rect(box, self._before_pixmap)
                painter.fillRect(wrect, fill_color)
                painter.setPen(box_pen)
                painter.drawRect(wrect)
                painter.fillRect(wrect.x(), max(0, wrect.y() - 18), 22, 18, QColor("#ef4444"))
                painter.setPen(QColor("#ffffff"))
                painter.drawText(wrect.x() + 5, max(13, wrect.y() - 4), str(idx))

            if self._dragging_box:
                drag_rect = QRect(self._drag_start_widget, self._drag_curr_widget).normalized()
                drag_rect = drag_rect.intersected(self._image_rect)
                painter.fillRect(drag_rect, QColor(250, 204, 21, 55))
                painter.setPen(QPen(QColor("#facc15"), 2, Qt.PenStyle.DashLine))
                painter.drawRect(drag_rect)
