"""Yayın kaydında sohbet / oyun / ara sahnelerini ve kamera yerlerini otomatik bulur.

Akış:
  1. Her `aralik` saniyede bir küçük kare alınır (sadece anahtar kareler çözülür, hızlıdır).
  2. Kareler toplu halde Gemini'ye gönderilir: her kare için sahne türü + oyun adı.
  3. Sonuçlar yumuşatılıp [bas, bit, sahne, oyun] parçalarına dönüştürülür.
  4. Her sahne türü için Gemini birkaç farklı karede kamera kutularını bulur; kutuların medyanı
     "sahne profili" olarak kaydedilir.
"""
import os, json, glob, shutil, subprocess, collections
import numpy as np
import cv2

SAHNELER = ("sohbet", "oyun", "ara")


def _ffmpeg():
    return os.path.abspath("ffmpeg.exe") if os.path.exists("ffmpeg.exe") else "ffmpeg"


def video_suresi(video):
    cap = cv2.VideoCapture(video)
    n, fps = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS) or 30
    cap.release()
    return n / fps if n > 0 else 0


def ornek_kareler(video, klasor, aralik=30, genislik=512):
    """Her `aralik` saniyede bir kare çıkarır. [(saniye, dosya), ...] döndürür."""
    if os.path.isdir(klasor):
        shutil.rmtree(klasor)
    os.makedirs(klasor)
    subprocess.run([_ffmpeg(), "-nostdin", "-loglevel", "error", "-skip_frame", "nokey", "-i", video,
                    "-vf", f"fps=1/{aralik},scale={genislik}:-2", "-q:v", "5", "-fps_mode", "vfr",
                    os.path.join(klasor, "%05d.jpg")], check=True)
    dosyalar = sorted(glob.glob(os.path.join(klasor, "*.jpg")))
    return [(i * aralik, d) for i, d in enumerate(dosyalar)]


def kare_al(video, saniye):
    cap = cv2.VideoCapture(video)
    cap.set(cv2.CAP_PROP_POS_MSEC, saniye * 1000)
    ok, kare = cap.read()
    cap.release()
    return kare if ok else None


def _json_iste(client, model, parcalar, deneme=5, dusuk_cozunurluk=False, sema=None):
    import re, time
    from google.genai import types
    ayar = dict(response_mime_type="application/json", temperature=0)
    if sema:
        ayar["response_schema"] = sema
    if dusuk_cozunurluk:
        ayar["media_resolution"] = types.MediaResolution.MEDIA_RESOLUTION_LOW
    son_hata = None
    for _ in range(deneme):
        try:
            r = client.models.generate_content(model=model, contents=parcalar,
                                               config=types.GenerateContentConfig(**ayar))
            return json.loads(r.text)
        except Exception as e:
            son_hata = e
            metin = str(e)
            if "API_KEY_INVALID" in metin:
                break
            if "RESOURCE_EXHAUSTED" in metin or "429" in metin:
                m = re.search(r"retry in ([0-9.]+)s", metin)
                bekle = float(m.group(1)) + 2 if m else 30
                print(f"[UYARI] Gemini kota sinirina takildi, {int(bekle)} sn bekleniyor...")
                time.sleep(bekle)
    raise son_hata


SINIF_SEMASI = {"type": "array", "items": {"type": "object", "properties": {
    "kare": {"type": "integer"}, "sahne": {"type": "string", "enum": list(SAHNELER)},
    "oyun": {"type": "string", "nullable": True}}, "required": ["kare", "sahne"]}}


def kareleri_siniflandir(client, model, kareler, video_basligi="", paket=30):
    """Her kare için {"sahne": ..., "oyun": ...} döndürür."""
    from google.genai import types
    sonuc = []
    for i in range(0, len(kareler), paket):
        grup = kareler[i:i + paket]
        parcalar = []
        for no, (sn, dosya) in enumerate(grup):
            parcalar.append(f"KARE {no} (saniye {sn}):")
            with open(dosya, "rb") as f:
                parcalar.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
        parcalar.append(f"""Yukarıdaki kareler bir canlı yayın kaydından alındı. Yayın başlığı: "{video_basligi}".
Her kare için sahne türünü belirle:
- "sohbet": oyun ekranı yok, yayıncılar kamerada konuşuyor (kameralar büyük, arka plan sabit grafik olabilir).
- "oyun": ekranın büyük kısmında bir oyun görüntüsü var (kameralar küçük köşede olabilir).
- "ara": yayın başlıyor/ara/bitiş ekranı, siyah ekran, menü veya yükleme ekranı.
"oyun" ise oyunun tam adını yaz (yayın başlığını da dikkate al), değilse null.
Sadece JSON dizi döndür: [{{"kare": 0, "sahne": "oyun", "oyun": "Grand Theft Auto: Vice City"}}, ...]""")
        cevap = _json_iste(client, model, parcalar, dusuk_cozunurluk=True, sema=SINIF_SEMASI)
        harita = {int(c.get("kare", -1)): c for c in cevap if isinstance(c, dict)}
        for no in range(len(grup)):
            c = harita.get(no, {})
            sahne = c.get("sahne") if c.get("sahne") in SAHNELER else "ara"
            sonuc.append({"sahne": sahne, "oyun": c.get("oyun") if sahne == "oyun" else None})
        print(f"[BILGI] Sahne analizi: {min(i + paket, len(kareler))}/{len(kareler)} kare")
    return sonuc


