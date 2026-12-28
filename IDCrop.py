import sys
import os

# --- 拦截修复 PyInstaller 丢失 pymatting 元数据的问题 ---
import importlib.metadata
_orig_version = importlib.metadata.version

def _safe_version(package_name):
    try:
        return _orig_version(package_name)
    except importlib.metadata.PackageNotFoundError:
        if package_name == "pymatting":
            return "1.1.8"
        raise

importlib.metadata.version = _safe_version
# ---------------------------------------------------

import cv2
import numpy as np
from PIL import Image
from rembg import remove, new_session

# --- Word 导出依赖 ---
import docx
from docx.shared import Mm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

# --- PyQt6 界面库导入 ---
from PyQt6.QtCore import Qt, pyqtSignal, QSettings
from PyQt6.QtGui import (
    QImage, QPixmap, QAction, QIcon, QPainter, QColor,
    QPen, QBrush, QPainterPath, QLinearGradient
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QListWidget, QListWidgetItem,
    QSplitter, QCheckBox, QSystemTrayIcon, QMenu, QMessageBox,
    QAbstractItemView
)

# --- 初始化 AI 抠图引擎 Session ---
rembg_session = new_session("u2netp")

def get_resource_path(relative_path):
    """ 获取资源文件的绝对路径，兼容脚本直接运行与 PyInstaller 打包环境 """
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)

