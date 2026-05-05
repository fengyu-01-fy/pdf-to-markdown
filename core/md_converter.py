"""
Markdown转换器 - 将PDF解析结果转换为格式良好的Markdown文本。

核心策略：
1. 保留文本的粗体、斜体格式
2. 正确处理标题层级
3. 生成标准Markdown表格
4. 图片引用使用相对路径
5. 代码块使用围栏语法
6. 智能合并相邻的同类元素
"""
from __future__ import annotations

import re
from typing import List, Optional

from core.image_handler import ImageHandler
from core.pdf_parser import (
    ContentElement,
    DocumentResult,
    ElementType,
    PageResult,
    TextSpan,
)
from utils.logger import get_logger

logger = get_logger("pdf2md.converter")


class MarkdownConverter:
    """
    将 DocumentResult 转换为 Markdown 文本。

    Args:
        image_handler: 图片处理器实例（可选，为None则跳过图片）
        page_separator: 页间分隔方式
        base_name: 图片文件基础名称
    """

    def __init__(
        self,
        image_handler: Optional[ImageHandler] = None,
        page_separator: str = "\n\n---\n\n",
        base_name: str = "image",
    ):
        self.image_handler = image_handler
        self.page_separator = page_separator
        self.base_name = base_name

    def convert(self, doc_result: DocumentResult) -> str:
        """
        将整个文档转换为Markdown字符串。

        Args:
            doc_result: PDF解析结果

        Returns:
            Markdown格式的字符串
        """
        logger.info(f"开始转换: {doc_result.filename}")

        page_texts: List[str] = []
        for page in doc_result.pages:
            try:
                md_text = self._convert_page(page)
                if md_text.strip():
                    page_texts.append(md_text)
            except Exception as e:
                logger.warning(f"转换第 {page.page_number} 页失败: {e}")
                page_texts.append(f"<!-- 第 {page.page_number} 页转换失败 -->\n")

        result = self.page_separator.join(page_texts)

        # 后处理：清理多余空行
        result = self._clean_output(result)

        logger.info("Markdown转换完成")
        return result

    def _convert_page(self, page: PageResult) -> str:
        """转换单页内容。"""
        parts: List[str] = []

        for element in page.elements:
            try:
                md = self._convert_element(element)
                if md is not None:
                    parts.append(md)
            except Exception as e:
                logger.debug(f"元素转换失败: {e}")

        return "\n\n".join(parts)

    def _convert_element(self, element: ContentElement) -> Optional[str]:
        """将单个元素转换为Markdown。"""
        handlers = {
            ElementType.HEADING: self._convert_heading,
            ElementType.PARAGRAPH: self._convert_paragraph,
            ElementType.LIST_ITEM: self._convert_list_item,
            ElementType.CODE_BLOCK: self._convert_code_block,
            ElementType.IMAGE: self._convert_image,
            ElementType.TABLE: self._convert_table,
            ElementType.HORIZONTAL_RULE: self._convert_hr,
        }

        handler = handlers.get(element.element_type)
        if handler is None:
            return None
        return handler(element)

    # ------------------------------------------------------------------
    # 各元素类型的转换
    # ------------------------------------------------------------------

    def _convert_heading(self, element: ContentElement) -> str:
        """转换标题。"""
        level = max(1, min(element.heading_level, 6))
        text = self._spans_to_inline_md(element.spans).strip()
        # 标题内不保留换行
        text = text.replace("\n", " ").strip()
        return f"{'#' * level} {text}"

    def _convert_paragraph(self, element: ContentElement) -> str:
        """转换段落。"""
        text = self._spans_to_inline_md(element.spans).strip()
        if not text:
            return ""
        return text

    def _convert_list_item(self, element: ContentElement) -> str:
        """转换列表项。"""
        text = self._spans_to_inline_md(element.spans).strip()

        # 检查有序列表
        m_ordered = re.match(r"^(\d{1,3})[.)]\s+(.*)", text, re.DOTALL)
        if m_ordered:
            num = m_ordered.group(1)
            content = m_ordered.group(2).strip()
            return f"{num}. {content}"

        # 无序列表：统一替换项目符号
        m_unordered = re.match(
            r"^[\u2022\u2023\u25E6\u2043\u2219•●○▪▸►\-–—]\s*(.*)",
            text, re.DOTALL,
        )
        if m_unordered:
            content = m_unordered.group(1).strip()
            return f"- {content}"

        return f"- {text}"

    def _convert_code_block(self, element: ContentElement) -> str:
        """转换代码块。"""
        code_text = "".join(s.text for s in element.spans)
        # 规范化换行
        code_text = code_text.replace("\r\n", "\n").strip()
        return f"```\n{code_text}\n```"

    def _convert_image(self, element: ContentElement) -> Optional[str]:
        """转换图片。"""
        if self.image_handler is None or element.image_data is None:
            return f"<!-- 图片 {element.image_index} -->"

        result = self.image_handler.save_image(
            image_data=element.image_data,
            image_index=element.image_index,
            original_ext=element.image_ext,
            base_name=self.base_name,
        )

        if result is None:
            return None

        rel_path, _ = result
        return f"![图片{element.image_index}]({rel_path})"

    def _convert_table(self, element: ContentElement) -> str:
        """转换表格为Markdown表格。"""
        rows = element.table_rows
        if not rows:
            return ""

        # 确保所有行列数一致
        max_cols = max(len(row) for row in rows)
        normalized_rows = []
        for row in rows:
            padded = row + [""] * (max_cols - len(row))
            # 清理单元格内容（去除换行，转义管道符）
            cleaned = [self._escape_table_cell(cell) for cell in padded]
            normalized_rows.append(cleaned)

        if not normalized_rows:
            return ""

        lines: List[str] = []

        # 表头
        header = normalized_rows[0]
        lines.append("| " + " | ".join(header) + " |")

        # 分隔行
        sep = "| " + " | ".join(["---"] * max_cols) + " |"
        lines.append(sep)

        # 数据行
        for row in normalized_rows[1:]:
            lines.append("| " + " | ".join(row) + " |")

        return "\n".join(lines)

    @staticmethod
    def _convert_hr(_element: ContentElement) -> str:
        """转换水平线。"""
        return "---"

    # ------------------------------------------------------------------
    # 内联Markdown格式化
    # ------------------------------------------------------------------

    def _spans_to_inline_md(self, spans: List[TextSpan]) -> str:
        """
        将一组TextSpan转换为带内联格式的Markdown文本。
        处理粗体、斜体等格式标记。
        """
        if not spans:
            return ""

        parts: List[str] = []

        for span in spans:
            text = span.text
            if not text:
                continue

            # 纯换行/空白不做格式包裹
            if text.strip() == "":
                parts.append(text)
                continue

            # 保留前后空白
            leading = ""
            trailing = ""
            stripped = text
            if text != text.lstrip():
                leading = text[: len(text) - len(text.lstrip())]
                stripped = text.lstrip()
            if stripped != stripped.rstrip():
                trailing = stripped[len(stripped.rstrip()) :]
                stripped = stripped.rstrip()

            if not stripped:
                parts.append(text)
                continue

            # 转义Markdown特殊字符（不对粗体/斜体标记做转义）
            formatted = self._escape_md_inline(stripped)

            # 应用格式
            if span.is_bold and span.is_italic:
                formatted = f"***{formatted}***"
            elif span.is_bold:
                formatted = f"**{formatted}**"
            elif span.is_italic:
                formatted = f"*{formatted}*"

            parts.append(f"{leading}{formatted}{trailing}")

        result = "".join(parts)

        # 清理行内多余空格
        result = re.sub(r" {3,}", "  ", result)
        # 合并相邻重复格式标记（例如 **text1****text2** -> **text1text2**）
        result = re.sub(r"\*\*\*\*", "", result)
        result = re.sub(r"\*\*\s*\*\*", " ", result)

        return result

    @staticmethod
    def _escape_md_inline(text: str) -> str:
        """转义Markdown内联特殊字符（保守策略，仅转义容易引起歧义的字符）。"""
        # 不转义 *（用于格式标记）和常见字符
        text = text.replace("\\", "\\\\")
        text = text.replace("`", "\\`")
        text = text.replace("[", "\\[")
        text = text.replace("]", "\\]")
        # 不转义 # - 只在行首有意义
        return text

    @staticmethod
    def _escape_table_cell(text: str) -> str:
        """转义表格单元格中的特殊字符。"""
        text = text.replace("\n", " ").replace("\r", "")
        text = text.replace("|", "\\|")
        return text.strip()

    # ------------------------------------------------------------------
    # 后处理
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_output(text: str) -> str:
        """清理最终输出：合并多余空行、修复格式问题。"""
        # 不超过两个连续空行
        text = re.sub(r"\n{4,}", "\n\n\n", text)
        # 去除行尾空格
        lines = [line.rstrip() for line in text.split("\n")]
        text = "\n".join(lines)
        # 确保文件末尾有且仅有一个换行
        text = text.strip() + "\n"
        return text
