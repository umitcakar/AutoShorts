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

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
                             QLabel, QLineEdit, QPushButton, QSpinBox, QTextEdit, QFileDialog, QMessageBox,
                             QDialog, QTableWidget, QTableWidgetItem, QComboBox, QHeaderView)
from PyQt5.QtCore import pyqtSignal, QObject
from PyQt5.QtGui import QFont

AYARLAR_DOSYASI = "ayarlar.json"
VARSAYILAN_MODEL = "gemini-2.5-flash"
KANAL_TURLERI = [("sohbet", "Sohbet / IRL"), ("oyun", "Belirli oyun(lar)"), ("diger", "Diğer oyunlar")]

DONDURULMUS = getattr(sys, "frozen", False)
PROGRAM_KLASORU = os.path.dirname(sys.executable if DONDURULMUS else os.path.abspath(__file__))
os.chdir(PROGRAM_KLASORU)


def script_komutu(script):
    if DONDURULMUS:
        return [sys.executable, "--calistir", os.path.splitext(script)[0]]
    return [sys.executable, "-u", script]


def ffmpeg_var_mi():
    return os.path.exists("ffmpeg.exe") or shutil.which("ffmpeg") is not None


def ayarlari_oku():
    if os.path.exists(AYARLAR_DOSYASI):
        try:
            with open(AYARLAR_DOSYASI, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return {}


class Worker(QObject):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool)

    def __init__(self, script_name, env):
        super().__init__()
        self.script_name = script_name
        self.env = env

    def run(self):
        creationflags = 0x08000000 if os.name == 'nt' else 0
        process = subprocess.Popen(script_komutu(self.script_name), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace", creationflags=creationflags,
                                   env=self.env, bufsize=1)
        for line in iter(process.stdout.readline, ''):
            if line.strip(): self.log_signal.emit(line.strip())
        process.stdout.close()
        process.wait()
        self.finished_signal.emit(process.returncode == 0)


