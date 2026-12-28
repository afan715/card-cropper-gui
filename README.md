# 身份证自动透视矫正与 Word 排版打印工具

> 不想再在办公桌前反复手动拉框裁剪倾斜的证件照了——所以我写了个本地化桌面工具，把抠图、摆正、裁切到 Word 打印排版打包成一步操作。

基于 **PyQt6 + OpenCV + rembg** 的桌面端工具，用于对倾斜证件照进行 AI 抠图、摆正裁切、批量导出图片及生成标准 Word 打印件。

> 本地处理，不上传云端；使用前请注意证件隐私与合规要求。

## 核心功能
- **AI 抠图摆正**：`rembg`（`u2netp`）抠图 + OpenCV 最小外接矩形旋转摆正与方向校正。
- **交互与预览**：支持拖拽导入、多选、快捷键删除及双栏对比预览。
- **Word 排版导出**：按 `98.44mm × 62.1mm` 居中排版，导出前检测 Word/WPS 文件占用。
- **托盘与自启**：支持托盘驻留（优先 `monolith.ico`，缺省降级矢量图标）及 Windows/macOS 自启配置。

<img width="1172" height="665" alt="身份证正面_2026-12-28" src="https://github.com/user-attachments/assets/8a2749ff-df94-4349-98d0-ada18a9a031c" />

## 文件说明
- `IDCrop.py`：主程序与界面
- `generate_icon.py` / `monolith.ico`：图标脚本与图标文件
- `IDCrop.spec`：PyInstaller 打包配置
- `requirements.txt`：依赖清单

### 方式一：直接下载（推荐，Windows 免配环境）
1. 前往 [Releases 页面](https://github.com/afan715/card-cropper-gui/releases/latest) 下载 `IDCrop-v1.0.0-win64.zip`（约 342 MB，已内置推理运行库）[cite: 22, 23]。
2. 解压后双击 `IDCrop.exe` 即可使用[cite: 22, 23]。
3. 首次运行会自动下载 `u2netp` 轻量模型权重，请保持网络畅通[cite: 1, 22]。

### 方式二：从源码运行（开发者）
```bash
pip install -r requirements.txt
python IDCrop.py


首次运行会自动下载 `u2netp` 模型。打包可选：
```bash
pyinstaller IDCrop.spec
```

首次启动会联网下载 u2netp 模型、可能需要几十秒到几分钟。
导出失败优先关闭 Word/WPS。
