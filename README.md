# AutoShorts 🎬

Uzun YouTube yayın kayıtlarından **tam otomatik dikey Shorts (1080x1920)** üreten masaüstü araç.

Yayın linkini yapıştırırsın, gerisini program yapar:

1. Yayını **video + otomatik altyazı + canlı chat kaydı** ile indirir (yt-dlp).
2. Google **Gemini** ile yayının hangi kısmının **sohbet**, hangisinin **oyun**, hangisinin **ara/bekleme ekranı**
   olduğunu ve her sahnede **kameraların nerede** olduğunu kendisi bulur. Elle kamera seçmek yok.
3. Her bölümden en komik/heyecanlı anları seçer. **Chat'in birden hızlandığı anlar** ipucu olarak kullanılır.
4. Her anı, kendi sahnesine uygun otomatik yerleşimle dikey videoya çevirir (oyunda kameralar üstte, oyun altta;
   sohbette kameralar alt alta) ve büyük sarı altyazılar ekler.
5. Her Short'a başlık, açıklama, etiket yazar ve **hangi YouTube kanalına gideceğini** belirler.

## Özellikler

- 🔗 YouTube linkinden indirme (altyazı ve chat dahil); bilgisayardaki video + `.sbv`/`.vtt` altyazı da desteklenir
- 🎥 Otomatik sahne tespiti: yayın içinde sohbet ↔ oyun arasında kaç kez geçilirse geçilsin
- 📷 Otomatik kamera tespiti (tek veya çok kameralı düzenler)
- 💬 Chat yoğunluğu ile komik an tespiti
- 📺 Çok kanallı yönlendirme: sohbet kısımları sohbet kanalına, oyunlar oyuna göre ilgili kanala
- 📝 Her Short için SEO uyumlu başlık, açıklama, etiketler ve puan (`.csv`)
- 🧠 Hafıza: Daha önce işlenen konular tekrar seçilmez
- 🏷️ İsteğe bağlı `logo.png` veya kanal yazısı filigranı

## 🚀 Hızlı Başlangıç (Python gerekmez)

1. [Releases](https://github.com/umitcakar/AutoShorts/releases/latest) sayfasından **AutoShorts.exe** dosyasını indir
   ve boş bir klasöre koy (ayarlar ve çıktılar bu klasöre kaydedilir).
2. FFmpeg'i kur: PowerShell'de `winget install Gyan.FFmpeg` (ya da `ffmpeg.exe` dosyasını exe'nin yanına koy).
3. `AutoShorts.exe`'yi çalıştır ve aşağıdaki [Kullanım](#kullanım) adımlarını izle.

> Windows "bilinmeyen yayıncı" uyarısı verirse **Ek bilgi → Yine de çalıştır**'a tıkla (exe imzalı değil).

## Gereksinimler

- Windows (Linux/macOS'ta da çalışması beklenir, ama Windows'ta test edildi)
- [FFmpeg](https://ffmpeg.org/download.html) (`ffmpeg -version` çalışmalı)
- Ücretsiz bir [Gemini API anahtarı](https://aistudio.google.com/app/apikey)
- Kaynak koddan çalıştırmak için Python 3.10+

## Kaynak Koddan Kurulum

```bash
git clone https://github.com/umitcakar/AutoShorts.git
cd AutoShorts
pip install -r requirements.txt
python arayuz.py
```

## Kullanım

1. **Gemini API Key** alanına anahtarını gir (ya da `GEMINI_API_KEY` ortam değişkenini ayarla).
2. **📺 Kanallar** butonuyla kanallarını tanımla:
   - **Sohbet / IRL**: oyun oynanmayan sohbet kısımları buraya gider.
   - **Belirli oyun(lar)**: oyun adlarını virgülle yaz (ör. `dark souls, elden ring`); bu oyunlar buraya gider.
   - **Diğer oyunlar**: hiçbir kanalla eşleşmeyen oyunlar buraya gider.
3. **Yayın linki** alanına YouTube yayınının linkini yapıştır.
4. **🚀 BAŞLAT**'a bas.

İlk çalıştırmada program, bulduğu kamera kutularını `kamera_kontrol.jpg` olarak kaydeder; bir göz atıp doğru
olduğundan emin olabilirsin. Sahne analizi `sahneler.json` dosyasına kaydedilir; aynı yayın tekrar işlenirse
yeniden yapılmaz (yeniden yapmak için bu dosyayı sil).

Çıktılar:

```
Projeler/<video_id>/
├── kaynak/                             # indirilen video, altyazı ve chat
├── Sohbet_Shorts/*.mp4
├── Oyun_Shorts/*.mp4
├── <video_id>_shorts_bilgileri.csv    # başlık, açıklama, etiketler, kanal, puan
├── sahneler.json                       # sahne çizelgesi ve kamera konumları
├── kamera_kontrol.jpg                  # bulunan kameraların kontrol görüntüsü
└── islenmis_konular_hafizasi.txt
```

### Logo

Program klasörüne bir `logo.png` koyarsan videolara logo olarak eklenir. Yoksa ve **Kanal yazısı** doluysa,
logonun yerine o yazı yazılır.

## Ayarlar

Tüm ayarlar `ayarlar.json` dosyasında tutulur (arayüz bunu otomatik oluşturur). Örnek için
[`ayarlar.example.json`](ayarlar.example.json) dosyasına bak. Arayüzde olmayan ek ayar:

| Anahtar | Açıklama |
|---|---|
| `kelime_duzeltmeler` | Otomatik altyazıda sık yanlış yazılan kelimeler için `{"yanlis": "dogru"}` düzeltmeleri |

> ⚠️ `ayarlar.json` API anahtarını ve kanal adlarını içerir; `.gitignore`'da listelenmiştir. Kimseyle paylaşma.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `arayuz.py` | PyQt5 arayüzü |
| `uretici.py` | Ana akış: indirme → sahne analizi → an seçimi → render |
| `indir.py` | yt-dlp ile yayın, altyazı ve chat indirme |
| `sahne.py` | Sohbet/oyun/ara sahnelerini ve kamera konumlarını bulma |
| `ortak.py` | Altyazı okuma, Gemini an seçimi, kanal seçimi, yardımcılar |

## .exe Oluşturma (isteğe bağlı)

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name AutoShorts --hidden-import uretici --hidden-import ortak --hidden-import sahne --hidden-import indir --collect-submodules google.genai --exclude-module google.genai.tests --collect-submodules yt_dlp arayuz.py
```

Oluşan `dist/AutoShorts.exe` tek başına çalışır; yardımcı scriptler exe'nin içine gömülüdür.

## Lisans

[MIT](LICENSE)