class KanallarDialog(QDialog):
    """Hangi Short'un hangi kanala gideceğini belirleyen tablo."""

    def __init__(self, kanallar, parent=None):
        super().__init__(parent)
        self.setWindowTitle("📺 Kanallar")
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sohbet kısımları 'Sohbet / IRL' kanalına, oyun kısımları oyun adı eşleşen kanala,\n"
                                "eşleşme yoksa 'Diğer oyunlar' kanalına gider. Oyun adlarını virgülle yaz (ör. dark souls, elden ring)."))
        self.tablo = QTableWidget(0, 3)
        self.tablo.setHorizontalHeaderLabels(["Kanal adı", "Tür", "Oyun adları (virgülle)"])
        self.tablo.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.tablo)
        for k in kanallar:
            self.satir_ekle(k.get("ad", ""), k.get("tur", "oyun"), ", ".join(k.get("oyunlar", [])))

        butonlar = QHBoxLayout()
        for metin, fonk in (("➕ Kanal ekle", lambda: self.satir_ekle()), ("➖ Seçiliyi sil", self.satir_sil),
                            ("💾 Kaydet", self.accept)):
            b = QPushButton(metin); b.clicked.connect(fonk); butonlar.addWidget(b)
        layout.addLayout(butonlar)

    def satir_ekle(self, ad="", tur="oyun", oyunlar=""):
        r = self.tablo.rowCount()
        self.tablo.insertRow(r)
        self.tablo.setItem(r, 0, QTableWidgetItem(ad))
        secim = QComboBox()
        for deger, etiket in KANAL_TURLERI:
            secim.addItem(etiket, deger)
        secim.setCurrentIndex(max(0, [d for d, _ in KANAL_TURLERI].index(tur) if tur in dict(KANAL_TURLERI) else 1))
        self.tablo.setCellWidget(r, 1, secim)
        self.tablo.setItem(r, 2, QTableWidgetItem(oyunlar))

    def satir_sil(self):
        for r in sorted({i.row() for i in self.tablo.selectedIndexes()}, reverse=True):
            self.tablo.removeRow(r)

    def kanallar(self):
        sonuc = []
        for r in range(self.tablo.rowCount()):
            ad = (self.tablo.item(r, 0).text() if self.tablo.item(r, 0) else "").strip()
            if not ad:
                continue
            tur = self.tablo.cellWidget(r, 1).currentData()
            oyunlar = [o.strip() for o in (self.tablo.item(r, 2).text() if self.tablo.item(r, 2) else "").split(",") if o.strip()]
            sonuc.append({"ad": ad, "tur": tur, "oyunlar": oyunlar})
        return sonuc


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🎬 AutoShorts")
        self.setGeometry(100, 100, 760, 780)
        self.ayarlar = ayarlari_oku()

        govde = QWidget(self); self.setCentralWidget(govde)
        ana = QVBoxLayout(govde)
        baslik = QLabel("🎬 Yayından Otomatik Shorts"); baslik.setFont(QFont("Arial", 15, QFont.Bold))
        ana.addWidget(baslik)
        ana.addWidget(QLabel("YouTube yayın linkini yapıştır ve Başlat'a bas. Sohbet/oyun kısımları, kameralar, en iyi anlar\n"
                             "ve kanallar otomatik bulunur."))

        form = QFormLayout()
        kaynak_satiri = QHBoxLayout()
        self.kaynak = QLineEdit(); self.kaynak.setPlaceholderText("https://www.youtube.com/watch?v=...  veya bilgisayardaki video")
        btn_dosya = QPushButton("📁"); btn_dosya.setFixedWidth(40); btn_dosya.clicked.connect(self.video_sec)
        kaynak_satiri.addWidget(self.kaynak); kaynak_satiri.addWidget(btn_dosya)
        form.addRow("Yayın linki / video:", kaynak_satiri)

        altyazi_satiri = QHBoxLayout()
        self.altyazi = QLineEdit(); self.altyazi.setPlaceholderText("Sadece bilgisayardaki video için (.sbv / .vtt)")
        btn_alt = QPushButton("📁"); btn_alt.setFixedWidth(40); btn_alt.clicked.connect(self.altyazi_sec)
        altyazi_satiri.addWidget(self.altyazi); altyazi_satiri.addWidget(btn_alt)
        form.addRow("Altyazı (isteğe bağlı):", altyazi_satiri)

        self.api = QLineEdit(); self.api.setEchoMode(QLineEdit.Password)
        self.api.setPlaceholderText("Boş bırakılırsa GEMINI_API_KEY ortam değişkeni kullanılır")
        form.addRow("Gemini API Key:", self.api)
        self.model = QLineEdit(); form.addRow("Gemini modeli:", self.model)
        self.kesit = QSpinBox(); self.kesit.setRange(1, 40); form.addRow("Kaç Short üretilsin:", self.kesit)
        self.kanal_yazisi = QLineEdit(); self.kanal_yazisi.setPlaceholderText("logo.png yoksa videoya yazılır, ör. YouTube: KanalAdin")
        form.addRow("Kanal yazısı:", self.kanal_yazisi)
        self.etiketler = QLineEdit(); self.etiketler.setPlaceholderText("Her videoya eklenecek etiketler, virgülle")
        form.addRow("Ek etiketler:", self.etiketler)
        ana.addLayout(form)

        butonlar = QHBoxLayout()
        btn_kanallar = QPushButton("📺 Kanallar"); btn_kanallar.clicked.connect(self.kanallari_duzenle)
        btn_kaydet = QPushButton("💾 Kaydet"); btn_kaydet.clicked.connect(self.kaydet_mesajli)
        btn_klasor = QPushButton("📂 Çıktılar"); btn_klasor.clicked.connect(self.cikti_klasoru)
        self.btn_basla = QPushButton("🚀 BAŞLAT"); self.btn_basla.clicked.connect(self.baslat)
        self.btn_basla.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold;")
        for b in (btn_kanallar, btn_kaydet, btn_klasor, self.btn_basla):
            b.setMinimumHeight(42); butonlar.addWidget(b)
        ana.addLayout(butonlar)

        self.log_alani = QTextEdit(); self.log_alani.setReadOnly(True)
        self.log_alani.setStyleSheet("background-color: #1e1e1e; color: #00ff00; font-family: Consolas;")
        ana.addWidget(self.log_alani)
        self.ayarlari_goster()
        self.log("Sistem hazır.")

    def log(self, text):
        self.log_alani.append(text)
        self.log_alani.verticalScrollBar().setValue(self.log_alani.verticalScrollBar().maximum())

    def ayarlari_goster(self):
        a = self.ayarlar
        self.kaynak.setText(a.get("kaynak") or a.get("video_yolu", ""))
        self.altyazi.setText(a.get("altyazi_yolu", ""))
        self.api.setText(a.get("api_key", ""))
        self.model.setText(a.get("ai_model", VARSAYILAN_MODEL))
        self.kesit.setValue(int(a.get("kesit_sayisi", 8)))
        self.kanal_yazisi.setText(a.get("kanal_yazisi", ""))
        self.etiketler.setText(a.get("kanal_etiketleri", ""))

    def kaydet(self):
        self.ayarlar = ayarlari_oku()  # dosyadaki diğer alanları (ör. kelime_duzeltmeler) koru
        self.ayarlar.update({
            "kaynak": self.kaynak.text().strip(), "altyazi_yolu": self.altyazi.text().strip(),
            "api_key": self.api.text().strip(), "ai_model": self.model.text().strip() or VARSAYILAN_MODEL,
            "kesit_sayisi": self.kesit.value(), "kanal_yazisi": self.kanal_yazisi.text(),
            "kanal_etiketleri": self.etiketler.text(),
        })
        self.ayarlar.pop("video_yolu", None)
        with open(AYARLAR_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(self.ayarlar, f, indent=4, ensure_ascii=False)

    def kaydet_mesajli(self):
        self.kaydet(); QMessageBox.information(self, "Kaydedildi", "Ayarlar kaydedildi.")

    def video_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Video Seç", "", "Video (*.mp4 *.mkv *.avi *.mov)")
        if yol: self.kaynak.setText(yol)

    def altyazi_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Altyazı Seç", "", "Altyazı (*.sbv *.vtt *.json3)")
        if yol: self.altyazi.setText(yol)

    def kanallari_duzenle(self):
        dialog = KanallarDialog(self.ayarlar.get("kanallar", []), self)
        if dialog.exec_():
            self.kaydet()
            self.ayarlar["kanallar"] = dialog.kanallar()
            with open(AYARLAR_DOSYASI, "w", encoding="utf-8") as f:
                json.dump(self.ayarlar, f, indent=4, ensure_ascii=False)
            self.log(f"✅ {len(self.ayarlar['kanallar'])} kanal kaydedildi.")

    def cikti_klasoru(self):
        os.makedirs("Projeler", exist_ok=True)
        os.startfile(os.path.abspath("Projeler")) if os.name == "nt" else subprocess.run(["xdg-open", "Projeler"])

    def baslat(self):
        if not ffmpeg_var_mi():
            return QMessageBox.critical(self, "FFmpeg bulunamadı",
                                        "FFmpeg kurulu değil.\n\nKurmak için: winget install Gyan.FFmpeg\n"
                                        "veya ffmpeg.exe dosyasını programın yanına koyun.")
        if not self.kaynak.text().strip():
            return QMessageBox.warning(self, "Kaynak yok", "Bir YouTube yayın linki girin veya video seçin.")
        self.kaydet()
        self.btn_basla.setEnabled(False)
        self.log("\n🚀 BAŞLATILDI")
        env = os.environ.copy(); env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
        env["PYTHONIOENCODING"] = "utf-8"; env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        self.worker = Worker("uretici.py", env)
        self.worker.log_signal.connect(self.log); self.worker.finished_signal.connect(self.bitti)
        threading.Thread(target=self.worker.run, daemon=True).start()

    def bitti(self, basarili):
        self.btn_basla.setEnabled(True)
        if not basarili:
            self.log("\n❌ İŞLEM HATA İLE SONLANDI!")
            QMessageBox.critical(self, "Hata", "Shorts üretimi sırasında hata oluştu. Log alanını kontrol edin.")
            return
        self.log("\n✅ TÜM İŞLEMLER TAMAMLANDI!")
        QMessageBox.information(self, "Bitti", "Shorts üretimi tamamlandı! 📂 Çıktılar butonuyla klasörü açabilirsin.")


if __name__ == "__main__":
    app = QApplication(sys.argv); window = MainWindow(); window.show(); sys.exit(app.exec_())