def zaman_cizelgesi(kareler, siniflar, aralik, toplam_sure):
    """Kare sınıflarını yumuşatıp birleşik parçalara çevirir."""
    etiketler = [s["sahne"] for s in siniflar]
    # Tek karelik sapmaları düzelt (A B A -> A A A)
    for i in range(1, len(etiketler) - 1):
        if etiketler[i - 1] == etiketler[i + 1] != etiketler[i]:
            etiketler[i] = etiketler[i - 1]

    parcalar = []
    for i, ((sn, _), etiket) in enumerate(zip(kareler, etiketler)):
        if parcalar and parcalar[-1]["sahne"] == etiket:
            parcalar[-1]["_oyunlar"].append(siniflar[i]["oyun"])
            continue
        if parcalar:
            parcalar[-1]["bit"] = max(parcalar[-1]["bas"], sn - aralik / 2)
        parcalar.append({"bas": max(0, sn - aralik / 2) if parcalar else 0, "sahne": etiket,
                         "_oyunlar": [siniflar[i]["oyun"]]})
    if parcalar:
        parcalar[-1]["bit"] = toplam_sure or (kareler[-1][0] + aralik)

    for p in parcalar:
        oylar = collections.Counter(o for o in p.pop("_oyunlar") if o)
        p["oyun"] = oylar.most_common(1)[0][0] if oylar else None
    return parcalar


KUTU_SEMASI = {"type": "object", "properties": {
    "kameralar": {"type": "array", "items": {"type": "object", "properties": {
        "box_2d": {"type": "array", "items": {"type": "integer"}}}, "required": ["box_2d"]}},
    "oyun_alani": {"type": "array", "items": {"type": "integer"}, "nullable": True}},
    "required": ["kameralar"]}

KUTU_SORUSU = """This is a frame from a live stream recording. Streamer webcam feeds are shown as rectangular video
windows overlaid on the screen (often with a decorative border).
Return the bounding box of EACH WEBCAM VIDEO WINDOW: the full rectangle of the camera video including the
room/background visible in it, NOT just the person's face, and excluding the decorative border.
Also return oyun_alani = the gameplay area if gameplay is visible, otherwise null.
Coordinates are [ymin, xmin, ymax, xmax] normalized to 0-1000."""


