"""
图片处理模块 - 负责图片的保存、格式转换和优化。
"""
from __future__ import annotations

import os
from typing import Optional, Tuple

from utils.logger import get_logger

logger = get_logger("pdf2md.image")


class ImageHandler:
    """
    管理PDF提取图片的保存。

    Args:
        output_dir: 图片保存的根目录
        image_subdir: 图片子目录名称（相对于output_dir）
        image_format: 目标图片格式 (png / jpg / webp)
        min_size: 最小图片字节数（低于此值的图片将被跳过）
    """

    SUPPORTED_FORMATS = {"png", "jpg", "jpeg", "webp", "bmp", "tiff"}

    def __init__(
        self,
        output_dir: str,
        image_subdir: str = "images",
        image_format: str = "png",
        min_size: int = 500,
    ):
        self.output_dir = output_dir
        self.image_subdir = image_subdir
        self.image_format = image_format.lower()
        self.min_size = min_size

        if self.image_format == "jpg":
            self.image_format = "jpeg"

        self._image_dir = os.path.join(output_dir, image_subdir)
        self._ensure_dir()

    def _ensure_dir(self) -> None:
        """确保图片目录存在。"""
        try:
            os.makedirs(self._image_dir, exist_ok=True)
        except OSError as e:
            logger.error(f"无法创建图片目录 {self._image_dir}: {e}")
            raise

    def save_image(
        self,
        image_data: bytes,
        image_index: int,
        original_ext: str = "png",
        base_name: str = "image",
    ) -> Optional[Tuple[str, str]]:
        """
        保存图片到磁盘。

        Args:
            image_data: 图片原始字节数据
            image_index: 图片序号
            original_ext: 原始格式扩展名
            base_name: 文件基础名称

        Returns:
            (相对路径, 绝对路径) 或 None（如果保存失败或图片太小）
        """
        if len(image_data) < self.min_size:
            logger.debug(f"图片 {image_index} 太小 ({len(image_data)} bytes)，已跳过")
            return None

        # 决定保存格式
        save_ext = self._determine_save_ext(original_ext)
        filename = f"{base_name}_{image_index:04d}.{save_ext}"
        abs_path = os.path.join(self._image_dir, filename)
        rel_path = os.path.join(self.image_subdir, filename).replace("\\", "/")

        try:
            if self._need_convert(original_ext, save_ext):
                self._convert_and_save(image_data, abs_path, save_ext)
            else:
                with open(abs_path, "wb") as f:
                    f.write(image_data)

            logger.debug(f"图片已保存: {rel_path}")
            return (rel_path, abs_path)

        except Exception as e:
            logger.warning(f"保存图片 {filename} 失败: {e}")
            # 回退：直接按原格式保存
            try:
                fallback_filename = f"{base_name}_{image_index:04d}.{original_ext}"
                fallback_abs = os.path.join(self._image_dir, fallback_filename)
                fallback_rel = os.path.join(self.image_subdir, fallback_filename).replace("\\", "/")
                with open(fallback_abs, "wb") as f:
                    f.write(image_data)
                return (fallback_rel, fallback_abs)
            except Exception as e2:
                logger.error(f"图片保存彻底失败: {e2}")
                return None

    def _determine_save_ext(self, original_ext: str) -> str:
        """确定最终保存的扩展名。"""
        original = original_ext.lower().strip(".")
        target = self.image_format

        # 如果目标格式不支持，用原格式
        if target not in self.SUPPORTED_FORMATS:
            return original if original in self.SUPPORTED_FORMATS else "png"

        return target

    @staticmethod
    def _need_convert(original_ext: str, target_ext: str) -> bool:
        """判断是否需要格式转换。"""
        orig = original_ext.lower().strip(".")
        if orig == "jpg":
            orig = "jpeg"
        return orig != target_ext

    @staticmethod
    def _convert_and_save(image_data: bytes, output_path: str, target_ext: str) -> None:
        """使用Pillow进行格式转换并保存。"""
        try:
            from PIL import Image
            import io

            img = Image.open(io.BytesIO(image_data))

            # RGBA 图片转 JPEG 需要先转 RGB
            if target_ext == "jpeg" and img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            save_kwargs = {}
            if target_ext == "jpeg":
                save_kwargs["quality"] = 90
            elif target_ext == "webp":
                save_kwargs["quality"] = 85
            elif target_ext == "png":
                save_kwargs["optimize"] = True

            img.save(output_path, format=target_ext.upper(), **save_kwargs)

        except ImportError:
            # Pillow未安装，直接写入原始数据
            with open(output_path, "wb") as f:
                f.write(image_data)
        except Exception:
            # 转换失败，写入原始数据
            with open(output_path, "wb") as f:
                f.write(image_data)

    @property
    def image_dir(self) -> str:
        return self._image_dir
