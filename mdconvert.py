#!/usr/bin/env python3
"""
MD Converter - a drag-and-drop file converter.

Drop any file on the window:
  - a .md / .markdown file  ->  PDF
  - anything else           ->  Markdown

Works on macOS and Linux (Fedora). No command line needed once installed.
"""

import subprocess
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QObject, QRectF, QSize, QTimer
from PySide6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush, QPainterPath, QFontDatabase,
    QPalette,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QListWidget, QListWidgetItem, QButtonGroup,
    QFileDialog, QMessageBox, QFrame, QSizePolicy, QProgressBar,
)

from converter import ConversionError, convert_one, collect_files

APP_NAME = "MD Converter"
VERSION = "1.1"


# --------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------

LIGHT = {
    "bg":        "#FAF9F7",
    "surface":   "#FFFFFF",
    "border":    "#E5E1DB",
    "border_hi": "#1F1D1A",
    "text":      "#1F1D1A",
    "muted":     "#8A8378",
    "faint":     "#BDB6AB",
    "accent":    "#1F1D1A",
    "drop_bg":   "#F3F1ED",
    "drop_hi":   "#EAE6DE",
    "ok":        "#1F7A4C",
    "err":       "#B4453A",
    "seg_bg":    "#E9E5DE",
}

DARK = {
    "bg":        "#1A1918",
    "surface":   "#232221",
    "border":    "#36332F",
    "border_hi": "#E8E4DC",
    "text":      "#F0EDE7",
    "muted":     "#968E82",
    "faint":     "#6B645A",
    "accent":    "#F0EDE7",
    "drop_bg":   "#201F1D",
    "drop_hi":   "#2B2927",
    "ok":        "#5FBF8C",
    "err":       "#E0776A",
    "seg_bg":    "#2F2D2A",
}

T = LIGHT  # swapped at startup to match the system appearance


def is_dark_mode(app) -> bool:
    c = app.palette().color(QPalette.Window)
    return (c.red() + c.green() + c.blue()) / 3 < 128


def ui_font(size, weight=QFont.Normal):
    f = QFont()
    if sys.platform == "darwin":
        f.setFamily("SF Pro Text")
    f.setPointSizeF(size)
    f.setWeight(weight)
    return f


# --------------------------------------------------------------------------
# Widgets
# --------------------------------------------------------------------------

class DropZone(QFrame):
    """Large custom-painted drop target."""

    dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setMinimumHeight(190)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.hot = False     # a drag is hovering over us
        self.hover = False   # the mouse is over us

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.hot = True
            self.update()

    def dragLeaveEvent(self, event):
        self.hot = False
        self.update()

    def dropEvent(self, event):
        self.hot = False
        self.update()
        paths = [u.toLocalFile() for u in event.mimeData().urls()
                 if u.toLocalFile()]
        if paths:
            self.dropped.emit(paths)
        event.acceptProposedAction()

    def mouseReleaseEvent(self, event):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose files")
        if files:
            self.dropped.emit(files)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)

        active = self.hot or self.hover
        p.setBrush(QBrush(QColor(T["drop_hi"] if active else T["drop_bg"])))
        pen = QPen(QColor(T["border_hi"] if self.hot else T["border"]))
        pen.setWidthF(1.8 if self.hot else 1.3)
        if self.hot:
            pen.setStyle(Qt.SolidLine)
        else:
            pen.setStyle(Qt.DashLine)
            pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.drawRoundedRect(r, 14, 14)

        # --- document icon with a download arrow ---
        cx = r.center().x()
        cy = r.center().y() - 24
        ink = QColor(T["border_hi"] if self.hot else T["muted"])
        pen = QPen(ink)
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        w, h, fold = 34.0, 43.0, 11.0
        left, top = cx - w / 2, cy - h / 2
        page = QPainterPath()
        page.moveTo(left, top)
        page.lineTo(left + w - fold, top)
        page.lineTo(left + w, top + fold)
        page.lineTo(left + w, top + h)
        page.lineTo(left, top + h)
        page.closeSubpath()
        p.drawPath(page)

        corner = QPainterPath()
        corner.moveTo(left + w - fold, top)
        corner.lineTo(left + w - fold, top + fold)
        corner.lineTo(left + w, top + fold)
        p.drawPath(corner)

        arrow = QPainterPath()
        arrow.moveTo(cx, top + 15)
        arrow.lineTo(cx, top + 32)
        arrow.moveTo(cx - 6, top + 26)
        arrow.lineTo(cx, top + 32)
        arrow.lineTo(cx + 6, top + 26)
        p.drawPath(arrow)

        # --- text ---
        p.setPen(QColor(T["text"]))
        p.setFont(ui_font(15.5, QFont.DemiBold))
        p.drawText(QRectF(r.left(), cy + 34, r.width(), 24),
                   Qt.AlignHCenter | Qt.AlignTop, "Drop files here")

        p.setPen(QColor(T["muted"]))
        p.setFont(ui_font(11.5))
        p.drawText(QRectF(r.left(), cy + 57, r.width(), 22),
                   Qt.AlignHCenter | Qt.AlignTop,
                   "or click to browse  ·  folders work too")
        p.end()


