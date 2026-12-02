"""Uzun yayından otomatik dikey (1080x1920) Shorts üretir.

1. YouTube linki verilirse yayın; video + otomatik altyazı + canlı chat kaydıyla indirilir.
2. Sahne analizi: sohbet / oyun / ara kısımları ve her sahnedeki kamera yerleri otomatik bulunur.
3. Gemini her bölümden en iyi anları seçer (chat'in hızlandığı anlar ipucu olarak verilir).
4. Her an, kendi sahnesine uygun otomatik yerleşimle render edilir ve yükleneceği kanal atanır.
"""
import os, re, sys, hashlib, subprocess
from ortak import (calisma_klasorune_gec, ayarlari_yukle, api_anahtari, altyazi_oku, dosya_adi_temizle,
                   ass_altyazi_hazirla, kanal_yazisi_ass_hazirla, anlari_bul, kanal_sec, metadata_csv_ekle)

calisma_klasorune_gec()
ayarlar = ayarlari_yukle()

KAYNAK = (ayarlar.get("kaynak") or ayarlar.get("video_yolu") or "").strip()
AI_MODEL = ayarlar.get("ai_model", "gemini-2.5-flash")
KANAL_YAZISI = ayarlar.get("kanal_yazisi", "")
KANAL_ETIKETLERI = ayarlar.get("kanal_etiketleri", "")
KELIME_DUZELTMELER = ayarlar.get("kelime_duzeltmeler", {})
KESIT_SAYISI = int(ayarlar.get("kesit_sayisi", 8))
KANALLAR = ayarlar.get("kanallar", [])
LINK_MI = KAYNAK.startswith(("http://", "https://"))
FFMPEG = os.path.abspath("ffmpeg.exe") if os.path.exists("ffmpeg.exe") else "ffmpeg"


def proje_adi():
    if LINK_MI:
        m = re.search(r"(?:v=|youtu\.be/|/live/|/shorts/)([\w-]{11})", KAYNAK)
        return m.group(1) if m else hashlib.md5(KAYNAK.encode()).hexdigest()[:11]
    ad = os.path.splitext(os.path.basename(KAYNAK))[0]
    return ad.encode("ascii", "ignore").decode("ascii").strip() or "PROJE"


def cift(x):
    return max(2, int(round(x / 2)) * 2)


def otomatik_duzen(profil, sahne):
    """Sahne profiline göre 1080x1920 tuval yerleşimi.

    Döndürür: (katmanlar=[(kaynak_kutu, hedef_kutu)], altyazi_y, logo_kutu)
    kutular {"x","y","w","h"}; hedef kutularda w/h çift sayıdır.
    """
    W, H = profil["kaynak_boyut"]
    kameralar = profil["kameralar"]
    katmanlar = []

    if sahne == "sohbet" or not profil.get("oyun_alani"):
        kaynaklar = kameralar or [{"x": 0, "y": 0, "w": W, "h": H}]
        yukseklikler = [1080 * k["h"] / k["w"] for k in kaynaklar]
        toplam = sum(yukseklikler)
        olcek = min(1.0, 1300 / toplam)
        genislik = 1080 * olcek
        y = max(80, (1920 - toplam * olcek - 300) / 2)
        y0 = y
        dikisler = []
        for k, h in zip(kaynaklar, yukseklikler):
            katmanlar.append((k, {"x": cift((1080 - genislik) / 2), "y": cift(y), "w": cift(genislik), "h": cift(h * olcek)}))
            y += h * olcek
            dikisler.append(y)
        dikis = dikisler[0] if len(dikisler) > 1 else y0
        return katmanlar, int(y + 240), {"x": 390, "y": int(dikis - 50), "w": 300, "h": 100}

    # Oyun sahnesi: kameralar üstte yan yana, oyun altta
    oyun = dict(profil["oyun_alani"])
    if kameralar:
        sol = [k for k in kameralar if k["x"] + k["w"] < W * 0.35]
        sag = [k for k in kameralar if k["x"] > W * 0.65]
        # Kameralar bir kenarda dikey sütun halindeyse, o sütunu oyun görüntüsünden kes (kameralar iki kez görünmesin)
        if sol and len(sol) == len(kameralar):
            kes = max(k["x"] + k["w"] for k in sol) + 4
            oyun["w"] -= kes - oyun["x"]
            oyun["x"] = kes
        elif sag and len(sag) == len(kameralar):
            oyun["w"] = min(k["x"] for k in sag) - 4 - oyun["x"]

    n = max(1, len(kameralar))
    kam_g = 1080 / n if n > 1 else 720
    kam_h = max((kam_g * k["h"] / k["w"] for k in kameralar), default=0)
    # Oyunu dikey ekranda daha büyük göstermek için yanlardan kırp (en fazla %40), alttaki boşluğu doldur
    hedef_h = 1920 - 100 - kam_h - 380
    oyun_h = min(hedef_h, 1080 * oyun["h"] / (oyun["w"] * 0.6))
    oyun_h = max(oyun_h, 1080 * oyun["h"] / oyun["w"])
    yeni_w = oyun["h"] * 1080 / oyun_h
    if yeni_w < oyun["w"]:
        oyun["x"] += int((oyun["w"] - yeni_w) / 2)
        oyun["w"] = int(yeni_w)
    y0 = max(60, (1920 - kam_h - oyun_h - 330) / 2)
    for i, k in enumerate(kameralar):
        x = (1080 - kam_g) / 2 if n == 1 else i * kam_g
        katmanlar.append((k, {"x": cift(x), "y": cift(y0), "w": cift(kam_g), "h": cift(kam_h)}))
    katmanlar.insert(0, (oyun, {"x": 0, "y": cift(y0 + kam_h), "w": 1080, "h": cift(oyun_h)}))
    return katmanlar, int(y0 + kam_h + oyun_h + 200), {"x": 390, "y": int(y0 + kam_h - 50), "w": 300, "h": 100}


