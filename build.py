"""
构建脚本 - 使用PyInstaller将项目打包为Windows exe可执行文件。

使用方式:
    python build.py
"""
import os
import subprocess
import sys


def build() -> None:
    project_root = os.path.dirname(os.path.abspath(__file__))
    main_script = os.path.join(project_root, "main.py")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "PDF2Markdown",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        # 添加数据文件（如果有图标等资源）
        # "--icon", os.path.join(project_root, "resources", "icon.ico"),
        # 隐含导入
        "--hidden-import", "PySide6.QtCore",
        "--hidden-import", "PySide6.QtGui",
        "--hidden-import", "PySide6.QtWidgets",
        "--hidden-import", "PIL",
        # 输出目录
        "--distpath", os.path.join(project_root, "dist"),
        "--workpath", os.path.join(project_root, "build"),
        "--specpath", project_root,
        main_script,
    ]

    print("=" * 60)
    print("开始构建 PDF2Markdown.exe ...")
    print("=" * 60)
    print(f"命令: {' '.join(cmd)}\n")

    result = subprocess.run(cmd, cwd=project_root)

    if result.returncode == 0:
        exe_path = os.path.join(project_root, "dist", "PDF2Markdown.exe")
        print("\n" + "=" * 60)
        print(f"构建成功! 可执行文件位于: {exe_path}")
        print("=" * 60)
    else:
        print("\n构建失败，请检查错误信息。")
        sys.exit(1)


if __name__ == "__main__":
    build()