class Segmented(QWidget):
    """A compact segmented control - clearer than a dropdown for 2-3 options."""

    changed = Signal(str)

    def __init__(self, options):
        super().__init__()
        self.setFixedHeight(32)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            f"background: {T['seg_bg']}; border-radius: 9px;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

        for i, (label, value) in enumerate(options):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFont(ui_font(11.5, QFont.DemiBold))
            b.setProperty("value", value)
            b.setStyleSheet(f"""
                QPushButton {{
                    border: none; border-radius: 7px; padding: 5px 14px;
                    color: {T['muted']}; background: transparent;
                }}
                QPushButton:hover {{ color: {T['text']}; }}
                QPushButton:checked {{
                    background: {T['surface']}; color: {T['text']};
                }}
            """)
            if i == 0:
                b.setChecked(True)
            self.group.addButton(b, i)
            lay.addWidget(b)

        self.group.buttonClicked.connect(
            lambda b: self.changed.emit(b.property("value")))

    def value(self):
        btn = self.group.checkedButton()
        return btn.property("value") if btn else None


class ResultRow(QWidget):
    """One line in the results list."""

    def __init__(self, filename):
        super().__init__()
        self.setFixedHeight(38)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 12, 0)
        lay.setSpacing(9)

        self.dot = QLabel()
        self.dot.setFixedSize(7, 7)
        self._set_dot(T["faint"])

        self.name = QLabel(filename)
        self.name.setFont(ui_font(12, QFont.DemiBold))
        self.name.setStyleSheet(f"color: {T['text']}; background: transparent;")

        self.arrow = QLabel("→")
        self.arrow.setFont(ui_font(12))
        self.arrow.setStyleSheet(
            f"color: {T['faint']}; background: transparent;")

        self.detail = QLabel("waiting")
        self.detail.setFont(ui_font(11.5))
        self.detail.setStyleSheet(
            f"color: {T['muted']}; background: transparent;")

        lay.addWidget(self.dot)
        lay.addWidget(self.name)
        lay.addWidget(self.arrow)
        lay.addWidget(self.detail, 1)

    def _set_dot(self, colour):
        self.dot.setStyleSheet(f"background: {colour}; border-radius: 3px;")

    def set_busy(self):
        self._set_dot(T["faint"])
        self.detail.setText("converting…")
        self.detail.setStyleSheet(
            f"color: {T['muted']}; background: transparent;")

    def set_done(self, outname):
        self._set_dot(T["ok"])
        self.detail.setText(outname)
        self.detail.setStyleSheet(
            f"color: {T['ok']}; background: transparent;")

    def set_failed(self, reason):
        self._set_dot(T["err"])
        self.arrow.setText("—")
        self.detail.setText(reason)
        self.detail.setStyleSheet(
            f"color: {T['err']}; background: transparent;")


