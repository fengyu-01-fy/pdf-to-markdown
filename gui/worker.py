"""
后台工作线程 - 在独立线程中执行PDF解析和Markdown转换，避免阻塞GUI。
"""
from __future__ import annotations

import os
import traceback
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QThread, Signal

from core.image_handler import ImageHandler
from core.md_converter import MarkdownConverter
from core.pdf_parser import PDFParser
from utils.logger import get_logger

logger = get_logger("pdf2md.worker")


@dataclass
class ConversionConfig:
    """转换配置参数"""
    pdf_path: str
    output_dir: str
    image_format: str = "png"
    page_separator: str = "\n\n---\n\n"
    min_image_size: int = 500
    image_subdir: str = "images"


@dataclass
class ConversionResult:
    """转换结果"""
    success: bool
    pdf_path: str
    output_path: str = ""
    markdown_text: str = ""
    error_message: str = ""
    total_pages: int = 0
    image_count: int = 0


class ConversionWorker(QThread):
    """
    PDF转Markdown的后台工作线程。

    Signals:
        progress: (当前页, 总页数, 状态文本)
        finished: (ConversionResult)
        error: (错误信息)
    """

    progress = Signal(int, int, str)
    finished = Signal(object)
    error = Signal(str)

    def __init__(self, config: ConversionConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self._is_cancelled = False

    def cancel(self) -> None:
        """请求取消转换。"""
        self._is_cancelled = True

    def run(self) -> None:
        """线程主函数：执行PDF解析和Markdown转换。"""
        config = self.config
        result = ConversionResult(
            success=False,
            pdf_path=config.pdf_path,
        )

        try:
            self._validate_config(config)

            # 1. 解析PDF
            self.progress.emit(0, 0, "正在解析PDF文件...")
            parser = PDFParser(config.pdf_path)
            doc_result = parser.parse(progress_callback=self._on_parse_progress)

            if self._is_cancelled:
                result.error_message = "用户已取消"
                self.finished.emit(result)
                return

            result.total_pages = doc_result.total_pages

            # 2. 创建图片处理器
            self.progress.emit(0, 0, "正在准备图片处理...")
            image_handler = ImageHandler(
                output_dir=config.output_dir,
                image_subdir=config.image_subdir,
                image_format=config.image_format,
                min_size=config.min_image_size,
            )

            # 3. 转换为Markdown
            self.progress.emit(0, 0, "正在生成Markdown...")
            base_name = os.path.splitext(os.path.basename(config.pdf_path))[0]
            converter = MarkdownConverter(
                image_handler=image_handler,
                page_separator=config.page_separator,
                base_name=base_name,
            )
            markdown_text = converter.convert(doc_result)

            if self._is_cancelled:
                result.error_message = "用户已取消"
                self.finished.emit(result)
                return

            # 4. 保存Markdown文件
            output_filename = f"{base_name}.md"
            output_path = os.path.join(config.output_dir, output_filename)
            self.progress.emit(0, 0, "正在保存文件...")

            with open(output_path, "w", encoding="utf-8") as f:
                f.write(markdown_text)

            # 统计图片数
            image_dir = image_handler.image_dir
            image_count = 0
            if os.path.isdir(image_dir):
                image_count = len([
                    f for f in os.listdir(image_dir)
                    if os.path.isfile(os.path.join(image_dir, f))
                ])

            result.success = True
            result.output_path = output_path
            result.markdown_text = markdown_text
            result.image_count = image_count

            logger.info(
                f"转换成功: {config.pdf_path} -> {output_path} "
                f"({result.total_pages}页, {image_count}张图片)"
            )

        except Exception as e:
            error_msg = f"转换失败: {e}"
            logger.error(f"{error_msg}\n{traceback.format_exc()}")
            result.error_message = error_msg
            self.error.emit(error_msg)

        self.finished.emit(result)

    def _on_parse_progress(self, current: int, total: int) -> None:
        """解析进度回调。"""
        if self._is_cancelled:
            raise InterruptedError("用户取消了转换操作")
        self.progress.emit(current, total, f"正在解析第 {current}/{total} 页...")

    @staticmethod
    def _validate_config(config: ConversionConfig) -> None:
        """验证配置参数。"""
        if not os.path.isfile(config.pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {config.pdf_path}")

        if not config.output_dir:
            raise ValueError("未指定输出目录")

        os.makedirs(config.output_dir, exist_ok=True)


class BatchConversionWorker(QThread):
    """
    批量转换工作线程。

    Signals:
        file_progress: (当前文件索引, 总文件数, 文件名)
        page_progress: (当前页, 总页数, 状态文本)
        file_finished: (ConversionResult)
        all_finished: (成功数, 失败数)
        error: (错误信息)
    """

    file_progress = Signal(int, int, str)
    page_progress = Signal(int, int, str)
    file_finished = Signal(object)
    all_finished = Signal(int, int)
    error = Signal(str)

    def __init__(self, configs: list, parent=None):
        super().__init__(parent)
        self.configs: list[ConversionConfig] = configs
        self._is_cancelled = False

    def cancel(self) -> None:
        self._is_cancelled = True

    def run(self) -> None:
        success_count = 0
        fail_count = 0
        total = len(self.configs)

        for idx, config in enumerate(self.configs):
            if self._is_cancelled:
                break

            filename = os.path.basename(config.pdf_path)
            self.file_progress.emit(idx + 1, total, filename)

            result = self._convert_single(config)
            self.file_finished.emit(result)

            if result.success:
                success_count += 1
            else:
                fail_count += 1

        self.all_finished.emit(success_count, fail_count)

    def _convert_single(self, config: ConversionConfig) -> ConversionResult:
        """转换单个文件。"""
        result = ConversionResult(success=False, pdf_path=config.pdf_path)

        try:
            parser = PDFParser(config.pdf_path)
            doc_result = parser.parse(
                progress_callback=lambda c, t: self.page_progress.emit(
                    c, t, f"解析 {os.path.basename(config.pdf_path)} 第 {c}/{t} 页"
                )
            )

            if self._is_cancelled:
                result.error_message = "用户已取消"
                return result

            result.total_pages = doc_result.total_pages

            image_handler = ImageHandler(
                output_dir=config.output_dir,
                image_subdir=config.image_subdir,
                image_format=config.image_format,
                min_size=config.min_image_size,
            )

            base_name = os.path.splitext(os.path.basename(config.pdf_path))[0]
            converter = MarkdownConverter(
                image_handler=image_handler,
                page_separator=config.page_separator,
                base_name=base_name,
            )
            markdown_text = converter.convert(doc_result)

            output_path = os.path.join(config.output_dir, f"{base_name}.md")
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(markdown_text)

            image_dir = image_handler.image_dir
            image_count = 0
            if os.path.isdir(image_dir):
                image_count = len([
                    f for f in os.listdir(image_dir)
                    if os.path.isfile(os.path.join(image_dir, f))
                ])

            result.success = True
            result.output_path = output_path
            result.markdown_text = markdown_text
            result.image_count = image_count

        except Exception as e:
            result.error_message = str(e)
            logger.error(f"批量转换失败 {config.pdf_path}: {e}")

        return result