def _kareden_kutular(client, model, kare):
    from google.genai import types
    H, W = kare.shape[:2]
    ok, jpg = cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, 90])
    cevap = _json_iste(client, model, [types.Part.from_bytes(data=jpg.tobytes(), mime_type="image/jpeg"), KUTU_SORUSU],
                       sema=KUTU_SEMASI)

    def piksel(b):
        if not (isinstance(b, list) and len(b) == 4):
            return None
        y0, x0, y1, x1 = [int(v) for v in b]
        return [x0 * W // 1000, y0 * H // 1000, x1 * W // 1000, y1 * H // 1000]

    kameralar = [piksel(k.get("box_2d")) for k in cevap.get("kameralar", [])]
    kameralar = [k for k in kameralar if k and (k[2] - k[0]) > W * 0.05 and (k[3] - k[1]) > H * 0.05]
    return sorted(kameralar, key=lambda k: (k[0] // 50, k[1])), piksel(cevap.get("oyun_alani"))


def sahne_profili_cikar(client, model, video, saniyeler, sahne, ornek_sayisi=3, ic_bosluk=0.03):
    """Bir sahne türündeki kamera (ve oyun) alanlarını piksel olarak bulur.

    Birkaç farklı karede ayrı ayrı sorulur, kamera sayısında çoğunluğa uyan sonuçların
    koordinat medyanı alınır.
    """
    adim = max(1, len(saniyeler) // ornek_sayisi)
    sonuclar = []
    for sn in saniyeler[adim // 2::adim][:ornek_sayisi]:
        kare = kare_al(video, sn)
        if kare is not None:
            sonuclar.append(_kareden_kutular(client, model, kare))
    if not sonuclar:
        return None
    H, W = kare.shape[:2]

    sayi = collections.Counter(len(k) for k, _ in sonuclar).most_common(1)[0][0]
    uyanlar = [k for k, _ in sonuclar if len(k) == sayi]
    kameralar = []
    for i in range(sayi):
        x0, y0, x1, y1 = [int(np.median([k[i][j] for k in uyanlar])) for j in range(4)]
        # Gemini kutusu genelde dekoratif çerçeveyi de içerir; biraz içeri çekerek çerçeveyi dışarıda bırak
        ix, iy = int((x1 - x0) * ic_bosluk), int((y1 - y0) * ic_bosluk)
        x0, y0, x1, y1 = x0 + ix, y0 + iy, x1 - ix, y1 - iy
        kameralar.append({"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0})

    oyun = None
    if sahne == "oyun":
        oyunlar = [o for _, o in sonuclar if o]
        x0, y0, x1, y1 = [int(np.median([o[j] for o in oyunlar])) for j in range(4)] if oyunlar else [0, 0, W, H]
        oyun = {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}
    return {"kaynak_boyut": [W, H], "kameralar": kameralar, "oyun_alani": oyun}


def sahneleri_analiz_et(client, model, video, calisma_klasoru, video_basligi="", aralik=30):
    """Tam analiz: zaman çizelgesi + her sahne türü için profil. Sonucu JSON olarak kaydeder."""
    cikti = os.path.join(calisma_klasoru, "sahneler.json")
    if os.path.exists(cikti):
        print("[BILGI] Kayitli sahne analizi kullaniliyor (yeniden yapmak icin sahneler.json'u silin).")
        with open(cikti, encoding="utf-8") as f:
            return json.load(f)

    print("[BILGI] Sahne tespiti icin kareler aliniyor...")
    kare_klasoru = os.path.join(calisma_klasoru, "ornek_kareler")
    ara_kayit = os.path.join(calisma_klasoru, "kare_siniflari.json")
    if os.path.exists(ara_kayit) and os.path.isdir(kare_klasoru):
        with open(ara_kayit, encoding="utf-8") as f:
            kareler, siniflar = json.load(f)
    else:
        kareler = ornek_kareler(video, kare_klasoru, aralik)
        siniflar = kareleri_siniflandir(client, model, kareler, video_basligi)
        with open(ara_kayit, "w", encoding="utf-8") as f:
            json.dump([kareler, siniflar], f, ensure_ascii=False)
    cizelge = zaman_cizelgesi(kareler, siniflar, aralik, video_suresi(video))

    profiller = {}
    for sahne in ("sohbet", "oyun"):
        ilgili = [sn for (sn, _), s in zip(kareler, siniflar) if s["sahne"] == sahne]
        if not ilgili:
            continue
        secilen = ilgili[:: max(1, len(ilgili) // 15)][:15]
        profil = sahne_profili_cikar(client, model, video, secilen, sahne)
        if profil:
            profiller[sahne] = profil
            print(f"[BILGI] {sahne} sahnesi: {len(profil['kameralar'])} kamera bulundu.")

    sonuc = {"aralik": aralik, "cizelge": cizelge, "profiller": profiller}
    with open(cikti, "w", encoding="utf-8") as f:
        json.dump(sonuc, f, indent=2, ensure_ascii=False)
    shutil.rmtree(kare_klasoru, ignore_errors=True)
    if os.path.exists(ara_kayit):
        os.remove(ara_kayit)
    return sonuc


def sahne_bul(cizelge, bas, bit):
    """[bas, bit] aralığının tamamen içinde kaldığı parçayı döndürür; sahne değişimini kesiyorsa None."""
    for p in cizelge:
        if p["bas"] <= bas and bit <= p["bit"]:
            return p
    return None


def onizleme_ciz(video, analiz, dosya):
    """Bulunan kamera kutularını gösteren kontrol görüntüsü kaydeder."""
    resimler = []
    for sahne, profil in analiz["profiller"].items():
        p = next((c for c in analiz["cizelge"] if c["sahne"] == sahne), None)
        kare = kare_al(video, (p["bas"] + p["bit"]) / 2) if p else None
        if kare is None:
            continue
        for k in profil["kameralar"]:
            cv2.rectangle(kare, (k["x"], k["y"]), (k["x"] + k["w"], k["y"] + k["h"]), (0, 255, 0), 3)
        if profil.get("oyun_alani"):
            o = profil["oyun_alani"]
            cv2.rectangle(kare, (o["x"], o["y"]), (o["x"] + o["w"], o["y"] + o["h"]), (255, 0, 255), 2)
        cv2.putText(kare, sahne.upper(), (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 3)
        resimler.append(cv2.resize(kare, (960, int(960 * kare.shape[0] / kare.shape[1]))))
    if resimler:
        cv2.imwrite(dosya, np.vstack(resimler))