def order_points(pts):
    """ 对 4 个顶点进行排序：左上、右上、右下、左下 """
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def process_id_card(image_path):
    """ 基于 RemBG AI 引擎的卡片抠图与摆正算法 """
    img_bgr = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img_bgr is None:
        return None

    h_img, w_img = img_bgr.shape[:2]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(img_rgb)
    
    rgba_pil = remove(pil_img, session=rembg_session)
    rgba_np = np.array(rgba_pil)

    alpha = rgba_np[:, :, 3]
    _, mask = cv2.threshold(alpha, 10, 255, cv2.THRESH_BINARY)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img_bgr

    c = max(contours, key=cv2.contourArea)
    rect = cv2.minAreaRect(c)
    (cx, cy), (rw, rh), angle = rect

    if rw < rh:
        angle += 90

    if angle > 45:
        angle -= 90
    elif angle < -45:
        angle += 90

    alpha_factor = (alpha.astype(float) / 255.0)[:, :, np.newaxis]
    white_bg = np.full_like(img_bgr, 255, dtype=np.uint8)
    segmented_bgr = (img_bgr * alpha_factor + white_bg * (1.0 - alpha_factor)).astype(np.uint8)

    M_rot = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    rotated_img = cv2.warpAffine(segmented_bgr, M_rot, (w_img, h_img), borderValue=(255, 255, 255))
    rotated_mask = cv2.warpAffine(mask, M_rot, (w_img, h_img), borderValue=0)

    rot_cnts, _ = cv2.findContours(rotated_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    warped = None
    if rot_cnts:
        c_rot = max(rot_cnts, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(c_rot)

        margin = 2
        x1 = max(0, x + margin)
        y1 = max(0, y + margin)
        x2 = min(w_img, x + w - margin)
        y2 = min(h_img, y + h - margin)

        if x2 > x1 and y2 > y1:
            warped = rotated_img[y1:y2, x1:x2]

    if warped is None:
        warped = rotated_img

    vh, vw = warped.shape[:2]
    if vh > vw:
        warped = cv2.rotate(warped, cv2.ROTATE_90_COUNTERCLOCKWISE)

    return warped

def cv_to_qpixmap(cv_img):
    rgb_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb_img.shape
    bytes_per_line = ch * w
    q_img = QImage(rgb_img.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(q_img)


class DropArea(QLabel):
    files_dropped = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.setText("拖拽身份证照片/文件夹到这里\n或点击上方“选择图片/文件夹”按钮")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                border: 2px dashed #888888;
                border-radius: 10px;
                padding: 20px;
                font-size: 14px;
                color: #555555;
                background-color: rgba(0, 0, 0, 0.02);
            }
            QLabel:hover {
                border-color: #007ACC;
                background-color: rgba(0, 122, 204, 0.05);
            }
        """)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        valid_paths = []
        for p in paths:
            if os.path.isdir(p):
                for root, _, files in os.walk(p):
                    for f in files:
                        if f.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp')):
                            valid_paths.append(os.path.join(root, f))
            elif p.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp')):
                valid_paths.append(p)
        if valid_paths:
            self.files_dropped.emit(valid_paths)


class IDCardClipperApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("身份证自动透视矫正与打印排版工具")
        self.resize(1180, 640)
        self.settings = QSettings("IDCardClipper", "AutoStart")

        self.file_list = []
        self.processed_results = {}

        self.init_ui()
        self.init_tray()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)

        # 顶部操作栏
        top_bar = QHBoxLayout()
        self.btn_select = QPushButton("选择图片/文件夹")
        self.btn_select.clicked.connect(self.select_files)
        self.btn_select.setStyleSheet("background-color: #fd7e14; color: white; font-weight: bold; padding: 6px 12px;")
        
        self.btn_export_selected = QPushButton("导出选中图片")
        self.btn_export_selected.clicked.connect(self.process_selected_and_save)
        self.btn_export_selected.setStyleSheet("background-color: #28a745; color: white; font-weight: bold; padding: 6px 12px;")

        self.btn_export_word = QPushButton("选中直接生成 Word 打印件")
        self.btn_export_word.clicked.connect(self.export_selected_to_word)
        self.btn_export_word.setStyleSheet("background-color: #6f42c1; color: white; font-weight: bold; padding: 6px 12px;")

        self.btn_delete_selected = QPushButton("删除选中")
        self.btn_delete_selected.clicked.connect(self.delete_selected_items)
        self.btn_delete_selected.setStyleSheet("background-color: #dc3545; color: white; font-weight: bold; padding: 6px 12px;")

        self.btn_process = QPushButton("批量导出全部图片")
        self.btn_process.clicked.connect(self.process_all_and_save)
        self.btn_process.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 6px 12px;")

        self.chk_autostart = QCheckBox("开机自启")
        self.chk_autostart.setChecked(self.settings.value("autostart", False, type=bool))
        self.chk_autostart.stateChanged.connect(self.toggle_autostart)

        top_bar.addWidget(self.btn_select)
        top_bar.addWidget(self.btn_export_selected)
        top_bar.addWidget(self.btn_export_word)
        top_bar.addWidget(self.btn_delete_selected)
        top_bar.addWidget(self.btn_process)
        top_bar.addStretch()
        top_bar.addWidget(self.chk_autostart)
        main_layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        self.drop_area = DropArea()
        self.drop_area.files_dropped.connect(self.add_files)
        
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.itemClicked.connect(self.preview_selected_item)

        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self.show_list_context_menu)
        self.list_widget.keyPressEvent = self.list_key_press_event

        left_layout.addWidget(self.drop_area, stretch=1)
        left_layout.addWidget(self.list_widget, stretch=2)

        right_panel = QWidget()
        right_layout = QHBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.lbl_orig_preview = QLabel("倾斜原图预览")
        self.lbl_orig_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_orig_preview.setStyleSheet("border: 1px solid #ccc; background: #f9f9f9;")

        self.lbl_crop_preview = QLabel("透视拉直矫正后")
        self.lbl_crop_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_crop_preview.setStyleSheet("border: 2px solid #007ACC; background: #f0f0f0;")

        right_layout.addWidget(self.lbl_orig_preview)
        right_layout.addWidget(self.lbl_crop_preview)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([360, 640])

        main_layout.addWidget(splitter)

    def init_tray(self):
        self.tray_icon = QSystemTrayIcon(self)

        # 优先读取本地生成好的 monolith.ico 图标文件
        ico_path = get_resource_path("monolith.ico")
        if os.path.exists(ico_path):
            monolith_icon = QIcon(ico_path)
        else:
            # 降级备用：动态绘制矢量图标
            pixmap = QPixmap(64, 64)
            pixmap.fill(Qt.GlobalColor.transparent)
            
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            monolith_path = QPainterPath()
            monolith_path.addRoundedRect(18, 8, 28, 48, 3, 3)
            
            gradient = QLinearGradient(18, 8, 46, 56)
            gradient.setColorAt(0.0, QColor(65, 65, 65))
            gradient.setColorAt(0.5, QColor(30, 30, 30))
            gradient.setColorAt(1.0, QColor(8, 8, 8))
            
            painter.setBrush(QBrush(gradient))
            painter.setPen(QPen(QColor(110, 110, 110), 1.2))
            painter.drawPath(monolith_path)
            painter.end()

            monolith_icon = QIcon(pixmap)

        self.tray_icon.setIcon(monolith_icon)
        self.setWindowIcon(monolith_icon)

        # 菜单初始化
        tray_menu = QMenu()
        show_action = QAction("显示主界面", self)
        show_action.triggered.connect(self.show_normal_and_active)
        quit_action = QAction("退出程序", self)
        quit_action.triggered.connect(QApplication.instance().quit)

        tray_menu.addAction(show_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_icon_activated)
        self.tray_icon.show()

    def on_tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_normal_and_active()

    def show_normal_and_active(self):
        self.showNormal()
        self.activateWindow()

    def closeEvent(self, event):
        if self.tray_icon.isVisible():
            self.hide()
            self.tray_icon.showMessage(
                "身份证裁剪工具",
                "程序已最小化至系统托盘，双击或右键托盘图标可重新打开。",
                QSystemTrayIcon.MessageIcon.Information,
                2000
            )
            event.ignore()

    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择身份证照片", "", "图片文件 (*.jpg *.jpeg *.png *.bmp)"
        )
        if files:
            self.add_files(files)

    def add_files(self, paths):
        for path in paths:
            if path not in self.file_list:
                self.file_list.append(path)
                item = QListWidgetItem(os.path.basename(path))
                item.setData(Qt.ItemDataRole.UserRole, path)
                self.list_widget.addItem(item)
        if self.file_list and not self.lbl_orig_preview.pixmap():
            self.list_widget.setCurrentRow(0)
            self.preview_selected_item(self.list_widget.item(0))

    def preview_selected_item(self, item):
        file_path = item.data(Qt.ItemDataRole.UserRole)
        if not file_path or not os.path.exists(file_path):
            return

        orig_img = cv2.imdecode(np.fromfile(file_path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if orig_img is not None:
            pix = cv_to_qpixmap(orig_img).scaled(
                self.lbl_orig_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.lbl_orig_preview.setPixmap(pix)

        if file_path in self.processed_results:
            crop_img = self.processed_results[file_path]
        else:
            crop_img = process_id_card(file_path)
            if crop_img is not None:
                self.processed_results[file_path] = crop_img

        if crop_img is not None:
            crop_pix = cv_to_qpixmap(crop_img).scaled(
                self.lbl_crop_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.lbl_crop_preview.setPixmap(crop_pix)

    def delete_selected_items(self):
        selected_items = self.list_widget.selectedItems()
        if not selected_items:
            return

        for item in selected_items:
            path = item.data(Qt.ItemDataRole.UserRole)
            if path in self.file_list:
                self.file_list.remove(path)
            if path in self.processed_results:
                del self.processed_results[path]
            self.list_widget.takeItem(self.list_widget.row(item))

        if self.list_widget.count() > 0:
            next_item = self.list_widget.currentItem() or self.list_widget.item(0)
            self.preview_selected_item(next_item)
        else:
            self.lbl_orig_preview.clear()
            self.lbl_orig_preview.setText("倾斜原图预览")
            self.lbl_crop_preview.clear()
            self.lbl_crop_preview.setText("透视拉直矫正后")

    def show_list_context_menu(self, pos):
        item = self.list_widget.itemAt(pos)
        if item:
            menu = QMenu(self)
            delete_action = QAction("删除选中照片", self)
            delete_action.triggered.connect(self.delete_selected_items)
            menu.addAction(delete_action)
            menu.exec(self.list_widget.mapToGlobal(pos))

    def list_key_press_event(self, event):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected_items()
        else:
            QListWidget.keyPressEvent(self.list_widget, event)

    def _save_images_by_paths(self, target_paths, save_dir):
        success_count = 0
        for path in target_paths:
            if path in self.processed_results:
                crop_img = self.processed_results[path]
            else:
                crop_img = process_id_card(path)

            if crop_img is not None:
                file_name = "crop_" + os.path.basename(path)
                save_path = os.path.join(save_dir, file_name)
                is_success, buf = cv2.imencode(os.path.splitext(file_name)[1], crop_img)
                if is_success:
                    with open(save_path, 'wb') as f:
                        f.write(buf)
                    success_count += 1
        return success_count

    def process_selected_and_save(self):
        selected_items = self.list_widget.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "提示", "请在左侧列表中选择要导出的照片！")
            return

        save_dir = QFileDialog.getExistingDirectory(self, "选择保存的目标文件夹")
        if not save_dir:
            return

        target_paths = [item.data(Qt.ItemDataRole.UserRole) for item in selected_items]
        success_count = self._save_images_by_paths(target_paths, save_dir)
        QMessageBox.information(self, "完成", f"已成功导出 {success_count} 张选中的照片！")

    def export_selected_to_word(self):
        selected_items = self.list_widget.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "提示", "请先在列表中选中需要打印的身份证照片！")
            return

        save_docx_path, _ = QFileDialog.getSaveFileName(
            self, "保存 Word 打印件", "身份证复印件打印版.docx", "Word 文档 (*.docx)"
        )
        if not save_docx_path:
            return

        if os.path.exists(save_docx_path):
            try:
                with open(save_docx_path, 'a+b'):
                    pass
            except PermissionError:
                QMessageBox.critical(
                    self, 
                    "文件被占用", 
                    f"无法覆盖保存！\n\n目标文件【{os.path.basename(save_docx_path)}】正被 Word 或 WPS 打开。\n请先关闭该文档后再重试，或保存为其他文件名。"
                )
                return

        doc = docx.Document()
        
        sections = doc.sections
        for section in sections:
            section.top_margin = Mm(20)
            section.bottom_margin = Mm(20)
            section.left_margin = Mm(25)
            section.right_margin = Mm(25)

        temp_dir = os.path.join(os.environ.get("TEMP", "."), "idcard_temp")
        os.makedirs(temp_dir, exist_ok=True)

        selected_paths = [item.data(Qt.ItemDataRole.UserRole) for item in selected_items]
        
        for idx, path in enumerate(selected_paths):
            if path in self.processed_results:
                crop_img = self.processed_results[path]
            else:
                crop_img = process_id_card(path)

            if crop_img is not None:
                temp_img_path = os.path.join(temp_dir, f"temp_{idx}.jpg")
                is_success, buf = cv2.imencode('.jpg', crop_img)
                if is_success:
                    with open(temp_img_path, 'wb') as f:
                        f.write(buf)

                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p.paragraph_format.space_after = Pt(160)
                    
                    run = p.add_run()
                    run.add_picture(temp_img_path, width=Mm(98.44), height=Mm(62.1))

        try:
            doc.save(save_docx_path)
            QMessageBox.information(self, "成功", "已成功保存 Word 打印件！")
        except PermissionError:
            QMessageBox.critical(
                self, 
                "保存失败", 
                "文件写入失败，目标文件正被其他程序占用，请关闭 Word/WPS 后重试！"
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存 Word 时发生未知错误：\n{str(e)}")

    def process_all_and_save(self):
        if not self.file_list:
            QMessageBox.warning(self, "提示", "请先拖入或选择照片！")
            return

        save_dir = QFileDialog.getExistingDirectory(self, "选择保存的目标文件夹")
        if not save_dir:
            return

        success_count = self._save_images_by_paths(self.file_list, save_dir)
        QMessageBox.information(self, "完成", f"已成功拉直并导出全部 {success_count} 张照片！")

    def toggle_autostart(self, state):
        is_checked = (state == Qt.CheckState.Checked.value)
        self.settings.setValue("autostart", is_checked)
        app_path = os.path.abspath(sys.argv[0])

        if sys.platform == "win32":
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
                if is_checked:
                    winreg.SetValueEx(key, "IDCraperApp", 0, winreg.REG_SZ, f'"{sys.executable}" "{app_path}"')
                else:
                    try:
                        winreg.DeleteValue(key, "IDCraperApp")
                    except FileNotFoundError:
                        pass
                winreg.CloseKey(key)
            except Exception as e:
                print(f"开机自启设置失败: {e}")

        elif sys.platform == "darwin":
            plist_path = os.path.expanduser("~/Library/LaunchAgents/com.idcard.clipper.plist")
            if is_checked:
                plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.plist">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.idcard.clipper</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>{app_path}</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>"""
                with open(plist_path, "w") as f:
                    f.write(plist_content)
            else:
                if os.path.exists(plist_path):
                    os.remove(plist_path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    window = IDCardClipperApp()
    window.show()

    sys.exit(app.exec())