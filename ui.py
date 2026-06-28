from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QSizePolicy
from typing import Optional
from player import CameraPlayer
from config import load_config, get_cameras, get_pages_count

GRID_COLS = 2
GRID_ROWS = 2
CAMERAS_PER_PAGE = GRID_COLS * GRID_ROWS


class CameraWidget(QtWidgets.QWidget):
    def __init__(self, camera_data: dict, parent=None):
        super().__init__(parent)
        self.camera_data = camera_data
        self.player: Optional[CameraPlayer] = None
        self.is_visible = False
        self._setup_ui()

    def _setup_ui(self):
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        self.video_label = QtWidgets.QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet("background-color: #1a1a1a;")
        self.video_label.setScaledContents(True)
        self.video_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.layout.addWidget(self.video_label, 1)

        self.bottom_bar = QtWidgets.QWidget()
        self.bottom_bar.setStyleSheet("background-color: #1a1a1a;")
        self.bottom_bar.setFixedHeight(24)
        bottom_layout = QtWidgets.QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(8, 2, 8, 2)
        bottom_layout.setSpacing(8)

        self.label = QtWidgets.QLabel(self.camera_data.get("name", f"Cam {self.camera_data['id']}"))
        self.label.setStyleSheet("color: #cccccc; background: transparent;")
        bottom_layout.addWidget(self.label)

        bottom_layout.addStretch()

        self.status_label = QtWidgets.QLabel("...")
        self.status_label.setStyleSheet("color: #888888; background: transparent;")
        bottom_layout.addWidget(self.status_label)

        self.layout.addWidget(self.bottom_bar)

    def start_stream(self):
        if self.player is None:
            self.player = CameraPlayer(self.camera_data["url"])
            self.player.state_changed.connect(self._on_state_changed)
            self.player.frame_ready.connect(self._on_frame)
        self.player.play()
        self.is_visible = True
        self.status_label.setText("Conectando...")
        self.video_label.setText("Conectando...")
        self.video_label.setStyleSheet("background-color: #2a2a2a; color: #666666;")

    def stop_stream(self):
        if self.player:
            self.player.stop()
        self.is_visible = False
        self.status_label.setText("Detenido")
        self.video_label.setText("Detenido")
        self.video_label.setPixmap(QPixmap())
        self.video_label.setStyleSheet("background-color: #1a1a1a; color: #666666;")

    def release(self):
        if self.player:
            self.player.release()
            self.player = None

    def _on_state_changed(self, state: int):
        if state == CameraPlayer.PLAYING:
            self.status_label.setText("OK")
        elif state == CameraPlayer.CONNECTING:
            self.status_label.setText("Conectando...")
            self.video_label.setText("Conectando...")
        elif state == CameraPlayer.ERROR:
            self.status_label.setText("ERROR")
            self.video_label.setText("Sin conexión")
            self.video_label.setPixmap(QPixmap())
        elif state == CameraPlayer.DISCONNECTED:
            self.status_label.setText("Desconectado")
            self.video_label.setText("Desconectado")
            self.video_label.setPixmap(QPixmap())

    def _on_frame(self, frame_bgr):
        if not self.is_visible:
            return
        h, w, ch = frame_bgr.shape
        bytes_per_line = ch * w
        qimg = QImage(frame_bgr.data, w, h, bytes_per_line, QImage.Format_BGR888)
        self.video_label.setPixmap(QPixmap.fromImage(qimg))
        self.video_label.setText("")
        self.status_label.setText("OK")


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_page = 0
        self.selected_camera = 0
        self.fullscreen_mode = False
        self.config = load_config()
        self.cameras = get_cameras(self.config)
        self.pages_count = get_pages_count(len(self.cameras), CAMERAS_PER_PAGE)
        self.camera_widgets = []
        self.fullscreen_widget = None
        self._setup_ui()
        self._build_camera_grid()
        self._update_visibility()

    def _setup_ui(self):
        self.setWindowTitle("Dahua Camera Viewer")
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setCursor(Qt.BlankCursor)

        self.central_widget = QtWidgets.QWidget()
        self.setCentralWidget(self.central_widget)
        self.grid_layout = QtWidgets.QGridLayout(self.central_widget)
        self.grid_layout.setSpacing(0)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)

        self.selection_frame = QtWidgets.QFrame(self.central_widget)
        self.selection_frame.setStyleSheet("border: 3px solid #00ff00; background-color: transparent;")
        self.selection_frame.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.selection_frame.show()

        self.status_label = QtWidgets.QLabel(f"Página 1/{self.pages_count}", self.central_widget)
        self.status_label.setAlignment(Qt.AlignLeft)
        self.status_label.setStyleSheet("color: #aaaaaa; background-color: rgba(0,0,0,150); padding: 5px; border-radius: 3px;")
        self.status_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.status_label.resize(200, 30)
        self.status_label.move(10, self.height() - 35)
        self.status_label.show()

    def _build_camera_grid(self):
        for cam in self.cameras:
            widget = CameraWidget(cam)
            self.camera_widgets.append(widget)

    def _get_cameras_for_page(self, page: int):
        start = page * CAMERAS_PER_PAGE
        end = min(start + CAMERAS_PER_PAGE, len(self.camera_widgets))
        return self.camera_widgets[start:end]

    def _clear_grid(self):
        for i in reversed(range(self.grid_layout.count())):
            item = self.grid_layout.itemAt(i)
            if item.widget():
                item.widget().setParent(None)

    def _update_visibility(self):
        current_cameras = self._get_cameras_for_page(self.current_page)
        current_indices = set(self.current_page * CAMERAS_PER_PAGE + i for i in range(len(current_cameras)))

        for i, widget in enumerate(self.camera_widgets):
            if i in current_indices:
                if not widget.is_visible:
                    widget.start_stream()
            else:
                if widget.is_visible:
                    widget.stop_stream()

        self._render_page()

    def _render_page(self):
        self._clear_grid()
        current_cameras = self._get_cameras_for_page(self.current_page)

        for i, widget in enumerate(current_cameras):
            row = i // GRID_COLS
            col = i % GRID_COLS
            self.grid_layout.addWidget(widget, row, col)

        empty_slots = CAMERAS_PER_PAGE - len(current_cameras)
        for i in range(empty_slots):
            placeholder = QtWidgets.QWidget()
            placeholder.setStyleSheet("background-color: #0a0a0a;")
            row = (len(current_cameras) + i) // GRID_COLS
            col = (len(current_cameras) + i) % GRID_COLS
            self.grid_layout.addWidget(placeholder, row, col)

        self._update_selection()
        self._update_status_label()

    def _update_status_label(self):
        self.status_label.setText(f"  Página {self.current_page + 1}/{self.pages_count}  ")

    def _update_selection(self):
        self.selection_frame.hide()
        if self.fullscreen_mode:
            return

        current_cameras = self._get_cameras_for_page(self.current_page)
        if 0 <= self.selected_camera < len(current_cameras):
            widget = current_cameras[self.selected_camera]
            geo = widget.geometry()
            self.selection_frame.setParent(self.central_widget)
            self.selection_frame.setGeometry(geo.x() - 3, geo.y() - 3, geo.width() + 6, geo.height() + 6)
            self.selection_frame.raise_()
            self.selection_frame.show()

    def _move_selection(self, direction: str):
        current_cameras = self._get_cameras_for_page(self.current_page)
        if not current_cameras:
            return

        row = self.selected_camera // GRID_COLS
        col = self.selected_camera % GRID_COLS

        if direction == "up" and row > 0:
            self.selected_camera -= GRID_COLS
        elif direction == "down" and row < GRID_ROWS - 1 and self.selected_camera + GRID_COLS < len(current_cameras):
            self.selected_camera += GRID_COLS
        elif direction == "left" and col > 0:
            self.selected_camera -= 1
        elif direction == "right" and col < GRID_COLS - 1 and self.selected_camera + 1 < len(current_cameras):
            self.selected_camera += 1

        self.selected_camera = max(0, min(self.selected_camera, len(current_cameras) - 1))
        self._update_selection()

    def _go_to_page(self, page: int):
        if 0 <= page < self.pages_count:
            self.current_page = page
            self.selected_camera = 0
            self._update_visibility()

    def _toggle_fullscreen(self):
        if self.fullscreen_mode:
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _enter_fullscreen(self):
        current_cameras = self._get_cameras_for_page(self.current_page)
        if not (0 <= self.selected_camera < len(current_cameras)):
            return

        self.fullscreen_mode = True
        widget = current_cameras[self.selected_camera]

        self._clear_grid()
        self.selection_frame.hide()

        self.fullscreen_widget = widget
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.addWidget(widget, 0, 0, 2, 2)

    def _exit_fullscreen(self):
        self.fullscreen_mode = False
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self._render_page()

    def keyPressEvent(self, event):
        key = event.key()
        modifiers = event.modifiers()

        if modifiers & Qt.ControlModifier and modifiers & Qt.AltModifier and key == Qt.Key_Q:
            self.close()
            return

        if key == Qt.Key_F:
            self._toggle_fullscreen()
            return

        if key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4,
                   Qt.Key_5, Qt.Key_6, Qt.Key_7, Qt.Key_8,
                   Qt.Key_9):
            page = key - Qt.Key_1
            if page < self.pages_count:
                self._go_to_page(page)
            return

        if self.fullscreen_mode:
            if key == Qt.Key_Escape:
                self._exit_fullscreen()
            return

        if key == Qt.Key_Up:
            self._move_selection("up")
        elif key == Qt.Key_Down:
            self._move_selection("down")
        elif key == Qt.Key_Left:
            self._move_selection("left")
        elif key == Qt.Key_Right:
            self._move_selection("right")

    def closeEvent(self, event):
        for widget in self.camera_widgets:
            widget.release()
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fullscreen_mode and self.fullscreen_widget:
            self.fullscreen_widget.setFixedSize(self.size())
        self._update_selection()
        self.status_label.move(10, self.height() - 35)