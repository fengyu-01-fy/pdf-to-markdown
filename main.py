"""
PDF转Markdown工具 - 入口文件

启动方式:
    python main.py
"""
import sys
import os

# 确保项目根目录在sys.path中，以便各模块正确导入
_project_root = os.path.dirname(os.path.abspath(__file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from gui.main_window import MainWindow
from utils.logger import setup_logger


def main() -> None:
    # 初始化日志
    log_dir = os.path.join(_project_root, "logs")
    setup_logger(log_dir=log_dir, console_output=True)

    # 高DPI支持
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)

    # 设置默认字体
    default_font = QFont("Microsoft YaHei UI", 9)
    default_font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(default_font)

    # 应用程序属性
    app.setApplicationName("PDF2Markdown")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("PDF2MD")

    # 创建并显示主窗口
    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
