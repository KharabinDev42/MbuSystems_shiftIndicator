# majlock_overlay.py
# Systray app (Windows, PyQt6) affichant un mini-overlay seulement quand CAPS est ON.
# Menu systray : Opacité, Taille, Clic-traversant, Démarrage auto, Quitter.
# Build exé : PyInstaller --onefile --noconsole (voir plus bas).

import sys, os, ctypes, shutil
from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QSettings
from PyQt6.QtGui import QPainter, QFont, QFontMetrics, QColor, QAction, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget, QMenu, QMessageBox, QSystemTrayIcon

APP_VENDOR = "MBU-Systems"
APP_NAME   = "MajLockOverlay"
VK_CAPITAL = 0x14

def is_caps_on() -> bool:
    # low-order bit à 1 => toggle ON
    return bool(ctypes.windll.user32.GetKeyState(VK_CAPITAL) & 1)

def startup_folder() -> str:
    # %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
    return os.path.join(os.path.expandvars(r"%APPDATA%"),
                        r"Microsoft\Windows\Start Menu\Programs\Startup")

def startup_shortcut_path() -> str:
    return os.path.join(startup_folder(), f"{APP_NAME}.lnk")

def current_executable_path() -> str:
    # Retourne le chemin de l'exécutable si packagé, sinon le .py lancé
    if getattr(sys, 'frozen', False):
        return sys.executable
    return os.path.abspath(sys.argv[0])

def create_tray_icon_pixmap() -> QIcon:
    # Icône générée à la volée (16/24/32 px) — évite d'avoir un fichier .ico
    def make(size):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        # pastille
        p.setBrush(QColor(60, 60, 70))
        p.setPen(QColor(255, 255, 255, 80))
        p.drawEllipse(1, 1, size-2, size-2)
        # lettre "A" (caps)
        f = QFont("Segoe UI", int(size*0.55), QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(240, 240, 240))
        rect = QRect(0, 0, size, size)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "A")
        p.end()
        return pm
    icon = QIcon()
    for s in (16, 24, 32):
        icon.addPixmap(make(s))
    return icon

def create_startup_shortcut():
    """Crée un .lnk dans le dossier Startup via COM IShellLink."""
    import pythoncom
    from win32com.client import Dispatch  # nécessite pywin32
    lnk_path = startup_shortcut_path()
    os.makedirs(startup_folder(), exist_ok=True)

    shell = Dispatch('WScript.Shell')
    shortcut = shell.CreateShortcut(lnk_path)
    shortcut.Targetpath = current_executable_path()
    # Option : relancer sans console (PyInstaller --noconsole s'en charge)
    shortcut.WorkingDirectory = os.path.dirname(current_executable_path())
    shortcut.IconLocation = current_executable_path()
    shortcut.Arguments = ""   # pas d'arguments nécessaires
    shortcut.save()

def remove_startup_shortcut():
    try:
        os.remove(startup_shortcut_path())
    except FileNotFoundError:
        pass

def is_startup_enabled() -> bool:
    return os.path.exists(startup_shortcut_path())

