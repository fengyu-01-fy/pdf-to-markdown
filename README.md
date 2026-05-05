# PDF2Markdown

<p align="center">
  <strong>将 PDF 文件精准转换为结构化 Markdown 文档的 Windows 桌面工具</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.9%2B-blue" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Windows-green" alt="Platform">
  <img src="https://img.shields.io/badge/GUI-PySide6-orange" alt="GUI">
  <img src="https://img.shields.io/badge/License-MIT-yellow" alt="License">
</p>

---

## 功能特性

| 功能 | 说明 |
|------|------|
| **标题层级识别** | 基于全文字号分布智能推断 H1-H6 |
| **文字格式保留** | 精准检测粗体、斜体、等宽字体 |
| **图片提取** | 自动导出内嵌图片，支持 PNG / JPG / WebP |
| **表格转换** | PDF 表格 → 标准 Markdown 表格 |
| **列表检测** | 有序列表、无序列表自动识别 |
| **代码块检测** | 等宽字体区域自动标记为代码块 |
| **批量转换** | 一次处理多个 PDF 文件 |
| **拖拽支持** | 直接拖拽 PDF 文件到窗口 |
| **实时预览** | 转换完成即时显示 Markdown |

## 快速开始

### 环境要求

- **Python** 3.9+
- **操作系统** Windows 10 / 11

### 安装

```bash
# 克隆仓库
git clone https://github.com/fengyu-01-fy/PDF2Markdown.git
cd PDF2Markdown

# 安装依赖
pip install -r requirements.txt
```

### 运行

```bash
python main.py
```

### 打包为 exe

```bash
python build.py
```

生成的可执行文件位于 `dist/PDF2Markdown.exe`，可直接分发使用，无需 Python 环境。

## 使用方法

1. 启动程序
2. 通过 **「添加文件」** 按钮或 **拖拽** 添加 PDF 文件
3. （可选）设置输出目录、图片格式等参数
4. 点击 **「开始转换」**
5. 转换完成后右侧面板显示 Markdown 预览，可 **复制到剪贴板** 或 **打开输出目录**

## 项目结构

```
PDF2Markdown/
├── main.py              # 程序入口
├── build.py             # PyInstaller 打包脚本
├── requirements.txt     # Python 依赖
├── core/                # 核心逻辑
│   ├── pdf_parser.py    # PDF 解析引擎
│   ├── md_converter.py  # Markdown 生成器
│   └── image_handler.py # 图片提取与保存
├── gui/                 # 图形界面
│   ├── main_window.py   # PySide6 主窗口
│   └── worker.py        # 后台工作线程
└── utils/               # 工具模块
    └── logger.py        # 日志系统
```

## 技术栈

- **[PyMuPDF](https://pymupdf.readthedocs.io/)** — PDF 解析、文字提取、图片导出、表格检测
- **[PySide6](https://doc.qt.io/qtforpython-6/)** — Qt6 官方 Python 绑定，构建原生 GUI
- **[Pillow](https://pillow.readthedocs.io/)** — 图片格式转换与优化
- **[PyInstaller](https://pyinstaller.org/)** — 打包为独立 exe

## 工作原理

1. **字号分析（第一遍扫描）** — 统计全文所有 span 的字号与字符数，确定正文字号
2. **标题推断** — 大于正文字号的字号按从大到小映射为 H1 → H6
3. **格式检测** — 通过 fitz span flags 位运算检测粗体(bit4)、斜体(bit1)、等宽(bit3)
4. **表格优先** — 先检测表格区域，文字提取时排除重叠区域避免重复
5. **元素排序** — 所有元素按页面垂直位置排序，保证阅读顺序

## License

[MIT](LICENSE)