def filtre_olustur(katmanlar, logo, has_logo, ass_ana, ass_kanal):
    parcalar = ["[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:2[bg]"]
    onceki = "bg"
    for i, (k, h) in enumerate(katmanlar):
        parcalar.append(f"[0:v]crop={cift(k['w'])}:{cift(k['h'])}:{k['x']}:{k['y']},scale={h['w']}:{h['h']}[k{i}]")
        parcalar.append(f"[{onceki}][k{i}]overlay={h['x']}:{h['y']}[v{i}]")
        onceki = f"v{i}"
    if has_logo:
        parcalar.append(f"[1:v]scale={logo['w']}:{logo['h']}[logo]")
        parcalar.append(f"[{onceki}][logo]overlay={logo['x']}:{logo['y']}[vl]")
        onceki = "vl"
    elif KANAL_YAZISI:
        kanal_yazisi_ass_hazirla(ass_kanal, KANAL_YAZISI, logo["x"], logo["y"])
        parcalar.append(f"[{onceki}]subtitles='{ass_kanal}'[vl]")
        onceki = "vl"
    parcalar.append(f"[{onceki}]subtitles='{ass_ana}'[out]")
    return "; ".join(parcalar)


def main():
    if not KAYNAK:
        print("[HATA] Kaynak secilmedi: arayuzden YouTube linki girin veya video dosyasi secin.")
        return 1

    from google import genai
    import sahne as sahne_modulu
    from indir import yayini_indir, chat_yogunlugu, ses_yogunlugu

    proje = proje_adi()
    proje_klasoru = os.path.join("Projeler", proje)
    for d in ["", "Oyun_Shorts", "Sohbet_Shorts", "temp_subs"]:
        os.makedirs(os.path.join(proje_klasoru, d), exist_ok=True)
    print(f"\n--- ICERIK FABRIKASI ({proje}) BASLATILDI ---")

    video_basligi, chat = "", None
    if LINK_MI:
        kaynak = yayini_indir(KAYNAK, os.path.join(proje_klasoru, "kaynak"))
        video, altyazi, chat, video_basligi = kaynak["video"], kaynak["altyazi"], kaynak["chat"], kaynak["baslik"]
        print(f"[BILGI] Yayin: {video_basligi}")
        if not chat:
            print("[UYARI] Chat kaydi bulunamadi, sadece altyazi ile analiz yapilacak.")
    else:
        video, altyazi = KAYNAK, ayarlar.get("altyazi_yolu") or None
        video_basligi = ayarlar.get("oyun_adi", "")

    if not os.path.exists(video):
        print(f"[HATA] Video bulunamadi: {video}")
        return 1
    if altyazi and os.path.exists(altyazi):
        segments_list = altyazi_oku(altyazi, KELIME_DUZELTMELER)
    else:
        from desifre import desifre_et
        segments_list = desifre_et(video, os.path.join(proje_klasoru, "desifre.json"), KELIME_DUZELTMELER,
                                   ipucu=video_basligi)
    print(f"[BILGI] Altyazi okundu: {len(segments_list)} satir.")
    if not segments_list:
        print("[HATA] Altyazi dosyasindan hic satir okunamadi.")
        return 1

    client = genai.Client(api_key=api_anahtari(ayarlar))
    analiz = sahne_modulu.sahneleri_analiz_et(client, AI_MODEL, video, proje_klasoru, video_basligi)
    for p in analiz["cizelge"]:
        print(f"[SAHNE] {int(p['bas'] // 60):>4}-{int(p['bit'] // 60):<4} dk  {p['sahne']:<6} {p['oyun'] or ''}")
    sahne_modulu.onizleme_ciz(video, analiz, os.path.join(proje_klasoru, "kamera_kontrol.jpg"))
    print(f"[BILGI] Kamera kutularini kontrol etmek icin: {os.path.abspath(os.path.join(proje_klasoru, 'kamera_kontrol.jpg'))}")

    gecmis_dosyasi = os.path.join(proje_klasoru, "islenmis_konular_hafizasi.txt")
    gecmis = "Yok"
    if os.path.exists(gecmis_dosyasi):
        with open(gecmis_dosyasi, "r", encoding="utf-8") as f:
            gecmis = f.read().strip() or "Yok"

    print(f"[BILGI] Gemini en iyi anlari ariyor ({AI_MODEL})...")
    try:
        secilen_anlar = anlari_bul(client, AI_MODEL, segments_list, analiz["cizelge"], gecmis, KANAL_ETIKETLERI,
                                   KESIT_SAYISI, video_basligi, chat_yogunlugu(chat),
                                   ses_yogunlugu=ses_yogunlugu(video, FFMPEG))
    except Exception as e:
        print(f"[HATA] (Yapay Zeka): {e}")
        return 1
    print(f"[BILGI] {len(secilen_anlar)} kesit secildi, render basliyor.")

    from tqdm import tqdm
    has_logo = os.path.exists("logo.png")
    ass_kanal = os.path.join(proje_klasoru, "temp_subs", "kanal.ass").replace("\\", "/")
    ass_ana = os.path.join(proje_klasoru, "temp_subs", "main.ass").replace("\\", "/")
    metadata_file = os.path.join(proje_klasoru, f"{proje}_shorts_bilgileri.csv")

    with open(gecmis_dosyasi, "a", encoding="utf-8") as f_hafiza:
        for an in tqdm(secilen_anlar, desc="Render Asamasi"):
            profil = analiz["profiller"].get(an["sahne"])
            if not profil:
                continue
            bas = max(0, an["baslangic"] - 1.0)
            bit = an["bitis"] + 1.0
            kategori = "Sohbet" if an["sahne"] == "sohbet" else "Oyun"
            an["kanal"] = kanal_sec(KANALLAR, an["sahne"], an.get("oyun"))
            dosya_ismi = f"{dosya_adi_temizle(an['baslik'])}.mp4"
            cikti = os.path.join(proje_klasoru, f"{kategori}_Shorts", dosya_ismi)

            katmanlar, altyazi_y, logo = otomatik_duzen(profil, an["sahne"])
            ass_altyazi_hazirla(segments_list, bas, bit, ass_ana, altyazi_y)
            f_comp = filtre_olustur(katmanlar, logo, has_logo, ass_ana, ass_kanal)
            input_args = ["-i", video] + (["-i", "logo.png"] if has_logo else [])

            subprocess.run([FFMPEG, "-nostdin", "-ss", str(bas)] + input_args +
                           ["-t", str(bit - bas), "-filter_complex", f_comp, "-map", "[out]", "-map", "0:a?",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "160k",
                            "-y", cikti, "-loglevel", "error"], check=True)

            f_hafiza.write(f"- Konu: {an.get('konu_ozeti', '')} (Saniye: {bas:.0f}-{bit:.0f})\n")
            metadata_csv_ekle(metadata_file, kategori, dosya_ismi, an, an.get("oyun") or "")

    print(f"[BILGI] Bitti. Ciktilar: {os.path.abspath(proje_klasoru)}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