class CapsOverlay(QWidget):
    """La petite carte transparente qui s'affiche seulement quand CAPS est ON."""
    def __init__(self):
        super().__init__()
        self.settings = QSettings(APP_VENDOR, APP_NAME)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.base_width = int(self.settings.value("width", 132))
        self.scale = float(self.settings.value("scale", 1.0))
        self.opacity = float(self.settings.value("opacity", 0.9))
        self.click_through = self.settings.value("clickThrough", "false") == "true"

        self.caps_on = is_caps_on()
        self.drag_pos: QPoint | None = None

        self.font = QFont("Segoe UI", max(10, int(12 * self.scale)), QFont.Weight.DemiBold)
        self.small_font = QFont("Segoe UI", max(8, int(10 * self.scale)))

        self.update_size()
        pos = self.settings.value("pos")
        if pos:
            self.move(pos)
        else:
            screen = QApplication.primaryScreen().availableGeometry()
            self.move(screen.right() - self.width() - 20, screen.bottom() - self.height() - 20)

        self.setWindowOpacity(self.opacity)

        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self.refresh_caps)
        self.timer.start()

        self.apply_click_through(self.click_through)
        self.update_visibility(initial=True)

    # ---------- visibility ----------
    def update_visibility(self, initial=False):
        if self.caps_on:
            if initial:
                self.show()
            elif not self.isVisible():
                self.show()
            self.update()
        else:
            if self.isVisible():
                self.hide()

    def refresh_caps(self):
        new_state = is_caps_on()
        if new_state != self.caps_on:
            self.caps_on = new_state
            self.update_visibility()

    # ---------- settings ----------
    def set_overlay_opacity(self, value: float):
        self.opacity = float(value)
        self.setWindowOpacity(self.opacity)
        self.save_settings()

    def set_scale(self, value: float):
        self.scale = float(value)
        self.font.setPointSizeF(max(10, 12 * self.scale))
        self.small_font.setPointSizeF(max(8, 10 * self.scale))
        self.update_size()
        self.update()
        self.save_settings()

    def toggle_click_through(self):
        self.click_through = not self.click_through
        self.apply_click_through(self.click_through)
        self.save_settings()

    def apply_click_through(self, enable: bool):
        hwnd = int(self.winId())
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        get_wl = ctypes.windll.user32.GetWindowLongW
        set_wl = ctypes.windll.user32.SetWindowLongW
        exstyle = get_wl(hwnd, GWL_EXSTYLE)
        if enable:
            exstyle |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            exstyle = (exstyle | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
        set_wl(hwnd, GWL_EXSTYLE, exstyle)

    def save_settings(self):
        self.settings.setValue("pos", self.pos())
        self.settings.setValue("width", self.base_width)
        self.settings.setValue("scale", self.scale)
        self.settings.setValue("opacity", self.opacity)
        self.settings.setValue("clickThrough", "true" if self.click_through else "false")

    # ---------- drag ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.click_through:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None and not self.click_through:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.drag_pos is not None:
            self.drag_pos = None
            self.save_settings()

    # ---------- paint ----------
    def update_size(self):
        self.setMinimumSize(int(self.base_width * self.scale), int(48 * self.scale))
        self.resize(self.minimumWidth(), self.minimumHeight())

    def paintEvent(self, _):
        if not self.caps_on:
            return
        bg = QColor(18, 18, 20, 140)
        border = QColor(255, 255, 255, 60)
        on_color = QColor(110, 220, 120)
        text_color = QColor(245, 245, 245)

        radius = int(12 * self.scale)
        pad = int(10 * self.scale)

        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)

        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.setBrush(bg)
        painter.setPen(border)
        painter.drawRoundedRect(rect, radius, radius)

        pill_h = int(16 * self.scale)
        pill_w = int(16 * self.scale)
        pill_rect = QRect(rect.left() + pad, rect.center().y() - pill_h // 2, pill_w, pill_h)
        painter.setBrush(on_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(pill_rect)

        painter.setPen(text_color)
        painter.setFont(self.font)
        label = "CAPS"
        fm = QFontMetrics(self.font)
        label_w = fm.horizontalAdvance(label)
        painter.drawText(
            QRect(pill_rect.right() + pad, rect.top(), rect.width(), rect.height() // 2),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )

        painter.setFont(self.small_font)
        painter.drawText(
            QRect(pill_rect.right() + pad + label_w + int(10 * self.scale), rect.top(), rect.width(), rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "ON",
        )

class TrayApp:
    """Gestion de l’icône systray + menu + overlay."""
    def __init__(self):
        self.tray = QSystemTrayIcon(create_tray_icon_pixmap())
        self.tray.setToolTip("MajLock Overlay — Caps ON overlay")
        self.overlay = CapsOverlay()

        menu = QMenu()

        # Sous-menus
        opacity_menu = QMenu("Opacité")
        for val in [0.5, 0.7, 0.85, 0.9, 1.0]:
            a = QAction(f"{int(val*100)}%", opacity_menu)
            a.setCheckable(True)
            a.setChecked(abs(self.overlay.opacity - val) < 0.01)
            a.triggered.connect(lambda _, v=val: self.set_opacity(v))
            opacity_menu.addAction(a)

        size_menu = QMenu("Taille")
        for label, sc in [("Petit", 0.9), ("Normal", 1.0), ("Grand", 1.2), ("Très grand", 1.4)]:
            a = QAction(label, size_menu)
            a.setCheckable(True)
            a.setChecked(abs(self.overlay.scale - sc) < 0.01)
            a.triggered.connect(lambda _, v=sc: self.set_scale(v))
            size_menu.addAction(a)

        # Clic-traversant
        self.act_click_through = QAction("Activer le mode clic-traversant", menu)
        self.act_click_through.setCheckable(True)
        self.act_click_through.setChecked(self.overlay.click_through)
        self.act_click_through.triggered.connect(self.toggle_click_through)

        # Démarrage auto
        self.act_autostart = QAction("Lancer au démarrage", menu)
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(is_startup_enabled())
        self.act_autostart.triggered.connect(self.toggle_autostart)

        about = QAction("À propos", menu)
        about.triggered.connect(self.show_about)

        quit_act = QAction("Quitter", menu)
        quit_act.triggered.connect(self.quit)

        # Assembler le menu
        menu.addMenu(opacity_menu)
        menu.addMenu(size_menu)
        menu.addAction(self.act_click_through)
        menu.addAction(self.act_autostart)
        menu.addSeparator()
        menu.addAction(about)
        menu.addSeparator()
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.show()

    # ---- actions ----
    def set_opacity(self, v: float):
        self.overlay.set_overlay_opacity(v)
        # rafraîchir checks
        for a in self.tray.contextMenu().actions()[0].menu().actions():
            a.setChecked(a.text() == f"{int(v*100)}%")

    def set_scale(self, v: float):
        self.overlay.set_scale(v)
        for a in self.tray.contextMenu().actions()[1].menu().actions():
            # labels: Petit/Normal/Grand/Très grand (on ne recalcule pas ici)
            pass

    def toggle_click_through(self, checked: bool):
        self.overlay.toggle_click_through()

    def toggle_autostart(self, checked: bool):
        try:
            # Option 1 : via pywin32 (préféré)
            if checked:
                try:
                    import win32com, pythoncom  # noqa: F401
                    create_startup_shortcut()
                except Exception:
                    # Option 2 fallback : copier un .bat minimal dans Startup
                    # (fonctionne même sans pywin32)
                    bat_path = os.path.join(startup_folder(), f"{APP_NAME}.bat")
                    with open(bat_path, "w", encoding="utf-8") as f:
                        f.write(f'start "" "{current_executable_path()}"\n')
                self.tray.showMessage(APP_NAME, "Démarrage automatique activé.", QSystemTrayIcon.MessageIcon.Information, 2500)
            else:
                remove_startup_shortcut()
                # nettoyer éventuel .bat fallback
                bat_path = os.path.join(startup_folder(), f"{APP_NAME}.bat")
                try:
                    os.remove(bat_path)
                except FileNotFoundError:
                    pass
                self.tray.showMessage(APP_NAME, "Démarrage automatique désactivé.", QSystemTrayIcon.MessageIcon.Information, 2500)
        except Exception as e:
            self.act_autostart.setChecked(is_startup_enabled())
            self.tray.showMessage(APP_NAME, f"Erreur démarrage auto : {e}", QSystemTrayIcon.MessageIcon.Critical, 4000)

    def show_about(self):
        QMessageBox.information(
            None,
            "À propos",
            "MajLock Overlay (systray)\n"
            "- Affiche un mini-overlay seulement quand Caps Lock est ON\n"
            "- Clic droit sur l’icône systray pour les options\n"
            "- Démarrage auto configurable\n"
            "MBU Systems — PyQt6",
        )

    def quit(self):
        self.overlay.save_settings()
        QApplication.instance().quit()

def main():
    if sys.platform != "win32":
        print("Warning: Windows only.")
    app = QApplication(sys.argv)
    app.setApplicationDisplayName(APP_NAME)
    QApplication.setQuitOnLastWindowClosed(False)

    # Icône d'application globale (évite icône générique dans ALT+TAB)
    app.setWindowIcon(create_tray_icon_pixmap())

    trayapp = TrayApp()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
