"""
主窗口 - PDF转Markdown工具的图形界面。

功能：
- 文件选择（支持拖拽）
- 批量转换
- Markdown预览
- 转换设置
- 进度显示
"""
from __future__ import annotations

import os
import sys
from typing import List, Optional

from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtGui import (
    QAction,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
    QCheckBox,
    QSpinBox,
)

from gui.worker import (
    BatchConversionWorker,
    ConversionConfig,
    ConversionResult,
    ConversionWorker,
)
from utils.logger import get_logger

logger = get_logger("pdf2md.gui")


# ---------------------------------------------------------------------------
# 样式表
# ---------------------------------------------------------------------------

STYLESHEET = """
QMainWindow {
    background-color: #f5f5f5;
}

QGroupBox {
    font-weight: bold;
    border: 1px solid #cccccc;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 16px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QPushButton {
    background-color: #0078d4;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 6px 16px;
    font-size: 13px;
    min-height: 28px;
}

QPushButton:hover {
    background-color: #106ebe;
}

QPushButton:pressed {
    background-color: #005a9e;
}

QPushButton:disabled {
    background-color: #cccccc;
    color: #888888;
}

QPushButton#dangerBtn {
    background-color: #d83b01;
}

QPushButton#dangerBtn:hover {
    background-color: #c23000;
}

QPushButton#secondaryBtn {
    background-color: #ffffff;
    color: #333333;
    border: 1px solid #cccccc;
}

QPushButton#secondaryBtn:hover {
    background-color: #e6e6e6;
}

QListWidget {
    border: 1px solid #cccccc;
    border-radius: 4px;
    background-color: white;
    font-size: 12px;
}

QListWidget::item {
    padding: 4px 8px;
}

QListWidget::item:selected {
    background-color: #0078d4;
    color: white;
}

QTextEdit {
    border: 1px solid #cccccc;
    border-radius: 4px;
    background-color: white;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 12px;
}

QProgressBar {
    border: 1px solid #cccccc;
    border-radius: 4px;
    text-align: center;
    height: 22px;
    background-color: #e6e6e6;
}

QProgressBar::chunk {
    background-color: #0078d4;
    border-radius: 3px;
}

QComboBox, QLineEdit, QSpinBox {
    border: 1px solid #cccccc;
    border-radius: 4px;
    padding: 4px 8px;
    background-color: white;
    min-height: 24px;
}

QStatusBar {
    background-color: #f0f0f0;
    border-top: 1px solid #cccccc;
}

QLabel#titleLabel {
    font-size: 15px;
    font-weight: bold;
    color: #333333;
}

QSplitter::handle {
    background-color: #d0d0d0;
    width: 2px;
}
"""


# ---------------------------------------------------------------------------
# 文件列表控件（支持拖拽）
# ---------------------------------------------------------------------------

