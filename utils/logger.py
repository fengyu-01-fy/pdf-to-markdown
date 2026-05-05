"""
日志工具模块 - 提供统一的日志记录功能
"""
import logging
import os
import sys
from datetime import datetime
from typing import Optional


_logger_initialized = False


def setup_logger(
    name: str = "pdf2md",
    log_dir: Optional[str] = None,
    level: int = logging.INFO,
    console_output: bool = True,
) -> logging.Logger:
    """
    初始化并返回一个配置好的Logger实例。

    Args:
        name: 日志器名称
        log_dir: 日志文件存放目录，None则不写文件
        level: 日志级别
        console_output: 是否输出到控制台

    Returns:
        配置好的Logger实例
    """
    global _logger_initialized

    logger = logging.getLogger(name)

    if _logger_initialized:
        return logger

    logger.setLevel(level)
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    if log_dir is not None:
        try:
            os.makedirs(log_dir, exist_ok=True)
            log_filename = datetime.now().strftime("pdf2md_%Y%m%d_%H%M%S.log")
            log_path = os.path.join(log_dir, log_filename)
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError as e:
            logger.warning(f"无法创建日志文件: {e}")

    _logger_initialized = True
    return logger


def get_logger(name: str = "pdf2md") -> logging.Logger:
    """获取已配置的Logger实例（若未初始化则使用默认配置）。"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        setup_logger(name)
    return logger
