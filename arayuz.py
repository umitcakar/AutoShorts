import sys, os, json, subprocess, threading, shutil

# Paketlenmiş .exe kendi kendini "--calistir <modul>" ile çağırarak yardımcı scriptleri çalıştırır,
# böylece kullanıcının bilgisayarında Python kurulu olması gerekmez.
if len(sys.argv) >= 3 and sys.argv[1] == "--calistir":
    import runpy
    if sys.stdout is None: sys.stdout = open(os.devnull, "w")
    if sys.stderr is None: sys.stderr = sys.stdout
    for akis in (sys.stdout, sys.stderr):
        try: akis.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except Exception: pass
    modul = sys.argv[2]
    sys.argv = [sys.argv[0]]
    runpy.run_module(modul, run_name="__main__")
    sys.exit(0)

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QRadioButton, QComboBox, 
                             QTextEdit, QFileDialog, QMessageBox, QDialog, QButtonGroup)
from PyQt5.QtCore import Qt, QRectF, pyqtSignal, QObject
from PyQt5.QtGui import QPainter, QColor, QFont, QPixmap

AYARLAR_DOSYASI = "ayarlar.json"

DONDURULMUS = getattr(sys, "frozen", False)
PROGRAM_KLASORU = os.path.dirname(sys.executable if DONDURULMUS else os.path.abspath(__file__))
os.chdir(PROGRAM_KLASORU)


def script_komutu(script):
    if DONDURULMUS:
        return [sys.executable, "--calistir", os.path.splitext(script)[0]]
    return [sys.executable, "-u", script]


def ffmpeg_var_mi():
    return os.path.exists("ffmpeg.exe") or shutil.which("ffmpeg") is not None

class Worker(QObject):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool)
    def __init__(self, script_name, env):
        super().__init__()
        self.script_name = script_name
        self.env = env
    def run(self):
        creationflags = 0x08000000 if os.name == 'nt' else 0
        process = subprocess.Popen(script_komutu(self.script_name), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=creationflags, env=self.env, bufsize=1)
        for line in iter(process.stdout.readline, ''):
            if line.strip(): self.log_signal.emit(line.strip())
        process.stdout.close()
        process.wait()
        self.finished_signal.emit(process.returncode == 0)

