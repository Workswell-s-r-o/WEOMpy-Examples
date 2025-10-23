import time

import weompy
import sys
import threading
import numpy as np
import ffmpeg
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtCore import Qt, pyqtSignal, QObject
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QComboBox, QCheckBox,
    QMessageBox, QSpinBox, QDoubleSpinBox, QPushButton, QHBoxLayout, QLineEdit,
    QSlider, QGroupBox, QRadioButton, QScrollArea, QFormLayout
)

class VideoSignal(QObject):
    update_frame = pyqtSignal(QPixmap, int)

class WeomGui(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("weompy GUI example")
        self.resize(1280, 720)
        self.core = weompy.CoreManager()

        try:
            self.core.connectUartAuto()
        except Exception as e:
            print("Failed connecting to a camera!")
            sys.exit(-1)

        plugin_type = self.core.getPropertyValue("PLUGIN_TYPE")
        if plugin_type != weompy.Plugin.USB:
            QMessageBox.critical(self, "Plugin Error", f"Unsupported plugin: {plugin_type}")
            sys.exit(-1)

        self.core.startStream(weompy.VideoFormat.PRE_IGC)
        self.user_palette = self.core.getPropertyValue("PALETTE_ADMIN_1_CURRENT")

        self.rtsp_process = None
        self.rtsp_enabled = False
        self.rtsp_lock = threading.Lock()

        # Signal to pass the image from the video worker thread to main thread
        self.video_signal = VideoSignal()
        self.video_signal.update_frame.connect(self.update_gui)

        self.init_ui()
        self.start_video_thread()

    def init_ui(self):
        layout = QVBoxLayout()

        # --- Device Info ---
        device_group = QGroupBox("Device Info")
        device_layout = QVBoxLayout()
        self.serial_label = QLabel(f"Serial Number: {self.core.getPropertyValue('SERIAL_NUMBER_CURRENT')}")
        self.article_label = QLabel(f"Article Number: {self.core.getPropertyValue('ARTICLE_NUMBER_CURRENT')}")
        device_layout.addWidget(self.serial_label)
        device_layout.addWidget(self.article_label)
        device_group.setLayout(device_layout)
        layout.addWidget(device_group)

        # --- Preset ID Selection ---
        preset_group = QGroupBox("Lens Range Selection")
        preset_layout = QFormLayout()
        self.preset_id_combo = QComboBox()
        self.preset_ids = self.core.getPropertyValue("ALL_VALID_LENS_RANGES")
        for preset in self.preset_ids:
            self.preset_id_combo.addItem(str(preset), userData=preset)
        self.preset_id_combo.currentIndexChanged.connect(self.set_preset_id)
        preset_layout.addRow("Selected lens-range:", self.preset_id_combo)
        preset_group.setLayout(preset_layout)
        layout.addWidget(preset_group)

        # --- Filters ---
        filter_group = QGroupBox("Image Filters")
        filter_layout = QFormLayout()
        self.median_checkbox = QCheckBox("Enable Spatial Median Filter")
        self.median_checkbox.setChecked(self.core.getPropertyValue("SPATIAL_MEDIAN_FILTER_ENABLE_CURRENT"))
        self.median_checkbox.stateChanged.connect(self.toggle_median)
        self.avg_combo = QComboBox()
        self.avg_combo.addItems(["OFF", "2 Frames", "4 Frames"])
        avg_current = self.core.getPropertyValue("TIME_DOMAIN_AVERAGE_CURRENT")
        self.avg_combo.setCurrentIndex({
            weompy.Averaging.OFF: 0,
            weompy.Averaging.FRAMES_2: 1,
            weompy.Averaging.FRAMES_4: 2
        }.get(avg_current, 0))
        self.avg_combo.currentIndexChanged.connect(self.set_average)
        filter_layout.addRow(self.median_checkbox)
        filter_layout.addRow("Time domain average:", self.avg_combo)
        filter_group.setLayout(filter_layout)
        layout.addWidget(filter_group)

        # --- Gain & Histogram ---
        gain_group = QGroupBox("Plateau groupbox")
        gain_layout = QFormLayout()
        self.linear_gain_slider = QSlider(Qt.Orientation.Horizontal)
        self.linear_gain_slider.setRange(0, 10)
        current_gain_weight = self.core.getPropertyValue("LINEAR_GAIN_WEIGHT_CURRENT")
        self.linear_gain_slider.setValue(current_gain_weight)
        self.linear_gain_slider.sliderReleased.connect(self.set_linear_gain_weight)
        gain_layout.addRow("Linear Gain Weight:", self.linear_gain_slider)

        self.plateau_tail_slider = QSlider(Qt.Orientation.Horizontal)
        self.plateau_tail_slider.setRange(0, 49)
        plateau_value = self.core.getPropertyValue("PLATEAU_TAIL_REJECTION_CURRENT")
        self.plateau_tail_slider.setValue(plateau_value)
        self.plateau_tail_slider.sliderReleased.connect(self.set_plateau_tail)
        gain_layout.addRow("Plateau Tail Rejection:", self.plateau_tail_slider)

        self.clip_limit_slider = QSlider(Qt.Orientation.Horizontal)
        self.clip_limit_slider.setRange(1, 100)
        clip_limit_value = self.core.getPropertyValue("CLIP_LIMIT_CURRENT")
        self.clip_limit_slider.setValue(clip_limit_value)
        self.clip_limit_slider.sliderReleased.connect(self.set_clip_limit)
        gain_layout.addRow("Clip Limit:", self.clip_limit_slider)
        gain_group.setLayout(gain_layout)
        layout.addWidget(gain_group)

        self.smoothing_slider = QSlider(Qt.Orientation.Horizontal)
        self.smoothing_slider.setRange(1, 5)
        smoothing_value = self.core.getPropertyValue("AGC_NH_SMOOTHING_CURRENT")
        self.smoothing_slider.setValue(smoothing_value)
        self.smoothing_slider.sliderReleased.connect(self.set_smoothing)
        gain_layout.addRow("AGC Smoothing:", self.smoothing_slider)

        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(0, 16383)
        smoothing_value = self.core.getPropertyValue("MGC_BRIGHTNESS_CURRENT")
        self.brightness_slider.setValue(smoothing_value)
        self.brightness_slider.sliderReleased.connect(self.set_brightness)
        gain_layout.addRow("MGC Brightness:", self.brightness_slider)

        self.contrast_slider = QSlider(Qt.Orientation.Horizontal)
        self.contrast_slider.setRange(0, 16383)
        smoothing_value = self.core.getPropertyValue("MGC_CONTRAST_CURRENT")
        self.contrast_slider.setValue(smoothing_value)
        self.contrast_slider.sliderReleased.connect(self.set_contrast)
        gain_layout.addRow("MGC Contrast:", self.contrast_slider)

        # --- Image Equalization ---
        eq_group = QGroupBox("Image Equalization")
        eq_layout = QVBoxLayout()
        self.eq_auto_radio = QRadioButton("Auto Gain Control")
        self.eq_manual_radio = QRadioButton("Manual Gain Control")
        eq_type = self.core.getPropertyValue("IMAGE_EQUALIZATION_TYPE_CURRENT")
        if eq_type == weompy.ImageEqualizationType.AUTO_GAIN_CONTROL:
            self.eq_auto_radio.setChecked(True)
        else:
            self.eq_manual_radio.setChecked(True)
        self.eq_auto_radio.toggled.connect(self.on_eq_type_changed)
        eq_layout.addWidget(self.eq_auto_radio)
        eq_layout.addWidget(self.eq_manual_radio)
        eq_group.setLayout(eq_layout)
        layout.addWidget(eq_group)

        # --- NUC Settings ---
        nuc_group = QGroupBox("NUC Settings")
        nuc_layout = QFormLayout()
        self.nuc_update_mode_combo = QComboBox()
        self.nuc_update_mode_combo.addItems(["Adaptive", "Periodic"])
        nuc_mode = self.core.getPropertyValue("NUC_UPDATE_MODE_CURRENT")
        self.nuc_update_mode_combo.setCurrentIndex({
            weompy.ShutterUpdateMode.ADAPTIVE: 0,
            weompy.ShutterUpdateMode.PERIODIC: 1
        }.get(nuc_mode, 0))
        self.nuc_update_mode_combo.currentIndexChanged.connect(self.set_nuc_mode)
        nuc_layout.addRow("Update Mode:", self.nuc_update_mode_combo)

        self.nuc_time_peroid_spinbox = QSpinBox()
        self.nuc_time_peroid_spinbox.setMinimum(120)
        self.nuc_time_peroid_spinbox.setMaximum(7200)
        self.nuc_time_peroid_spinbox.setSuffix(" seconds")
        self.nuc_time_peroid_spinbox.valueChanged.connect(self.set_nuc_time)
        nuc_layout.addRow("Update Period:", self.nuc_time_peroid_spinbox)

        self.nuc_threshold_spinbox = QDoubleSpinBox()
        self.nuc_threshold_spinbox.setMinimum(0.25)
        self.nuc_threshold_spinbox.setMaximum(10)
        self.nuc_threshold_spinbox.setSingleStep(0.0625)
        self.nuc_threshold_spinbox.setDecimals(4)
        self.nuc_threshold_spinbox.setSuffix(" °C")
        self.nuc_threshold_spinbox.editingFinished.connect(self.clamp_nuc_value)
        nuc_layout.addRow("Update Threshold:", self.nuc_threshold_spinbox)

        self.nuc_perform_update_button = QPushButton("Offset update trigger")
        self.nuc_perform_update_button.clicked.connect(self.nuc_update)
        nuc_layout.addRow(self.nuc_perform_update_button)
        nuc_group.setLayout(nuc_layout)
        layout.addWidget(nuc_group)

        # --- RTSP Streaming ---
        rtsp_group = QGroupBox("RTSP Streaming")
        rtsp_layout = QHBoxLayout()
        self.rtsp_address_edit = QLineEdit("rtsp://127.0.0.1:8554/livestream")
        self.rtsp_start_button = QPushButton("Start Streaming")
        self.rtsp_stop_button = QPushButton("Stop Streaming")
        self.rtsp_start_button.clicked.connect(self.start_rtsp)
        self.rtsp_stop_button.clicked.connect(self.stop_rtsp)
        self.rtsp_stop_button.setEnabled(False)
        self.rtsp_framerate_label = QLabel()
        self.set_stream_framerate("XX")
        rtsp_layout.addWidget(self.rtsp_address_edit)
        rtsp_layout.addWidget(self.rtsp_start_button)
        rtsp_layout.addWidget(self.rtsp_stop_button)
        rtsp_layout.addWidget(self.rtsp_framerate_label)
        rtsp_group.setLayout(rtsp_layout)
        layout.addWidget(rtsp_group)

        # --- Video Display ---
        self.image_label = QLabel("Video Stream")
        layout.addWidget(self.image_label)

        # --- Scroll Area ---
        scroll_widget = QWidget()
        scroll_widget.setLayout(layout)
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(scroll_widget)
        main_layout = QVBoxLayout()
        main_layout.addWidget(scroll_area)
        self.setLayout(main_layout)
    
    def update_gui(self, pixmap, framerate):
        self.image_label.setPixmap(pixmap)
        self.set_stream_framerate(framerate)

    def on_eq_type_changed(self):
        if self.eq_auto_radio.isChecked():
            self.contrast_slider.setDisabled(True)
            self.brightness_slider.setDisabled(True)
            self.smoothing_slider.setDisabled(False)
            self.core.setPropertyValue("IMAGE_EQUALIZATION_TYPE_CURRENT", weompy.ImageEqualizationType.AUTO_GAIN_CONTROL)
        else:
            self.contrast_slider.setDisabled(False)
            self.brightness_slider.setDisabled(False)
            self.smoothing_slider.setDisabled(True)
            self.core.setPropertyValue("IMAGE_EQUALIZATION_TYPE_CURRENT", weompy.ImageEqualizationType.MANUAL_GAIN_CONTROL)

    def set_stream_framerate(self, number):
        self.rtsp_framerate_label.setText(f"{number} FPS")

    def set_brightness(self):
        self.core.setPropertyValue("MGC_BRIGHTNESS_CURRENT", self.brightness_slider.value())

    def set_contrast(self):
        self.core.setPropertyValue("MGC_CONTRAST_CURRENT", self.contrast_slider.value())

    def set_smoothing(self):
        self.core.setPropertyValue("AGC_NH_SMOOTHING_CURRENT", self.smoothing_slider.value())

    def set_linear_gain_weight(self):
        self.core.setPropertyValue("LINEAR_GAIN_WEIGHT_IN_FLASH", self.linear_gain_slider.value())

    def set_plateau_tail(self):
        self.core.setPropertyValue("PLATEAU_TAIL_REJECTION_CURRENT", self.plateau_tail_slider.value())

    def set_clip_limit(self):
        self.core.setPropertyValue("CLIP_LIMIT_CURRENT", self.clip_limit_slider.value())

    def clamp_nuc_value(self):
        raw_value = self.nuc_threshold_spinbox.value()
        step = self.nuc_threshold_spinbox.singleStep()
        clamped_value = round(raw_value / step) * step
        self.nuc_threshold_spinbox.blockSignals(True)
        self.nuc_threshold_spinbox.setValue(clamped_value)
        self.nuc_threshold_spinbox.blockSignals(False)
        self.set_nuc_threshold(clamped_value)  # if needed

    def start_rtsp(self):
        rtsp_url = self.rtsp_address_edit.text().strip()
        if not rtsp_url:
            print("RTSP URL is empty")
            return

        with self.rtsp_lock:
            if self.rtsp_process is not None:
                return  # Already running

            self.rtsp_process = self.start_rtsp_stream(
                width=640, height=480,
                rtsp_url=rtsp_url,
                i_frame_interval=3
            )
            self.rtsp_enabled = True
            self.rtsp_address_edit.setEnabled(False)
            self.rtsp_start_button.setEnabled(False)
            self.rtsp_stop_button.setEnabled(True)

    def stop_rtsp(self):
        with self.rtsp_lock:
            if self.rtsp_process:
                try:
                    # Close stdin pipe to FFmpeg so it exits cleanly
                    self.rtsp_process.stdin.close()
                except Exception:
                    pass
                try:
                    self.rtsp_process.terminate()
                except Exception:
                    pass
                self.rtsp_process.wait()  # Wait for termination
                self.rtsp_process = None
        self.rtsp_enabled = False
        self.rtsp_address_edit.setEnabled(True)
        self.rtsp_start_button.setEnabled(True)
        self.rtsp_stop_button.setEnabled(False)

    def start_rtsp_stream(self, width, height, rtsp_url, i_frame_interval):
        return (
            ffmpeg
            .input('pipe:', format='rawvideo', pix_fmt='bgra', s=f'{width}x{height}', framerate=60)
            .output(rtsp_url,
                    format='rtsp',
                    vcodec='libx264',
                    pix_fmt='yuv420p',
                    preset='ultrafast',
                    tune='zerolatency',
                    rtsp_transport='tcp',
                    g=i_frame_interval,
                    x264opts=f'keyint={i_frame_interval}:min-keyint={i_frame_interval}:no-scenecut')
            .run_async(pipe_stdin=True)
        )

    def set_preset_id(self, index):
        preset = self.preset_id_combo.itemData(index)
        if preset:
            self.core.setPropertyValue("SELECTED_LENS_RANGE_CURRENT", preset)

    def toggle_median(self, state):
        self.core.setPropertyValue("SPATIAL_MEDIAN_FILTER_ENABLE_CURRENT", bool(state))

    def set_average(self, index):
        mapping = {
            0: weompy.Averaging.OFF,
            1: weompy.Averaging.FRAMES_2,
            2: weompy.Averaging.FRAMES_4
        }
        self.core.setPropertyValue("TIME_DOMAIN_AVERAGE_CURRENT", mapping[index])

    def set_nuc_mode(self, index):
        mode = weompy.ShutterUpdateMode.ADAPTIVE if index == 0 else weompy.ShutterUpdateMode.PERIODIC
        self.core.setPropertyValue("NUC_UPDATE_MODE_CURRENT", mode)

    def set_nuc_time(self, time):
        self.core.setPropertyValue("NUC_MAX_PERIOD_CURRENT", time)

    def set_nuc_threshold(self, temperature):
        self.core.setPropertyValue("NUC_ADAPTIVE_THRESHOLD_CURRENT", temperature)

    def nuc_update(self):
        self.core.activateCommonTrigger(weompy.CommonTrigger.NUC_OFFSET_UPDATE)

    def start_video_thread(self):
        self.video_thread = threading.Thread(target=self.video_loop, daemon=True)
        self.video_thread.start()

    def video_loop(self):
        while True:
            try:
                start_time = time.perf_counter()
                image_array = self.core.getImageDataFromStream()
                colorized = self.core.colorizeImageDataToArgb(self.user_palette, image_array, 255)
                
                frame = np.frombuffer(colorized, dtype=np.uint8).reshape(480, 640, 4)

                # Update QLabel
                qimg = QImage(frame.data, 640, 480, QImage.Format.Format_ARGB32)
                pixmap = QPixmap.fromImage(qimg)
                framerate = round(1 / (time.perf_counter() - start_time))
                
                self.video_signal.update_frame.emit(pixmap, framerate)

                # Write to RTSP if enabled
                with self.rtsp_lock:
                    if self.rtsp_enabled and self.rtsp_process:
                        try:
                            self.rtsp_process.stdin.write(frame.tobytes())
                            self.set_stream_framerate(framerate)
                        except Exception as e:
                            print(f"[RTSP WRITE ERROR] {e}")
                            # Do not break; continue running and wait for restart
                            self.rtsp_enabled = False
                            self.rtsp_process = None
                            self.rtsp_address_edit.setEnabled(True)
                            self.rtsp_start_button.setEnabled(True)
                            self.rtsp_stop_button.setEnabled(False)
                            self.set_stream_framerate("XX")
            except Exception as e:
                print(f"[VIDEO LOOP ERROR] {e}")
                time.sleep(0.1)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = WeomGui()
    window.show()
    app.exec()
