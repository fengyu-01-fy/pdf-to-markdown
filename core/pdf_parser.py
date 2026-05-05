"""
PDF解析引擎 - 精准提取PDF中的文字、图片、表格和文档结构。

核心功能：
1. 文字提取：保留字体名称、大小、粗体/斜体等属性
2. 图片提取：识别并导出内嵌图片
3. 表格检测：利用PyMuPDF内置表格识别
4. 结构分析：基于字体大小推断标题层级，检测列表、代码块等
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional, Tuple

import fitz  # PyMuPDF

from utils.logger import get_logger

logger = get_logger("pdf2md.parser")


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------

class ElementType(Enum):
    """文档元素类型"""
    HEADING = auto()
    PARAGRAPH = auto()
    LIST_ITEM = auto()
    CODE_BLOCK = auto()
    IMAGE = auto()
    TABLE = auto()
    HORIZONTAL_RULE = auto()
    EMPTY_LINE = auto()


@dataclass
class TextSpan:
    """一段具有相同格式的文本片段"""
    text: str
    font_name: str
    font_size: float
    is_bold: bool
    is_italic: bool
    is_monospace: bool
    color: int  # RGB integer
    origin: Tuple[float, float] = (0.0, 0.0)


@dataclass
class ContentElement:
    """一个文档内容元素（段落、标题、图片、表格等）"""
    element_type: ElementType
    bbox: Tuple[float, float, float, float] = (0, 0, 0, 0)
    # 文本类元素
    spans: List[TextSpan] = field(default_factory=list)
    heading_level: int = 0  # 1-6，仅 HEADING 类型有效
    # 图片类元素
    image_data: Optional[bytes] = None
    image_ext: str = "png"
    image_index: int = 0
    # 表格类元素
    table_rows: List[List[str]] = field(default_factory=list)

    @property
    def plain_text(self) -> str:
        return "".join(s.text for s in self.spans)


@dataclass
class PageResult:
    """单页解析结果"""
    page_number: int
    width: float
    height: float
    elements: List[ContentElement] = field(default_factory=list)


@dataclass
class DocumentResult:
    """整篇文档解析结果"""
    filename: str
    total_pages: int
    pages: List[PageResult] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 常见等宽字体关键词（用于检测代码块）
MONOSPACE_KEYWORDS = (
    "courier", "consolas", "mono", "menlo", "dejavu sans mono",
    "liberation mono", "source code", "fira code", "jetbrains",
    "inconsolata", "droid sans mono", "roboto mono",
)

# 列表项正则
RE_UNORDERED_LIST = re.compile(r"^[\s]*([\u2022\u2023\u25E6\u2043\u2219•●○▪▸►\-–—])\s+")
RE_ORDERED_LIST = re.compile(r"^[\s]*(\d{1,3})[.)]\s+")

# 水平线检测
RE_HORIZONTAL_RULE = re.compile(r"^[\s]*([-_=*]{3,})[\s]*$")


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def _is_bold(flags: int) -> bool:
    """根据 fitz span flags 判断是否粗体。flags bit 4 (16) = bold"""
    return bool(flags & (1 << 4))


def _is_italic(flags: int) -> bool:
    """根据 fitz span flags 判断是否斜体。flags bit 1 (2) = italic"""
    return bool(flags & (1 << 1))


def _is_monospace(flags: int, font_name: str) -> bool:
    """判断是否等宽字体：先看 flags bit 3 (8)，再看字体名"""
    if flags & (1 << 3):
        return True
    font_lower = font_name.lower()
    return any(kw in font_lower for kw in MONOSPACE_KEYWORDS)


def _classify_heading_levels(font_sizes: List[float], body_size: float) -> dict:
    """
    根据文档中出现的字体大小分布，将大于正文大小的字号映射到 H1-H6。
    返回 {font_size: heading_level} 字典。
    """
    larger_sizes = sorted(set(s for s in font_sizes if s > body_size + 0.5), reverse=True)
    mapping: dict = {}
    for i, size in enumerate(larger_sizes):
        level = min(i + 1, 6)
        mapping[size] = level
    return mapping


def _detect_body_font_size(spans_info: List[Tuple[float, int]]) -> float:
    """
    通过统计字号出现的字符数来确定正文字号（出现最多的字号即为正文）。

    Args:
        spans_info: [(font_size, char_count), ...]

    Returns:
        正文字号
    """
    if not spans_info:
        return 12.0

    size_counts: dict = {}
    for size, count in spans_info:
        rounded = round(size, 1)
        size_counts[rounded] = size_counts.get(rounded, 0) + count

    body_size = max(size_counts, key=size_counts.get)  # type: ignore
    return body_size


# ---------------------------------------------------------------------------
# PDFParser 主类
# ---------------------------------------------------------------------------

class PDFParser:
    """
    PDF解析器：打开PDF文件，逐页提取内容并进行结构分析。

    使用方法：
        parser = PDFParser("example.pdf")
        result = parser.parse()
    """

    def __init__(self, pdf_path: str):
        if not os.path.isfile(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        self.pdf_path = pdf_path
        self._doc: Optional[fitz.Document] = None
        self._body_size: float = 12.0
        self._heading_map: dict = {}
        self._image_counter: int = 0

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def parse(self, progress_callback=None) -> DocumentResult:
        """
        解析整个PDF文档。

        Args:
            progress_callback: 可选回调函数 callback(current_page, total_pages)

        Returns:
            DocumentResult 结构化解析结果
        """
        logger.info(f"开始解析: {self.pdf_path}")
        try:
            self._doc = fitz.open(self.pdf_path)
        except Exception as e:
            logger.error(f"无法打开PDF文件: {e}")
            raise RuntimeError(f"无法打开PDF文件: {e}") from e

        total_pages = len(self._doc)
        result = DocumentResult(
            filename=os.path.basename(self.pdf_path),
            total_pages=total_pages,
        )

        # 第一遍：收集全文字号分布，确定正文字号
        self._analyze_font_distribution()

        # 第二遍：逐页提取
        for page_idx in range(total_pages):
            try:
                page_result = self._parse_page(page_idx)
                result.pages.append(page_result)
            except Exception as e:
                logger.warning(f"解析第 {page_idx + 1} 页时出错: {e}")
                result.pages.append(PageResult(
                    page_number=page_idx + 1,
                    width=0, height=0,
                ))

            if progress_callback is not None:
                try:
                    progress_callback(page_idx + 1, total_pages)
                except Exception:
                    pass

        self._doc.close()
        self._doc = None
        logger.info(f"解析完成: {total_pages} 页")
        return result

    # ------------------------------------------------------------------
    # 内部方法 - 字号分布分析
    # ------------------------------------------------------------------

    def _analyze_font_distribution(self) -> None:
        """第一遍扫描：收集所有span的字号和字符数量，确定正文字号和标题映射。"""
        spans_info: List[Tuple[float, int]] = []
        all_sizes: List[float] = []

        for page in self._doc:  # type: ignore
            try:
                blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
            except Exception:
                continue

            for block in blocks:
                if block.get("type") != 0:  # 0 = text block
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if not text:
                            continue
                        size = round(span.get("size", 12.0), 1)
                        char_count = len(text)
                        spans_info.append((size, char_count))
                        all_sizes.append(size)

        self._body_size = _detect_body_font_size(spans_info)
        self._heading_map = _classify_heading_levels(all_sizes, self._body_size)
        logger.debug(f"正文字号: {self._body_size}, 标题映射: {self._heading_map}")

    # ------------------------------------------------------------------
    # 内部方法 - 逐页解析
    # ------------------------------------------------------------------

    def _parse_page(self, page_idx: int) -> PageResult:
        """解析单页内容。"""
        page: fitz.Page = self._doc[page_idx]  # type: ignore
        page_rect = page.rect
        page_result = PageResult(
            page_number=page_idx + 1,
            width=page_rect.width,
            height=page_rect.height,
        )

        # 1. 提取表格区域（优先，后续文字提取时要排除表格覆盖区域）
        table_bboxes = []
        try:
            tables = page.find_tables()
            if tables and tables.tables:
                for table in tables.tables:
                    table_element = self._extract_table(table)
                    if table_element is not None:
                        page_result.elements.append(table_element)
                        table_bboxes.append(table_element.bbox)
        except Exception as e:
            logger.debug(f"第 {page_idx + 1} 页表格检测失败: {e}")

        # 2. 提取图片
        try:
            image_elements = self._extract_images(page, page_idx)
            page_result.elements.extend(image_elements)
        except Exception as e:
            logger.debug(f"第 {page_idx + 1} 页图片提取失败: {e}")

        # 3. 提取文本块
        try:
            text_elements = self._extract_text_elements(page, table_bboxes)
            page_result.elements.extend(text_elements)
        except Exception as e:
            logger.debug(f"第 {page_idx + 1} 页文本提取失败: {e}")

        # 4. 按垂直位置排序所有元素
        page_result.elements.sort(key=lambda e: (e.bbox[1], e.bbox[0]))

        return page_result

    # ------------------------------------------------------------------
    # 文本提取与分类
    # ------------------------------------------------------------------

    def _extract_text_elements(
        self, page: fitz.Page, exclude_bboxes: List[Tuple]
    ) -> List[ContentElement]:
        """提取并分类页面中的文本元素。"""
        elements: List[ContentElement] = []

        try:
            blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        except Exception as e:
            logger.warning(f"文本提取失败: {e}")
            return elements

        for block in blocks:
            if block.get("type") != 0:
                continue

            block_bbox = (
                block.get("bbox", (0, 0, 0, 0))
                if isinstance(block.get("bbox"), (list, tuple))
                else (0, 0, 0, 0)
            )

            # 跳过被表格覆盖的区域
            if self._bbox_overlaps_any(block_bbox, exclude_bboxes):
                continue

            # 收集 block 内所有 span
            block_spans: List[TextSpan] = []
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if not text:
                        continue
                    flags = span.get("flags", 0)
                    font_name = span.get("font", "")
                    font_size = span.get("size", self._body_size)
                    color = span.get("color", 0)
                    origin = tuple(span.get("origin", (0, 0)))

                    ts = TextSpan(
                        text=text,
                        font_name=font_name,
                        font_size=round(font_size, 1),
                        is_bold=_is_bold(flags),
                        is_italic=_is_italic(flags),
                        is_monospace=_is_monospace(flags, font_name),
                        color=color,
                        origin=origin,  # type: ignore
                    )
                    block_spans.append(ts)

                # 在每一行末尾加换行标记（用于保持行内结构）
                if block_spans and not block_spans[-1].text.endswith("\n"):
                    block_spans.append(TextSpan(
                        text="\n", font_name="", font_size=self._body_size,
                        is_bold=False, is_italic=False, is_monospace=False,
                        color=0,
                    ))

            if not block_spans:
                continue

            # 去掉末尾多余换行
            while block_spans and block_spans[-1].text.strip() == "":
                block_spans.pop()

            if not block_spans:
                continue

            element = self._classify_text_block(block_spans, block_bbox)
            elements.append(element)

        return elements

    def _classify_text_block(
        self, spans: List[TextSpan], bbox: Tuple
    ) -> ContentElement:
        """根据 span 属性对文本块进行分类。"""
        plain_text = "".join(s.text for s in spans).strip()

        # 水平线
        if RE_HORIZONTAL_RULE.match(plain_text):
            return ContentElement(
                element_type=ElementType.HORIZONTAL_RULE,
                bbox=bbox,
            )

        # 判断是否为等宽字体块（代码块）
        non_empty_spans = [s for s in spans if s.text.strip()]
        if non_empty_spans and all(s.is_monospace for s in non_empty_spans):
            return ContentElement(
                element_type=ElementType.CODE_BLOCK,
                bbox=bbox,
                spans=spans,
            )

        # 判断标题：取非空span的主要字号
        dominant_size = self._get_dominant_font_size(non_empty_spans)
        heading_level = self._heading_map.get(round(dominant_size, 1), 0)

        if heading_level > 0 and len(plain_text) < 200:
            return ContentElement(
                element_type=ElementType.HEADING,
                bbox=bbox,
                spans=spans,
                heading_level=heading_level,
            )

        # 判断列表项
        if RE_UNORDERED_LIST.match(plain_text) or RE_ORDERED_LIST.match(plain_text):
            return ContentElement(
                element_type=ElementType.LIST_ITEM,
                bbox=bbox,
                spans=spans,
            )

        # 默认为段落
        return ContentElement(
            element_type=ElementType.PARAGRAPH,
            bbox=bbox,
            spans=spans,
        )

    def _get_dominant_font_size(self, spans: List[TextSpan]) -> float:
        """获取spans中占主导的字号（按字符数加权）。"""
        if not spans:
            return self._body_size
        size_counts: dict = {}
        for s in spans:
            char_count = len(s.text.strip())
            if char_count == 0:
                continue
            rounded = round(s.font_size, 1)
            size_counts[rounded] = size_counts.get(rounded, 0) + char_count
        if not size_counts:
            return self._body_size
        return max(size_counts, key=size_counts.get)  # type: ignore

    # ------------------------------------------------------------------
    # 图片提取
    # ------------------------------------------------------------------

    def _extract_images(
        self, page: fitz.Page, page_idx: int
    ) -> List[ContentElement]:
        """提取页面中的所有图片。"""
        elements: List[ContentElement] = []
        image_list = page.get_images(full=True)

        for img_info in image_list:
            xref = img_info[0]
            try:
                base_image = self._doc.extract_image(xref)  # type: ignore
                if base_image is None:
                    continue

                image_data = base_image.get("image")
                image_ext = base_image.get("ext", "png")

                if image_data is None or len(image_data) < 100:
                    continue  # 跳过极小图（可能是装饰元素）

                # 获取图片在页面上的位置
                img_bbox = self._get_image_bbox(page, xref)

                self._image_counter += 1
                elements.append(ContentElement(
                    element_type=ElementType.IMAGE,
                    bbox=img_bbox,
                    image_data=image_data,
                    image_ext=image_ext,
                    image_index=self._image_counter,
                ))
            except Exception as e:
                logger.debug(f"提取图片 xref={xref} 失败: {e}")

        return elements

    def _get_image_bbox(
        self, page: fitz.Page, xref: int
    ) -> Tuple[float, float, float, float]:
        """尝试获取图片在页面上的显示位置。"""
        try:
            for img_block in page.get_image_info():
                if img_block.get("xref") == xref:
                    bbox = img_block.get("bbox", (0, 0, 0, 0))
                    return tuple(bbox)  # type: ignore
        except Exception:
            pass
        return (0, 0, 0, 0)

    # ------------------------------------------------------------------
    # 表格提取
    # ------------------------------------------------------------------

    def _extract_table(self, table) -> Optional[ContentElement]:
        """将 fitz Table 对象转换为 ContentElement。"""
        try:
            extracted = table.extract()
            if not extracted:
                return None

            rows: List[List[str]] = []
            for row in extracted:
                cells = []
                for cell in row:
                    cell_text = str(cell).strip() if cell is not None else ""
                    cells.append(cell_text)
                rows.append(cells)

            if not rows or all(all(c == "" for c in row) for row in rows):
                return None

            bbox = tuple(table.bbox) if hasattr(table, "bbox") else (0, 0, 0, 0)
            return ContentElement(
                element_type=ElementType.TABLE,
                bbox=bbox,  # type: ignore
                table_rows=rows,
            )
        except Exception as e:
            logger.debug(f"表格提取失败: {e}")
            return None

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------

    @staticmethod
    def _bbox_overlaps_any(
        bbox: Tuple, exclude_list: List[Tuple], threshold: float = 0.5
    ) -> bool:
        """判断 bbox 是否与排除列表中的任意矩形有较大重叠。"""
        if not exclude_list:
            return False

        x0, y0, x1, y1 = bbox
        area = max((x1 - x0) * (y1 - y0), 1)

        for ex in exclude_list:
            ex0, ey0, ex1, ey1 = ex
            # 计算交集
            ix0 = max(x0, ex0)
            iy0 = max(y0, ey0)
            ix1 = min(x1, ex1)
            iy1 = min(y1, ey1)
            if ix0 < ix1 and iy0 < iy1:
                overlap_area = (ix1 - ix0) * (iy1 - iy0)
                if overlap_area / area > threshold:
                    return True
        return False