class Worker(QObject):
    started_one = Signal(int)
    progress = Signal(int, bool, str, str)   # index, ok, detail, outpath
    finished = Signal(int, int)              # converted, skipped

    def __init__(self, jobs, outdir_mode, fixed_outdir, mode):
        super().__init__()
        self.jobs = jobs
        self.outdir_mode = outdir_mode
        self.fixed_outdir = fixed_outdir
        self.mode = mode

    def run(self):
        ok_n = fail_n = 0
        for i, src in enumerate(self.jobs):
            self.started_one.emit(i)
            outdir = (src.parent if self.outdir_mode == "same"
                      else Path(self.fixed_outdir))
            try:
                out = convert_one(src, outdir, self.mode)
                ok_n += 1
                self.progress.emit(i, True, out.name, str(out))
            except ConversionError as exc:
                fail_n += 1
                self.progress.emit(i, False, str(exc).split("\n")[0], "")
            except Exception:
                traceback.print_exc()
                fail_n += 1
                self.progress.emit(
                    i, False, "unexpected error — see terminal", "")
        self.finished.emit(ok_n, fail_n)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(560, 680)
        self.setMinimumSize(460, 560)
        self.setAcceptDrops(True)
        self.fixed_outdir = str(Path.home() / "Desktop")
        self.thread = None
        self.rows = []
        self.base_index = 0

        central = QWidget()
        central.setStyleSheet(f"background: {T['bg']};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(0)

        # ---- header ----
        title = QLabel(APP_NAME)
        title.setFont(ui_font(19, QFont.Bold))
        title.setStyleSheet(f"color: {T['text']};")
        root.addWidget(title)

        sub = QLabel("Anything into Markdown  ·  Markdown into PDF")
        sub.setFont(ui_font(11.5))
        sub.setStyleSheet(f"color: {T['muted']};")
        root.addWidget(sub)
        root.addSpacing(18)

        # ---- drop zone ----
        self.zone = DropZone()
        self.zone.dropped.connect(self.handle_drop)
        root.addWidget(self.zone)
        root.addSpacing(18)

        # ---- controls ----
        root.addLayout(self._control_row(
            "Output", "mode_seg",
            [("Auto", "auto"), ("Markdown", "md"), ("PDF", "pdf")]))
        root.addSpacing(8)
        root.addLayout(self._control_row(
            "Save to", "dest_seg",
            [("Beside the original", "same"), ("Choose folder…", "fixed")]))
        self.dest_seg.changed.connect(self.dest_changed)
        root.addSpacing(16)

        # ---- results ----
        self.results = QListWidget()
        self.results.setFrameShape(QFrame.NoFrame)
        self.results.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.results.itemDoubleClicked.connect(self.open_result)
        self.results.setStyleSheet(f"""
            QListWidget {{
                background: {T['surface']};
                border: 1px solid {T['border']};
                border-radius: 11px;
                padding: 5px;
                outline: none;
            }}
            QListWidget::item {{ border-radius: 7px; }}
            QListWidget::item:hover {{ background: {T['drop_bg']}; }}
            QListWidget::item:selected {{ background: {T['drop_hi']}; }}
            QScrollBar:vertical {{ background: transparent; width: 9px;
                                   margin: 4px; }}
            QScrollBar::handle:vertical {{ background: {T['faint']};
                                           border-radius: 4px;
                                           min-height: 28px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
        """)
        root.addWidget(self.results, 1)

        self.empty = QLabel("Converted files will appear here", self.results)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setFont(ui_font(11.5))
        self.empty.setStyleSheet(
            f"color: {T['faint']}; background: transparent;")

        # ---- progress ----
        self.bar = QProgressBar()
        self.bar.setFixedHeight(3)
        self.bar.setTextVisible(False)
        self.bar.setVisible(False)
        self.bar.setStyleSheet(f"""
            QProgressBar {{ background: {T['border']}; border: none;
                            border-radius: 2px; }}
            QProgressBar::chunk {{ background: {T['accent']};
                                   border-radius: 2px; }}
        """)
        root.addSpacing(12)
        root.addWidget(self.bar)
        root.addSpacing(10)

        # ---- footer ----
        foot = QHBoxLayout()
        self.status = QLabel("Ready")
        self.status.setFont(ui_font(11.5))
        self.status.setStyleSheet(f"color: {T['muted']};")
        foot.addWidget(self.status, 1)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setFont(ui_font(11.5, QFont.DemiBold))
        self.clear_btn.setFixedHeight(28)
        self.clear_btn.setStyleSheet(f"""
            QPushButton {{
                border: 1px solid {T['border']}; border-radius: 8px;
                padding: 4px 16px; color: {T['muted']};
                background: {T['surface']};
            }}
            QPushButton:hover {{ color: {T['text']};
                                 border-color: {T['faint']}; }}
        """)
        self.clear_btn.clicked.connect(self.clear_results)
        foot.addWidget(self.clear_btn)
        root.addLayout(foot)

        self.position_empty()

    def _control_row(self, label, attr, options):
        row = QHBoxLayout()
        row.setSpacing(10)
        lbl = QLabel(label)
        lbl.setFont(ui_font(11.5, QFont.DemiBold))
        lbl.setStyleSheet(f"color: {T['muted']};")
        lbl.setMinimumWidth(74)
        row.addWidget(lbl)
        seg = Segmented(options)
        setattr(self, attr, seg)
        row.addWidget(seg)
        row.addStretch(1)
        return row

    # ---- empty-state placeholder ----
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.position_empty()

    def position_empty(self):
        self.empty.setGeometry(0, 0, self.results.width(),
                               max(self.results.height(), 40))
        self.empty.setVisible(self.results.count() == 0)

    # ---- window-wide drop ----
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()
                 if u.toLocalFile()]
        if paths:
            self.handle_drop(paths)

    def dest_changed(self, value):
        if value == "fixed":
            folder = QFileDialog.getExistingDirectory(
                self, "Choose output folder", self.fixed_outdir)
            if folder:
                self.fixed_outdir = folder
                name = Path(folder).name or folder
                self.dest_seg.group.button(1).setText(
                    name if len(name) < 18 else name[:16] + "…")
            else:
                self.dest_seg.group.button(0).setChecked(True)

    def clear_results(self):
        self.results.clear()
        self.rows = []
        self.status.setText("Ready")
        self.position_empty()

    def handle_drop(self, paths):
        if self.thread is not None:
            QMessageBox.information(self, APP_NAME,
                                    "Still working on the last batch.")
            return
        files = collect_files(paths)
        if not files:
            return

        self.base_index = self.results.count()
        for f in files:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 38))
            row = ResultRow(f.name)
            self.results.addItem(item)
            self.results.setItemWidget(item, row)
            self.rows.append(row)
        self.position_empty()
        self.results.scrollToBottom()

        total = len(files)
        self.bar.setRange(0, total)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.status.setText(
            f"Converting {total} file{'s' if total > 1 else ''}…")

        self.thread = QThread()
        self.worker = Worker(files, self.dest_seg.value(),
                             self.fixed_outdir, self.mode_seg.value())
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.started_one.connect(self.on_started)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.thread.start()

    def on_started(self, index):
        self.rows[self.base_index + index].set_busy()

    def on_progress(self, index, ok, detail, outpath):
        row = self.rows[self.base_index + index]
        if ok:
            row.set_done(detail)
            self.results.item(self.base_index + index).setData(
                Qt.UserRole, outpath)
        else:
            row.set_failed(detail)
        self.bar.setValue(index + 1)

    def on_finished(self, ok_n, fail_n):
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        QTimer.singleShot(500, lambda: self.bar.setVisible(False))
        if fail_n == 0:
            self.status.setText(
                f"Converted {ok_n} file{'s' if ok_n != 1 else ''}  ·  "
                "double-click to open")
        else:
            self.status.setText(f"{ok_n} converted, {fail_n} skipped")

    def open_result(self, item):
        path = item.data(Qt.UserRole)
        if not path:
            return
        if sys.platform == "darwin":
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])


def main():
    global T
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    T = DARK if is_dark_mode(app) else LIGHT
    app.setFont(ui_font(13 if sys.platform == "darwin" else 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
