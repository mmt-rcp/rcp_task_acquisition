import sys
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QApplication, QMainWindow


class VideoWindow(QMainWindow):
    def __init__(self, video_path: str):
        super().__init__()
        self.setWindowTitle("PySide6 Video Player")
        self.resize(800, 600)

        # 1. Create the video display widget
        self.video_widget = QVideoWidget()
        self.setCentralWidget(self.video_widget)

        # 2. Set up the media player and audio output
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.8)  # 0.0 to 1.0

        # 3. Connect outputs to the player
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)

        # 4. Load and play the video
        self.player.setSource(QUrl.fromLocalFile(video_path))
        self.player.play()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = VideoWindow("/home/rcp/Videos/simplescreenrecorder-2026-12-21_12.00.50.mkv")
    window.show()
    sys.exit(app.exec())