class CanvasWidget(QWidget):
    def __init__(self, pos, is_sohbet, is_single_cam, parent=None):
        super().__init__(parent)
        self.pos_data = pos
        self.is_sohbet = is_sohbet
        self.is_single_cam = is_single_cam
        self.setFixedSize(400, int(400 * (1920/1080)))
        self.scale = 400 / 1080
        self.drag_info = {"key": None, "mode": None, "start_x": 0, "start_y": 0, "orig_x": 0, "orig_y": 0, "orig_w": 0, "orig_h": 0}
        self.logo_pixmap = QPixmap("logo.png") if os.path.exists("logo.png") else None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("black")) 
        painter.setFont(QFont("Arial", 10, QFont.Bold))

        keys = ["oyun", "c1", "c2", "lo", "s"] if not self.is_sohbet else ["c1", "c2", "lo", "s"]
        
        for k in keys:
            if k not in self.pos_data: continue
            if k == "s":
                x, y = self.pos_data[k][0] * self.scale, self.pos_data[k][1] * self.scale
                painter.setPen(QColor("yellow"))
                painter.drawText(int(x - 50), int(y - 10), 100, 20, Qt.AlignCenter, "[ ALTYAZI ]")
                continue

            x, y, w, h = [v * self.scale for v in self.pos_data[k]]
            if k == "c1": color = QColor("#34495e"); title = "KAMERA 1"
            elif k == "c2": color = QColor("#2980b9"); title = "KAMERA 2"
            elif k == "oyun": color = QColor("#27ae60"); title = "OYUN EKRANI"
            else: color = QColor("#e74c3c"); title = "[ LOGO ]"

            if k == "lo" and self.logo_pixmap:
                painter.drawPixmap(int(x), int(y), self.logo_pixmap.scaled(int(w), int(h), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
            else:
                painter.setBrush(color); painter.setPen(QColor("white"))
                painter.drawRect(int(x), int(y), int(w), int(h))
                painter.drawText(QRectF(x, y, w, h), Qt.AlignCenter, title)

            painter.setBrush(QColor("red")); painter.drawRect(int(x + w - 15), int(y + h - 15), 15, 15)

    def mousePressEvent(self, event):
        mx, my = event.x(), event.y()
        self.drag_info["key"] = None
        keys = ["oyun", "c1", "c2", "lo", "s"] if not self.is_sohbet else ["c1", "c2", "lo", "s"]
        
        for k in reversed(keys):
            if k not in self.pos_data: continue
            if k == "s": continue
            x, y, w, h = [v * self.scale for v in self.pos_data[k]]
            if x + w - 15 <= mx <= x + w and y + h - 15 <= my <= y + h:
                self.start_drag(k, "resize", mx, my); return

        for k in reversed(keys):
            if k not in self.pos_data: continue
            if k == "s":
                x, y = self.pos_data[k][0] * self.scale, self.pos_data[k][1] * self.scale
                if x - 50 <= mx <= x + 50 and y - 20 <= my <= y + 20:
                    self.start_drag(k, "move", mx, my); return
            else:
                x, y, w, h = [v * self.scale for v in self.pos_data[k]]
                if x <= mx <= x + w and y <= my <= y + h:
                    self.start_drag(k, "move", mx, my); return

    def start_drag(self, key, mode, mx, my):
        self.drag_info = {"key": key, "mode": mode, "start_x": mx, "start_y": my, "orig_x": self.pos_data[key][0], "orig_y": self.pos_data[key][1], "orig_w": self.pos_data[key][2] if key != "s" else 0, "orig_h": self.pos_data[key][3] if key != "s" else 0}

    def mouseMoveEvent(self, event):
        if not self.drag_info["key"]: return
        k = self.drag_info["key"]
        dx, dy = (event.x() - self.drag_info["start_x"]) / self.scale, (event.y() - self.drag_info["start_y"]) / self.scale

        if self.drag_info["mode"] == "move":
            nx, ny = self.drag_info["orig_x"] + dx, self.drag_info["orig_y"] + dy
            if k != "s":
                w, h = self.pos_data[k][2], self.pos_data[k][3]
                nx, ny = max(0, min(1080 - w, nx)), max(0, min(1920 - h, ny))
            else:
                nx, ny = max(0, min(1080, nx)), max(0, min(1920, ny))
            self.pos_data[k][0], self.pos_data[k][1] = nx, ny
        elif self.drag_info["mode"] == "resize":
            nw, nh = max(50, min(1080 - self.pos_data[k][0], self.drag_info["orig_w"] + dx)), max(30, min(1920 - self.pos_data[k][1], self.drag_info["orig_h"] + dy))
            self.pos_data[k][2], self.pos_data[k][3] = nw, nh
        self.update()

class LayoutDialog(QDialog):
    def __init__(self, pos_data, is_sohbet, is_single_cam, ayarlar, prefix, parent=None):
        super().__init__(parent)
        title = "🎬 TEK Kamera Editörü" if is_single_cam else "🎬 ÇİFT Kamera Editörü"
        self.setWindowTitle(title)
        self.setFixedSize(450, 850)
        self.setStyleSheet("background-color: #2c3e50;")
        self.pos_data = pos_data
        self.ayarlar = ayarlar
        self.prefix = prefix
        self.is_sohbet = is_sohbet
        self.is_single_cam = is_single_cam

        layout = QVBoxLayout(self)
        info = QLabel("Kırmızı karelerden boyutlandır, ortadan sürükle.")
        info.setStyleSheet("color: white; font-weight: bold; font-size: 11px;")
        info.setAlignment(Qt.AlignCenter)
        layout.addWidget(info)

        self.canvas = CanvasWidget(self.pos_data, self.is_sohbet, self.is_single_cam)
        layout.addWidget(self.canvas, alignment=Qt.AlignCenter)

        btn_layout = QHBoxLayout()
        btn_reset = QPushButton("↩️ Varsayılana Dön"); btn_reset.setStyleSheet("background-color: #e67e22; color: white; padding: 10px; font-weight: bold;"); btn_reset.clicked.connect(self.reset_layout)
        btn_save = QPushButton("💾 KAYDET"); btn_save.setStyleSheet("background-color: #27ae60; color: white; padding: 10px; font-weight: bold;"); btn_save.clicked.connect(self.save_layout)
        btn_layout.addWidget(btn_reset); btn_layout.addWidget(btn_save)
        layout.addLayout(btn_layout)

    def reset_layout(self):
        if self.is_single_cam:
            c = self.ayarlar.get("koordinatlar_1cam", {})
            if self.is_sohbet:
                h1 = int(1080 * (c.get("S_H", 505)/max(1, c.get("S_W", 960))))
                self.pos_data.update({"c1": [0, 350, 1080, h1], "lo": [390, 200, 300, 100], "s": [540, h1 + 450]})
            else:
                self.pos_data.update({"c1": [270, 0, 540, 350], "oyun": [0, 350, 1080, 608], "lo": [390, 20, 300, 100], "s": [540, 1050]})
        else:
            c = self.ayarlar.get("koordinatlar_2cam", {})
            if self.is_sohbet:
                h1 = int(1080 * (c.get("S_K1_H", 350)/max(1, c.get("S_K1_W", 512))))
                h2 = int(1080 * (c.get("S_K2_H", 350)/max(1, c.get("S_K2_W", 512))))
                self.pos_data.update({"c1": [0, 0, 1080, h1], "c2": [0, h1, 1080, h2], "lo": [390, h1 - 50, 300, 100], "s": [540, h1 + h2 + 60]})
            else:
                h1 = int(540 * (c.get("O_K1_H", 160)/max(1, c.get("O_K1_W", 233))))
                self.pos_data.update({"c1": [0, 0, 540, h1], "c2": [540, 0, 540, h1], "oyun": [0, h1, 1080, 608], "lo": [390, 20, 300, 100], "s": [540, h1 + 608 + 50]})
        self.canvas.update()

    def save_layout(self):
        if os.path.exists(AYARLAR_DOSYASI):
            with open(AYARLAR_DOSYASI, "r", encoding="utf-8") as f:
                guncel_ayarlar = json.load(f)
        else:
            guncel_ayarlar = self.ayarlar

        for k, v in self.pos_data.items():
            if k == "c1": name = "cam1"
            elif k == "c2": name = "cam2"
            elif k == "lo": name = "logo"
            elif k == "s": name = "altyazi"
            else: name = k
            
            guncel_ayarlar[f"{self.prefix}{name}_x"] = int(v[0])
            guncel_ayarlar[f"{self.prefix}{name}_y"] = int(v[1])
            if k != "s":
                guncel_ayarlar[f"{self.prefix}{name}_w"] = int(v[2])
                guncel_ayarlar[f"{self.prefix}{name}_h"] = int(v[3])
                
        with open(AYARLAR_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(guncel_ayarlar, f, indent=4, ensure_ascii=False)
        self.accept()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🎬 AutoShorts Profesyonel İçerik Fabrikası")
        self.setGeometry(100, 100, 750, 850)

        main_layout = QVBoxLayout(QWidget(self))
        self.setCentralWidget(main_layout.parent())

        title = QLabel("⚙️ Sistem Ayarları"); title.setFont(QFont("Arial", 14, QFont.Bold))
        main_layout.addWidget(title)

        self.api_input = self.add_input(main_layout, "Gemini API Key (boş bırakılırsa GEMINI_API_KEY ortam değişkeni kullanılır):")
        self.api_input.setEchoMode(QLineEdit.Password)
        self.model_input = self.add_input(main_layout, "Gemini Modeli:")
        
        vid_layout = QHBoxLayout(); self.vid_input = QLineEdit()
        btn_vid = QPushButton("📁 Seç"); btn_vid.clicked.connect(self.select_video)
        vid_layout.addWidget(QLabel("Video Dosyası:")); vid_layout.addWidget(self.vid_input); vid_layout.addWidget(btn_vid)
        main_layout.addLayout(vid_layout)

        sub_layout = QHBoxLayout(); self.sub_input = QLineEdit()
        btn_sub = QPushButton("📁 Seç"); btn_sub.clicked.connect(self.select_sub)
        sub_layout.addWidget(QLabel("Altyazı (.sbv):")); sub_layout.addWidget(self.sub_input); sub_layout.addWidget(btn_sub)
        main_layout.addLayout(sub_layout)

        self.game_input = self.add_input(main_layout, "Oyun Adı (SEO İçin):")
        self.kanal_input = self.add_input(main_layout, "Kanal Yazısı (logo.png yoksa videoya yazılır, ör. YouTube: KanalAdin):")
        self.etiket_input = self.add_input(main_layout, "Her Videoya Eklenecek Etiketler (virgülle, ör. kanaladin, shorts):")

        time_layout = QHBoxLayout()
        self.start_input = self.add_time_input(time_layout, "Sohbet Başlangıç:", "00:00")
        self.end_input = self.add_time_input(time_layout, "Sohbet Bitiş / Oyun Başlangıcı:", "00:00:00")
        main_layout.addLayout(time_layout)

        main_layout.addWidget(QLabel("📷 Kamera Modu:"))
        self.cam_group = QButtonGroup(self)
        self.radio_1cam = QRadioButton("Tek Kamera")
        self.radio_2cam = QRadioButton("Çift Kamera"); self.radio_2cam.setChecked(True)
        self.cam_group.addButton(self.radio_1cam, 1); self.cam_group.addButton(self.radio_2cam, 2)
        main_layout.addWidget(self.radio_1cam); main_layout.addWidget(self.radio_2cam)

        main_layout.addWidget(QLabel("🎬 Düzenlenecek Ekran Modu:"))
        self.mode_combo = QComboBox(); self.mode_combo.addItems(["Sohbet Modu Layout", "Oyun Modu Layout"])
        main_layout.addWidget(self.mode_combo)

        btn_layout = QHBoxLayout()
        btn_save = QPushButton("💾 Kaydet"); btn_save.clicked.connect(self.save_settings_msg)
        btn_cam = QPushButton("🎯 1. Kameraları Seç"); btn_cam.clicked.connect(self.select_cameras)
        btn_edit = QPushButton("🎬 2. Layout Ayarla"); btn_edit.clicked.connect(self.open_editor)
        self.btn_start = QPushButton("🚀 3. SİSTEMİ BAŞLAT"); self.btn_start.clicked.connect(self.start_system)
        for b in [btn_save, btn_cam, btn_edit, self.btn_start]: b.setMinimumHeight(40); btn_layout.addWidget(b)
        main_layout.addLayout(btn_layout)

        self.log_area = QTextEdit(); self.log_area.setReadOnly(True); self.log_area.setStyleSheet("background-color: #1e1e1e; color: #00ff00; font-family: Consolas;")
        main_layout.addWidget(self.log_area)
        self.log("Sistem hazır..."); self.load_settings()

    def add_input(self, layout, text):
        layout.addWidget(QLabel(text)); line_edit = QLineEdit(); layout.addWidget(line_edit); return line_edit

    def add_time_input(self, layout, text, default):
        box = QVBoxLayout(); box.addWidget(QLabel(text)); line = QLineEdit(default); box.addWidget(line); layout.addLayout(box); return line

    def log(self, text):
        self.log_area.append(text); self.log_area.verticalScrollBar().setValue(self.log_area.verticalScrollBar().maximum())

    def select_video(self):
        fname, _ = QFileDialog.getOpenFileName(self, "Video Seç", "", "Video Files (*.mp4 *.mkv *.avi)")
        if fname: self.vid_input.setText(fname)

    def select_sub(self):
        fname, _ = QFileDialog.getOpenFileName(self, "Altyazı Seç", "", "SBV Files (*.sbv)")
        if fname: self.sub_input.setText(fname)

    def save_settings(self):
        ayarlar = {"api_key": self.api_input.text(), "video_yolu": self.vid_input.text(), "altyazi_yolu": self.sub_input.text(), "oyun_adi": self.game_input.text(), "sohbet_baslangic": self.start_input.text(), "sohbet_bitis": self.end_input.text(), "kamera_modu": str(self.cam_group.checkedId()), "ai_model": self.model_input.text().strip() or "gemini-2.5-flash", "kanal_yazisi": self.kanal_input.text(), "kanal_etiketleri": self.etiket_input.text()}
        if os.path.exists(AYARLAR_DOSYASI):
            with open(AYARLAR_DOSYASI, "r", encoding="utf-8") as f:
                try: 
                    eski = json.load(f)
                    for k, v in eski.items():
                        if k not in ayarlar:
                            ayarlar[k] = v
                except: pass
        with open(AYARLAR_DOSYASI, "w", encoding="utf-8") as f: json.dump(ayarlar, f, indent=4, ensure_ascii=False)
        return ayarlar

    def save_settings_msg(self): self.save_settings(); QMessageBox.information(self, "Başarılı", "Ayarlar kaydedildi!")

    def load_settings(self):
        if not os.path.exists(AYARLAR_DOSYASI):
            self.model_input.setText("gemini-2.5-flash")
        if os.path.exists(AYARLAR_DOSYASI):
            with open(AYARLAR_DOSYASI, "r", encoding="utf-8") as f:
                try:
                    a = json.load(f)
                    self.api_input.setText(a.get("api_key", "")); self.vid_input.setText(a.get("video_yolu", "")); self.sub_input.setText(a.get("altyazi_yolu", ""))
                    self.game_input.setText(a.get("oyun_adi", "")); self.start_input.setText(a.get("sohbet_baslangic", "00:00")); self.end_input.setText(a.get("sohbet_bitis", "00:00:00"))
                    self.model_input.setText(a.get("ai_model", "gemini-2.5-flash")); self.kanal_input.setText(a.get("kanal_yazisi", "")); self.etiket_input.setText(a.get("kanal_etiketleri", ""))
                    if a.get("kamera_modu") == "1": self.radio_1cam.setChecked(True)
                    else: self.radio_2cam.setChecked(True)
                except: pass

    def get_clean_env(self):
        env = os.environ.copy(); env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
        env["PYTHONIOENCODING"] = "utf-8"; env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"; return env

    def select_cameras(self):
        self.save_settings()
        script = "kamera_sec_tek.py" if self.cam_group.checkedId() == 1 else "kamera_sec_cift.py"
        subprocess.run(script_komutu(script), creationflags=0x08000000 if os.name == "nt" else 0, env=self.get_clean_env())
        self.log("✅ Kameralar seçildi.")

    def open_editor(self):
        ayarlar = self.save_settings()
        is_single_cam = self.cam_group.checkedId() == 1
        is_sohbet = self.mode_combo.currentIndex() == 0
        
        # Çift kamera ve tek kamera koordinatlarını ayırıyoruz ki birbirine karışmasın
        prefix = "tek_sohbet_" if is_single_cam and is_sohbet else "tek_oyun_" if is_single_cam else "sohbet_" if is_sohbet else "oyun_"
        pos = {}

        if is_single_cam:
            c = ayarlar.get("koordinatlar_1cam", {})
            if not c: return QMessageBox.warning(self, "Hata", "Önce kameraları seçmelisin (Tek Kamera)!")
            
            if is_sohbet:
                h1 = int(1080 * (c.get("S_H", 505)/max(1, c.get("S_W", 960))))
                pos["c1"] = [ayarlar.get(prefix+"cam1_x", 0), ayarlar.get(prefix+"cam1_y", 350), ayarlar.get(prefix+"cam1_w", 1080), ayarlar.get(prefix+"cam1_h", h1)]
                pos["lo"] = [ayarlar.get(prefix+"logo_x", 390), ayarlar.get(prefix+"logo_y", 200), ayarlar.get(prefix+"logo_w", 300), ayarlar.get(prefix+"logo_h", 100)]
                pos["s"] = [ayarlar.get(prefix+"altyazi_x", 540), ayarlar.get(prefix+"altyazi_y", h1 + 450)]
            else:
                pos["c1"] = [ayarlar.get(prefix+"cam1_x", 270), ayarlar.get(prefix+"cam1_y", 0), ayarlar.get(prefix+"cam1_w", 540), ayarlar.get(prefix+"cam1_h", 350)]
                pos["oyun"] = [ayarlar.get(prefix+"oyun_x", 0), ayarlar.get(prefix+"oyun_y", 350), ayarlar.get(prefix+"oyun_w", 1080), ayarlar.get(prefix+"oyun_h", 608)]
                pos["lo"] = [ayarlar.get(prefix+"logo_x", 390), ayarlar.get(prefix+"logo_y", 20), ayarlar.get(prefix+"logo_w", 300), ayarlar.get(prefix+"logo_h", 100)]
                pos["s"] = [ayarlar.get(prefix+"altyazi_x", 540), ayarlar.get(prefix+"altyazi_y", 1050)]
        else:
            c = ayarlar.get("koordinatlar_2cam", {})
            if not c: return QMessageBox.warning(self, "Hata", "Önce kameraları seçmelisin (Çift Kamera)!")
            if is_sohbet:
                h1 = int(1080 * (c.get("S_K1_H", 350)/max(1, c.get("S_K1_W", 512))))
                h2 = int(1080 * (c.get("S_K2_H", 350)/max(1, c.get("S_K2_W", 512))))
                pos["c1"] = [ayarlar.get(prefix+"cam1_x", 0), ayarlar.get(prefix+"cam1_y", 0), ayarlar.get(prefix+"cam1_w", 1080), ayarlar.get(prefix+"cam1_h", h1)]
                pos["c2"] = [ayarlar.get(prefix+"cam2_x", 0), ayarlar.get(prefix+"cam2_y", h1), ayarlar.get(prefix+"cam2_w", 1080), ayarlar.get(prefix+"cam2_h", h2)]
                pos["lo"] = [ayarlar.get(prefix+"logo_x", 390), ayarlar.get(prefix+"logo_y", h1 - 50), ayarlar.get(prefix+"logo_w", 300), ayarlar.get(prefix+"logo_h", 100)]
                pos["s"] = [ayarlar.get(prefix+"altyazi_x", 540), ayarlar.get(prefix+"altyazi_y", h1 + h2 + 60)]
            else:
                h1 = int(540 * (c.get("O_K1_H", 160)/max(1, c.get("O_K1_W", 233))))
                pos["c1"] = [ayarlar.get(prefix+"cam1_x", 0), ayarlar.get(prefix+"cam1_y", 0), ayarlar.get(prefix+"cam1_w", 540), ayarlar.get(prefix+"cam1_h", h1)]
                pos["c2"] = [ayarlar.get(prefix+"cam2_x", 540), ayarlar.get(prefix+"cam2_y", 0), ayarlar.get(prefix+"cam2_w", 540), ayarlar.get(prefix+"cam2_h", h1)]
                pos["oyun"] = [ayarlar.get(prefix+"oyun_x", 0), ayarlar.get(prefix+"oyun_y", h1), ayarlar.get(prefix+"oyun_w", 1080), ayarlar.get(prefix+"oyun_h", 608)]
                pos["lo"] = [ayarlar.get(prefix+"logo_x", 390), ayarlar.get(prefix+"logo_y", 20), ayarlar.get(prefix+"logo_w", 300), ayarlar.get(prefix+"logo_h", 100)]
                pos["s"] = [ayarlar.get(prefix+"altyazi_x", 540), ayarlar.get(prefix+"altyazi_y", h1 + 608 + 50)]

        LayoutDialog(pos, is_sohbet, is_single_cam, ayarlar, prefix, self).exec_()
        self.log(f"✅ {'Tek' if is_single_cam else 'Çift'} Kamera Layout başarıyla kaydedildi.")

    def start_system(self):
        if not ffmpeg_var_mi():
            return QMessageBox.critical(self, "FFmpeg bulunamadı",
                "FFmpeg kurulu değil.\n\nKurmak için: winget install Gyan.FFmpeg\n"
                "veya ffmpeg.exe dosyasını programın yanına koyun.")
        self.save_settings()
        script = "uretici.py"
        self.btn_start.setEnabled(False); self.log(f"\n🚀 SİSTEM BAŞLATILIYOR ({script}) 🚀")
        self.worker = Worker(script, self.get_clean_env())
        self.worker.log_signal.connect(self.log); self.worker.finished_signal.connect(self.on_process_finished)
        threading.Thread(target=self.worker.run, daemon=True).start()

    def on_process_finished(self, success):
        if not success:
            self.log("\n❌ İŞLEM HATA İLE SONLANDI!")
            self.btn_start.setEnabled(True)
            QMessageBox.critical(self, "Hata", "Shorts üretimi sırasında hata oluştu. Log alanını kontrol edin.")
            return

        self.log("\n✅ TÜM İŞLEMLER BAŞARIYLA TAMAMLANDI!")
        self.btn_start.setEnabled(True); QMessageBox.information(self, "Bitti", "Shorts üretimi tamamlandı!")

if __name__ == "__main__":
    app = QApplication(sys.argv); window = MainWindow(); window.show(); sys.exit(app.exec_())