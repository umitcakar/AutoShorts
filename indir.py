"""YouTube yayınını video + otomatik altyazı + canlı sohbet (chat) kaydıyla birlikte indirir (yt-dlp)."""
import os, json, glob


def yayini_indir(url, klasor, dil="tr"):
    """İndirilen dosyaların yollarını döndürür: {"video", "altyazi", "chat", "baslik", "aciklama"}."""
    os.makedirs(klasor, exist_ok=True)
    bilgi_dosyasi = os.path.join(klasor, "kaynak.info.json")
    sablon = os.path.join(klasor, "kaynak.%(ext)s")

    if not glob.glob(os.path.join(klasor, "kaynak.mp4")):
        print("[BILGI] Yayin indiriliyor (uzun yayinlarda biraz surer)...")
        import yt_dlp
        ayarlar = {
            "outtmpl": sablon, "noplaylist": True, "writeinfojson": True,
            "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b", "merge_output_format": "mp4",
            "writesubtitles": True, "writeautomaticsub": True,
            "subtitleslangs": [f"{dil}.*", dil, "live_chat"], "subtitlesformat": "json3/vtt/best",
            "quiet": True, "noprogress": True, "retries": 10, "fragment_retries": 10,
        }
        if os.path.exists("ffmpeg.exe"):
            ayarlar["ffmpeg_location"] = os.path.abspath("ffmpeg.exe")
        # YouTube artık bir JavaScript çalıştırıcısı istiyor (deno veya node); hangisi kuruluysa kullan
        import shutil
        calistiricilar = {ad: {} for ad in ("deno", "node") if shutil.which(ad)}
        if calistiricilar:
            ayarlar["js_runtimes"] = calistiricilar
            ayarlar["remote_components"] = ["ejs:github"]
        else:
            print("[UYARI] Deno/Node.js bulunamadi; YouTube indirmesi basarisiz olursa 'winget install DenoLand.Deno' ile kurun.")
        with yt_dlp.YoutubeDL(ayarlar) as ydl:
            ydl.download([url])
        if not os.path.exists(os.path.join(klasor, "kaynak.mp4")):
            raise RuntimeError("Yayin indirilemedi. yt-dlp'yi guncelleyin: pip install -U yt-dlp")
    else:
        print("[BILGI] Yayin daha once indirilmis, tekrar indirilmiyor.")

    bilgi = {}
    if os.path.exists(bilgi_dosyasi):
        with open(bilgi_dosyasi, encoding="utf-8") as f:
            bilgi = json.load(f)

    altyazilar = sorted(glob.glob(os.path.join(klasor, f"kaynak.{dil}*.json3")) +
                        glob.glob(os.path.join(klasor, f"kaynak.{dil}*.vtt")))
    chat = glob.glob(os.path.join(klasor, "kaynak.live_chat.json"))
    return {
        "video": os.path.join(klasor, "kaynak.mp4"),
        "altyazi": altyazilar[0] if altyazilar else None,
        "chat": chat[0] if chat else None,
        "baslik": bilgi.get("title", ""),
        "aciklama": bilgi.get("description", ""),
    }


def ses_yogunlugu(video, ffmpeg="ffmpeg", pencere=10):
    """Her `pencere` saniyedeki ses yüksekliği (RMS, 0-1000 ölçekli): {saniye_baslangici: deger}.
    Sesin ani yükseldiği yerler çoğu zaman bağırma/kahkaha anlarıdır."""
    import subprocess
    import numpy as np
    oran = 8000
    blok = oran * pencere * 2  # 16-bit mono
    sonuc = {}
    p = subprocess.Popen([ffmpeg, "-nostdin", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", str(oran),
                          "-f", "s16le", "-"], stdout=subprocess.PIPE)
    sn = 0
    while True:
        veri = p.stdout.read(blok)
        if len(veri) < 2:
            break
        ornek = np.frombuffer(veri[: len(veri) // 2 * 2], dtype=np.int16).astype(np.float32)
        sonuc[sn] = int(np.sqrt(np.mean(ornek ** 2)) / 32.768)
        sn += pencere
    p.wait()
    return sonuc


def chat_yogunlugu(chat_dosyasi, pencere=10):
    """Canlı sohbet kaydından her `pencere` saniyedeki mesaj sayısını döndürür: {saniye_baslangici: adet}."""
    sayac = {}
    if not chat_dosyasi or not os.path.exists(chat_dosyasi):
        return sayac
    with open(chat_dosyasi, encoding="utf-8") as f:
        for satir in f:
            try:
                olay = json.loads(satir)
                ms = int(olay["replayChatItemAction"]["videoOffsetTimeMsec"])
            except (ValueError, KeyError, TypeError):
                continue
            kova = (ms // 1000) // pencere * pencere
            sayac[kova] = sayac.get(kova, 0) + 1
    return sayac
