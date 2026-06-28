import av
import threading
import time
from typing import Optional
from PyQt5.QtCore import QObject, QThread, pyqtSignal, QMutex, QMutexLocker


class CameraPlayer(QObject):
    PLAYING = 0
    CONNECTING = 1
    ERROR = 2
    DISCONNECTED = 3

    state_changed = pyqtSignal(int)
    frame_ready = pyqtSignal(object)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self.state = self.DISCONNECTED
        self._thread: Optional[CameraStreamThread] = None
        self.retry_delay = 3.0
        self.max_retry_delay = 30.0

    def play(self):
        if self.state == self.PLAYING or (self._thread and self._thread.isRunning()):
            return
        self.state = self.CONNECTING
        self.state_changed.emit(self.state)
        self._thread = CameraStreamThread(self.url, self)
        self._thread.state_changed.connect(self._on_thread_state)
        self._thread.frame_ready.connect(self._on_frame)
        self._thread.start()

    def stop(self):
        if self._thread:
            self._thread.stop()
            self._thread.wait(2000)
            self._thread = None
        self.state = self.DISCONNECTED
        self.state_changed.emit(self.state)

    def release(self):
        self.stop()

    def get_state(self):
        return self.state

    def set_window(self, win_id: int):
        pass

    def _on_thread_state(self, state: int):
        self.state = state
        self.state_changed.emit(state)

    def _on_frame(self, frame_bgr):
        self.frame_ready.emit(frame_bgr)


class CameraStreamThread(QThread):
    state_changed = pyqtSignal(int)
    frame_ready = pyqtSignal(object)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self._stop = False
        self._container = None

    def stop(self):
        self._stop = True

    def run(self):
        retry_delay = 3.0
        max_delay = 30.0
        while not self._stop:
            try:
                self.state_changed.emit(CameraPlayer.CONNECTING)
                options = {
                    "rtsp_transport": "tcp",
                    "max_delay": "500000",
                    "stimeout": "5000000",
                }
                self._container = av.open(self.url, options=options)
                self.state_changed.emit(CameraPlayer.PLAYING)
                retry_delay = 3.0

                stream = self._container.streams.video[0]
                stream.thread_type = "AUTO"

                for packet in self._container.demux(stream):
                    if self._stop:
                        break
                    for frame in packet.decode():
                        if self._stop:
                            break
                        img = frame.to_ndarray(format="bgr24")
                        self.frame_ready.emit(img)
                        break

                self._container.close()
                self._container = None

                if self._stop:
                    break

                self.state_changed.emit(CameraPlayer.DISCONNECTED)
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 1.5, max_delay)

            except Exception:
                self.state_changed.emit(CameraPlayer.ERROR)
                if self._container:
                    try:
                        self._container.close()
                    except Exception:
                        pass
                    self._container = None
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 1.5, max_delay)

        if self._container:
            try:
                self._container.close()
            except Exception:
                pass