class FileListWidget(QListWidget):
    """支持拖拽添加PDF文件的列表控件。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._file_paths: List[str] = []

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if path.lower().endswith(".pdf"):
                    self.add_file(path)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def add_file(self, path: str) -> None:
        """添加PDF文件到列表（去重）。"""
        abs_path = os.path.abspath(path)
        if abs_path in self._file_paths:
            return
        if not os.path.isfile(abs_path):
            return
        self._file_paths.append(abs_path)
        item = QListWidgetItem(os.path.basename(abs_path))
        item.setData(Qt.ItemDataRole.UserRole, abs_path)
        item.setToolTip(abs_path)
        self.addItem(item)

    def remove_selected(self) -> None:
        """移除选中的文件。"""
        for item in self.selectedItems():
            path = item.data(Qt.ItemDataRole.UserRole)
            if path in self._file_paths:
                self._file_paths.remove(path)
            self.takeItem(self.row(item))

    def clear_all(self) -> None:
        """清空文件列表。"""
        self.clear()
        self._file_paths.clear()

    def get_file_paths(self) -> List[str]:
        """返回所有已添加的文件路径。"""
        return list(self._file_paths)

    @property
    def file_count(self) -> int:
        return len(self._file_paths)


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    """PDF转Markdown工具主窗口。"""

    APP_TITLE = "PDF → Markdown 转换工具"
    DEFAULT_WIDTH = 1100
    DEFAULT_HEIGHT = 720

    def __init__(self):
        super().__init__()
        self._worker: Optional[ConversionWorker] = None
        self._batch_worker: Optional[BatchConversionWorker] = None
        self._output_dir: str = ""

        self._init_ui()
        self._connect_signals()
        self._update_button_states()

    # ------------------------------------------------------------------
    # UI 初始化
    # ------------------------------------------------------------------

    def _init_ui(self) -> None:
        self.setWindowTitle(self.APP_TITLE)
        self.resize(self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
        self.setMinimumSize(800, 550)
        self.setStyleSheet(STYLESHEET)
        self.setAcceptDrops(True)

        # 菜单栏
        self._create_menu_bar()

        # 工具栏
        self._create_toolbar()

        # 中心组件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        # 分割器
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # 左侧面板
        left_panel = self._create_left_panel()
        splitter.addWidget(left_panel)

        # 右侧面板（预览）
        right_panel = self._create_right_panel()
        splitter.addWidget(right_panel)

        splitter.setSizes([380, 720])

        # 状态栏
        self._statusbar = QStatusBar()
        self.setStatusBar(self._statusbar)
        self._statusbar.showMessage("就绪 — 请添加PDF文件开始转换")

    def _create_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        # 文件菜单
        file_menu = menu_bar.addMenu("文件(&F)")

        open_action = QAction("添加PDF文件(&O)...", self)
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self._on_add_files)
        file_menu.addAction(open_action)

        open_folder_action = QAction("添加文件夹(&D)...", self)
        open_folder_action.triggered.connect(self._on_add_folder)
        file_menu.addAction(open_folder_action)

        file_menu.addSeparator()

        exit_action = QAction("退出(&X)", self)
        exit_action.setShortcut(QKeySequence("Alt+F4"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # 帮助菜单
        help_menu = menu_bar.addMenu("帮助(&H)")
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("工具栏")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(20, 20))
        self.addToolBar(toolbar)

        self._btn_toolbar_add = QPushButton("  添加文件  ")
        self._btn_toolbar_add.clicked.connect(self._on_add_files)
        toolbar.addWidget(self._btn_toolbar_add)

        toolbar.addSeparator()

        self._btn_toolbar_convert = QPushButton("  开始转换  ")
        self._btn_toolbar_convert.clicked.connect(self._on_start_conversion)
        toolbar.addWidget(self._btn_toolbar_convert)

        self._btn_toolbar_cancel = QPushButton("  取消  ")
        self._btn_toolbar_cancel.setObjectName("dangerBtn")
        self._btn_toolbar_cancel.clicked.connect(self._on_cancel)
        self._btn_toolbar_cancel.setEnabled(False)
        toolbar.addWidget(self._btn_toolbar_cancel)

    def _create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # --- 文件列表 ---
        file_group = QGroupBox("PDF文件列表")
        file_layout = QVBoxLayout(file_group)

        hint_label = QLabel("拖拽PDF文件到此处，或点击下方按钮添加")
        hint_label.setStyleSheet("color: #888888; font-size: 11px;")
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        file_layout.addWidget(hint_label)

        self._file_list = FileListWidget()
        file_layout.addWidget(self._file_list)

        btn_row = QHBoxLayout()
        self._btn_add = QPushButton("添加文件")
        self._btn_add.clicked.connect(self._on_add_files)
        btn_row.addWidget(self._btn_add)

        self._btn_add_folder = QPushButton("添加文件夹")
        self._btn_add_folder.setObjectName("secondaryBtn")
        self._btn_add_folder.clicked.connect(self._on_add_folder)
        btn_row.addWidget(self._btn_add_folder)

        self._btn_remove = QPushButton("移除选中")
        self._btn_remove.setObjectName("secondaryBtn")
        self._btn_remove.clicked.connect(self._file_list.remove_selected)
        btn_row.addWidget(self._btn_remove)

        self._btn_clear = QPushButton("清空")
        self._btn_clear.setObjectName("dangerBtn")
        self._btn_clear.clicked.connect(self._file_list.clear_all)
        btn_row.addWidget(self._btn_clear)

        file_layout.addLayout(btn_row)
        layout.addWidget(file_group)

        # --- 输出设置 ---
        settings_group = QGroupBox("转换设置")
        settings_layout = QVBoxLayout(settings_group)

        # 输出目录
        out_dir_row = QHBoxLayout()
        out_dir_row.addWidget(QLabel("输出目录:"))
        self._edit_output_dir = QLineEdit()
        self._edit_output_dir.setPlaceholderText("默认与PDF文件同目录")
        self._edit_output_dir.setReadOnly(True)
        out_dir_row.addWidget(self._edit_output_dir)
        btn_browse = QPushButton("浏览")
        btn_browse.setObjectName("secondaryBtn")
        btn_browse.setFixedWidth(60)
        btn_browse.clicked.connect(self._on_browse_output_dir)
        out_dir_row.addWidget(btn_browse)
        settings_layout.addLayout(out_dir_row)

        # 图片格式
        img_row = QHBoxLayout()
        img_row.addWidget(QLabel("图片格式:"))
        self._combo_img_format = QComboBox()
        self._combo_img_format.addItems(["png", "jpg", "webp"])
        self._combo_img_format.setCurrentText("png")
        img_row.addWidget(self._combo_img_format)

        img_row.addWidget(QLabel("最小图片(字节):"))
        self._spin_min_img = QSpinBox()
        self._spin_min_img.setRange(0, 100000)
        self._spin_min_img.setValue(500)
        self._spin_min_img.setSingleStep(100)
        img_row.addWidget(self._spin_min_img)
        settings_layout.addLayout(img_row)

        # 页面分隔
        sep_row = QHBoxLayout()
        self._chk_page_sep = QCheckBox("页间添加分隔线 (---)")
        self._chk_page_sep.setChecked(True)
        sep_row.addWidget(self._chk_page_sep)
        settings_layout.addLayout(sep_row)

        layout.addWidget(settings_group)

        # --- 进度区域 ---
        progress_group = QGroupBox("转换进度")
        progress_layout = QVBoxLayout(progress_group)

        self._label_status = QLabel("等待开始...")
        self._label_status.setStyleSheet("font-size: 12px;")
        progress_layout.addWidget(self._label_status)

        self._progress_bar = QProgressBar()
        self._progress_bar.setValue(0)
        progress_layout.addWidget(self._progress_bar)

        # 转换按钮
        convert_row = QHBoxLayout()
        self._btn_convert = QPushButton("开始转换")
        self._btn_convert.setFixedHeight(36)
        self._btn_convert.setStyleSheet("font-size: 14px; font-weight: bold;")
        self._btn_convert.clicked.connect(self._on_start_conversion)
        convert_row.addWidget(self._btn_convert)

        self._btn_cancel = QPushButton("取消")
        self._btn_cancel.setObjectName("dangerBtn")
        self._btn_cancel.setFixedHeight(36)
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.clicked.connect(self._on_cancel)
        convert_row.addWidget(self._btn_cancel)
        progress_layout.addLayout(convert_row)

        layout.addWidget(progress_group)

        return panel

    def _create_right_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        title = QLabel("Markdown 预览")
        title.setObjectName("titleLabel")
        layout.addWidget(title)

        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setPlaceholderText(
            "转换完成后将在此显示Markdown预览...\n\n"
            "支持的功能：\n"
            "  • 标题层级识别（H1-H6）\n"
            "  • 粗体、斜体文本\n"
            "  • 图片提取与嵌入\n"
            "  • 表格转换\n"
            "  • 代码块检测\n"
            "  • 有序/无序列表\n"
        )
        mono_font = QFont("Consolas", 11)
        mono_font.setStyleHint(QFont.StyleHint.Monospace)
        self._preview.setFont(mono_font)
        layout.addWidget(self._preview)

        # 底部按钮
        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton("复制到剪贴板")
        self._btn_copy.setObjectName("secondaryBtn")
        self._btn_copy.clicked.connect(self._on_copy_preview)
        self._btn_copy.setEnabled(False)
        btn_row.addWidget(self._btn_copy)

        self._btn_open_dir = QPushButton("打开输出目录")
        self._btn_open_dir.setObjectName("secondaryBtn")
        self._btn_open_dir.clicked.connect(self._on_open_output_dir)
        self._btn_open_dir.setEnabled(False)
        btn_row.addWidget(self._btn_open_dir)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        return panel

    # ------------------------------------------------------------------
    # 信号连接
    # ------------------------------------------------------------------

    def _connect_signals(self) -> None:
        self._file_list.model().rowsInserted.connect(self._update_button_states)
        self._file_list.model().rowsRemoved.connect(self._update_button_states)
        self._file_list.model().modelReset.connect(self._update_button_states)

    # ------------------------------------------------------------------
    # 按钮状态管理
    # ------------------------------------------------------------------

    def _update_button_states(self) -> None:
        has_files = self._file_list.file_count > 0
        is_running = self._is_running()

        self._btn_convert.setEnabled(has_files and not is_running)
        self._btn_toolbar_convert.setEnabled(has_files and not is_running)
        self._btn_cancel.setEnabled(is_running)
        self._btn_toolbar_cancel.setEnabled(is_running)
        self._btn_remove.setEnabled(has_files and not is_running)
        self._btn_clear.setEnabled(has_files and not is_running)

    def _is_running(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            return True
        if self._batch_worker is not None and self._batch_worker.isRunning():
            return True
        return False

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------

    def _on_add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择PDF文件", "",
            "PDF文件 (*.pdf);;所有文件 (*)",
        )
        for f in files:
            self._file_list.add_file(f)

    def _on_add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if not folder:
            return
        count = 0
        for root, _dirs, filenames in os.walk(folder):
            for fname in filenames:
                if fname.lower().endswith(".pdf"):
                    self._file_list.add_file(os.path.join(root, fname))
                    count += 1
        if count == 0:
            QMessageBox.information(self, "提示", "所选文件夹中未找到PDF文件。")

    def _on_browse_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if folder:
            self._output_dir = folder
            self._edit_output_dir.setText(folder)

    def _on_start_conversion(self) -> None:
        paths = self._file_list.get_file_paths()
        if not paths:
            QMessageBox.warning(self, "提示", "请先添加PDF文件。")
            return

        page_sep = "\n\n---\n\n" if self._chk_page_sep.isChecked() else "\n\n"
        img_format = self._combo_img_format.currentText()
        min_img_size = self._spin_min_img.value()

        # 构建配置
        configs: List[ConversionConfig] = []
        for path in paths:
            output_dir = self._output_dir if self._output_dir else os.path.dirname(path)
            configs.append(ConversionConfig(
                pdf_path=path,
                output_dir=output_dir,
                image_format=img_format,
                page_separator=page_sep,
                min_image_size=min_img_size,
            ))

        # 清空预览
        self._preview.clear()
        self._progress_bar.setValue(0)

        if len(configs) == 1:
            self._start_single_conversion(configs[0])
        else:
            self._start_batch_conversion(configs)

    def _start_single_conversion(self, config: ConversionConfig) -> None:
        self._worker = ConversionWorker(config)
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.error.connect(self._on_worker_error)
        self._worker.start()
        self._label_status.setText(f"正在转换: {os.path.basename(config.pdf_path)}")
        self._update_button_states()

    def _start_batch_conversion(self, configs: List[ConversionConfig]) -> None:
        self._batch_worker = BatchConversionWorker(configs)
        self._batch_worker.file_progress.connect(self._on_batch_file_progress)
        self._batch_worker.page_progress.connect(self._on_worker_progress)
        self._batch_worker.file_finished.connect(self._on_batch_file_finished)
        self._batch_worker.all_finished.connect(self._on_batch_all_finished)
        self._batch_worker.start()
        self._label_status.setText(f"批量转换: 共 {len(configs)} 个文件")
        self._progress_bar.setMaximum(len(configs))
        self._progress_bar.setValue(0)
        self._update_button_states()

    def _on_cancel(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
        if self._batch_worker and self._batch_worker.isRunning():
            self._batch_worker.cancel()
        self._label_status.setText("正在取消...")

    # ------------------------------------------------------------------
    # Worker 回调
    # ------------------------------------------------------------------

    def _on_worker_progress(self, current: int, total: int, msg: str) -> None:
        if total > 0:
            self._progress_bar.setMaximum(total)
            self._progress_bar.setValue(current)
        self._label_status.setText(msg)
        self._statusbar.showMessage(msg)

    def _on_worker_finished(self, result: ConversionResult) -> None:
        self._worker = None
        self._update_button_states()

        if result.success:
            self._progress_bar.setValue(self._progress_bar.maximum())
            self._label_status.setText(
                f"转换完成! {result.total_pages}页, {result.image_count}张图片"
            )
            self._statusbar.showMessage(f"已保存: {result.output_path}")

            # 显示预览
            self._preview.setPlainText(result.markdown_text)
            self._btn_copy.setEnabled(True)
            self._btn_open_dir.setEnabled(True)

            # 记录输出目录
            if not self._output_dir:
                self._output_dir = os.path.dirname(result.output_path)

            QMessageBox.information(
                self, "转换完成",
                f"文件已保存到:\n{result.output_path}\n\n"
                f"共 {result.total_pages} 页，{result.image_count} 张图片",
            )
        else:
            self._label_status.setText(f"转换失败: {result.error_message}")
            self._progress_bar.setValue(0)
            if result.error_message and "取消" not in result.error_message:
                QMessageBox.critical(self, "转换失败", result.error_message)

    def _on_worker_error(self, msg: str) -> None:
        logger.error(f"Worker错误: {msg}")

    def _on_batch_file_progress(self, current: int, total: int, filename: str) -> None:
        self._progress_bar.setMaximum(total)
        self._progress_bar.setValue(current - 1)
        self._label_status.setText(f"[{current}/{total}] 正在转换: {filename}")

    def _on_batch_file_finished(self, result: ConversionResult) -> None:
        if result.success:
            # 显示最后一个成功转换的预览
            self._preview.setPlainText(result.markdown_text)
            self._btn_copy.setEnabled(True)
            self._btn_open_dir.setEnabled(True)
            if not self._output_dir:
                self._output_dir = os.path.dirname(result.output_path)

    def _on_batch_all_finished(self, success: int, failed: int) -> None:
        self._batch_worker = None
        self._update_button_states()
        total = success + failed
        self._progress_bar.setValue(self._progress_bar.maximum())
        self._label_status.setText(f"批量转换完成: {success}成功, {failed}失败 (共{total}个)")
        self._statusbar.showMessage(f"批量转换完成: {success}/{total}")

        msg = f"批量转换完成!\n\n成功: {success} 个\n失败: {failed} 个\n共计: {total} 个"
        if failed > 0:
            QMessageBox.warning(self, "批量转换完成", msg)
        else:
            QMessageBox.information(self, "批量转换完成", msg)

    # ------------------------------------------------------------------
    # 其他操作
    # ------------------------------------------------------------------

    def _on_copy_preview(self) -> None:
        text = self._preview.toPlainText()
        if text:
            clipboard = QApplication.clipboard()
            if clipboard:
                clipboard.setText(text)
                self._statusbar.showMessage("已复制到剪贴板", 3000)

    def _on_open_output_dir(self) -> None:
        target_dir = self._output_dir
        if not target_dir or not os.path.isdir(target_dir):
            QMessageBox.warning(self, "提示", "输出目录不存在。")
            return
        os.startfile(target_dir)  # Windows only

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            "关于",
            "<h3>PDF → Markdown 转换工具</h3>"
            "<p>版本: 1.0.0</p>"
            "<p>功能特性:</p>"
            "<ul>"
            "<li>精准识别PDF文档结构（标题、段落、列表）</li>"
            "<li>提取并保存PDF中的图片</li>"
            "<li>检测粗体、斜体、等宽字体</li>"
            "<li>表格转换为Markdown格式</li>"
            "<li>代码块自动识别</li>"
            "<li>支持批量转换</li>"
            "</ul>"
            "<p>技术栈: PyMuPDF + PySide6</p>",
        )

    # ------------------------------------------------------------------
    # 拖拽支持（主窗口级别）
    # ------------------------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if path.lower().endswith(".pdf"):
                    self._file_list.add_file(path)
            event.acceptProposedAction()

    def closeEvent(self, event) -> None:
        if self._is_running():
            reply = QMessageBox.question(
                self, "确认退出",
                "转换正在进行中，确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
            # 取消正在运行的任务
            self._on_cancel()
        event.accept()
