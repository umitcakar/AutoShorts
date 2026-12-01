# AutoShorts 🎬

Uzun YouTube / Twitch yayın kayıtlarından **otomatik dikey Shorts (1080x1920)** üreten masaüstü araç.

Yayının altyazısını Google **Gemini** yapay zekasına verir; o da komik, heyecanlı veya "fail" anları bulur, her biri için
başlık, açıklama ve etiket yazar. Program bu anları **FFmpeg** ile keser; kameraları, oyun ekranını, logonu ve
büyük sarı altyazıları dikey bir videoya yerleştirir.

## Özellikler

- 🤖 Gemini ile en iyi 15–60 saniyelik kesitleri otomatik seçme (uzun yayınlar saatlik parçalara bölünerek analiz edilir)
- 📝 Her Short için SEO uyumlu başlık, açıklama ve etiketler (`.csv` olarak kaydedilir)
- 🧠 Hafıza: Daha önce işlenen konular tekrar seçilmez
- 📷 **Tek kamera** ve **çift kamera** (iki yayıncı) düzenleri
- 💬 "Sohbet" ve "Oyun" bölümleri için ayrı yerleşimler (yayının başındaki sohbet kısmı otomatik ayrılır)
- 🖱️ Sürükle-bırak layout editörü (kamera, oyun ekranı, logo ve altyazı konumu)
- 🏷️ İsteğe bağlı `logo.png` veya kanal yazısı filigranı

## 🚀 Hızlı Başlangıç (Python gerekmez)

1. [Releases](https://github.com/umitcakar/AutoShorts/releases/latest) sayfasından **AutoShorts.exe** dosyasını indir
   ve boş bir klasöre koy (ayarlar ve çıktılar bu klasöre kaydedilir).
2. FFmpeg'i kur: PowerShell'de `winget install Gyan.FFmpeg` (ya da `ffmpeg.exe` dosyasını exe'nin yanına koy).
3. `AutoShorts.exe`'yi çalıştır ve aşağıdaki [Kullanım](#kullanım) adımlarını izle.

> Windows "bilinmeyen yayıncı" uyarısı verirse **Ek bilgi → Yine de çalıştır**'a tıkla (exe imzalı değil).

## Gereksinimler

- Windows (Linux/macOS'ta da çalışması beklenir, ama Windows'ta test edildi)
- Python 3.10+
- [FFmpeg](https://ffmpeg.org/download.html) (PATH'te olmalı — `ffmpeg -version` çalışmalı)
- Ücretsiz bir [Gemini API anahtarı](https://aistudio.google.com/app/apikey)

## Kaynak Koddan Kurulum

```bash
git clone https://github.com/umitcakar/AutoShorts.git
cd AutoShorts
pip install -r requirements.txt
```

FFmpeg'i Windows'ta kurmanın en kolay yolu:

```bash
winget install Gyan.FFmpeg
```

## Kullanım

```bash
python arayuz.py
```

1. **Gemini API Key** alanına anahtarını gir (ya da `GEMINI_API_KEY` ortam değişkenini ayarla).
2. **Video Dosyası**: Yayın kaydını seç (`.mp4`, `.mkv`, `.avi`).
3. **Altyazı (.sbv)**: YouTube Studio → Altyazılar → videonun altyazısını **.sbv** olarak indir ve seç.
4. **Oyun Adı**, isteğe bağlı **Kanal Yazısı** ve **Etiketler**'i doldur.
5. **Sohbet Başlangıç** ve **Sohbet Bitiş / Oyun Başlangıcı** zamanlarını gir (`dd:ss` veya `ss:dd:ss`).
   Bu ikisinin arasındaki kesitler "Sohbet", sonrası "Oyun" düzeniyle üretilir.
6. **Kamera Modu**'nu seç (Tek / Çift).
7. **🎯 1. Kameraları Seç**: Videodan bir kare açılır; fareyle kamera alanını çiz ve **ENTER**'a bas
   (çift kamerada sırayla 4 seçim: sohbet sol/sağ, oyun sol/sağ).
8. **🎬 2. Layout Ayarla**: Sohbet ve Oyun modu için kutuları sürükle, kırmızı köşeden boyutlandır, **Kaydet**.
9. **🚀 3. Sistemi Başlat**.

Çıktılar şuraya kaydedilir:

```
Projeler/<video_adi>/
├── Sohbet_Shorts/*.mp4
├── Oyun_Shorts/*.mp4
├── <video_adi>_shorts_bilgileri.csv   # başlık, açıklama, etiketler
└── islenmis_konular_hafizasi.txt      # tekrar seçilmemesi için hafıza
```

### Logo

Program klasörüne bir `logo.png` koyarsan videolara logo olarak eklenir. Yoksa ve **Kanal Yazısı** doluysa,
logonun yerine o yazı yazılır.

## Ayarlar

Tüm ayarlar `ayarlar.json` dosyasında tutulur (arayüz bunu otomatik oluşturur). Örnek için
[`ayarlar.example.json`](ayarlar.example.json) dosyasına bak. Arayüzde olmayan bazı ek ayarlar:

| Anahtar | Açıklama |
|---|---|
| `ai_model` | Kullanılacak Gemini modeli (varsayılan `gemini-2.5-flash`) |
| `kesit_sayisi` | Bir videodan istenecek toplam kesit sayısı (varsayılan 8) |
| `kelime_duzeltmeler` | Otomatik altyazıda sık yanlış yazılan kelimeler için `{"yanlis": "dogru"}` düzeltmeleri |

> ⚠️ `ayarlar.json` API anahtarını içerir ve `.gitignore`'da listelenmiştir. Bu dosyayı kimseyle paylaşma.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `arayuz.py` | PyQt5 arayüzü ve layout editörü |
| `kamera_sec_tek.py` / `kamera_sec_cift.py` | Videodan kamera bölgelerini seçme (OpenCV) |
| `uretici.py` | Altyazıyı okur, Gemini'ye sorar, FFmpeg ile Shorts'ları üretir |
| `ortak.py` | Ortak yardımcı fonksiyonlar |

## .exe Oluşturma (isteğe bağlı)

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name AutoShorts --hidden-import uretici --hidden-import kamera_sec_tek --hidden-import kamera_sec_cift --hidden-import ortak --collect-submodules google.genai --exclude-module google.genai.tests arayuz.py
```

Oluşan `dist/AutoShorts.exe` tek başına çalışır; yardımcı scriptler exe'nin içine gömülüdür.

## Lisans

[MIT](LICENSE)
