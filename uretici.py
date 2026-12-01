"""Uzun yayın videosundan, altyazı + Gemini analizi ile dikey (1080x1920) Shorts üretir.

ayarlar.json içindeki "kamera_modu" değerine göre tek veya çift kamera düzeni kullanılır.
"""
import os, sys, subprocess
from ortak import (calisma_klasorune_gec, ayarlari_yukle, api_anahtari, zamani_saniyeye_cevir, sbv_oku,
                   dosya_adi_temizle, ass_altyazi_hazirla, kanal_yazisi_ass_hazirla, saatlik_gemini_analizi,
                   metadata_csv_ekle)

calisma_klasorune_gec()
ayarlar = ayarlari_yukle()

GIRIS_VIDEOSU = ayarlar["video_yolu"]
ALTYAZI_YOLU = ayarlar.get("altyazi_yolu", "captions.sbv")
OYUN_ADI = ayarlar.get("oyun_adi", "")
SOHBET_BITIS = ayarlar.get("sohbet_bitis", "0")
AI_MODEL = ayarlar.get("ai_model", "gemini-2.5-flash")
TEK_KAMERA = str(ayarlar.get("kamera_modu", "2")) == "1"
KANAL_YAZISI = ayarlar.get("kanal_yazisi", "")
KANAL_ETIKETLERI = ayarlar.get("kanal_etiketleri", "")
KELIME_DUZELTMELER = ayarlar.get("kelime_duzeltmeler", {})
KESIT_SAYISI = int(ayarlar.get("kesit_sayisi", 8))

PROJE_ADI = os.path.splitext(os.path.basename(GIRIS_VIDEOSU))[0].encode('ascii', 'ignore').decode('ascii').strip() or "PROJE"
PROJE_KLASORU = os.path.join("Projeler", PROJE_ADI)
for d in ["", "Oyun_Shorts", "Sohbet_Shorts", "temp_subs"]:
    os.makedirs(os.path.join(PROJE_KLASORU, d), exist_ok=True)

METADATA_FILE = os.path.join(PROJE_KLASORU, f"{PROJE_ADI}_shorts_bilgileri.csv")
GECMIS_ANLAR_DOSYASI = os.path.join(PROJE_KLASORU, "islenmis_konular_hafizasi.txt")
FFMPEG = os.path.abspath("ffmpeg.exe") if os.path.exists("ffmpeg.exe") else "ffmpeg"


def kutu(on_ek, ad, varsayilan):
    """Arayüzün layout editöründe kaydedilen hedef kutuyu (x, y, w, h) okur."""
    return [int(ayarlar.get(f"{on_ek}{ad}_{k}", v)) for k, v in zip("xywh", varsayilan)]


def kaynak_kirpma(kategori):
    """Orijinal videodan kesilecek kamera bölgeleri: [(w, h, x, y), ...]"""
    if TEK_KAMERA:
        c = ayarlar.get("koordinatlar_1cam", {})
        p = "S_" if kategori == "Sohbet" else "O_"
        return [tuple(c.get(p + k, 0) for k in ("W", "H", "X", "Y"))]
    c = ayarlar.get("koordinatlar_2cam", {})
    p = "S_" if kategori == "Sohbet" else "O_"
    return [tuple(c.get(f"{p}K{i}_{k}", 0) for k in ("W", "H", "X", "Y")) for i in (1, 2)]


def duzen(kategori):
    """Hedef 1080x1920 tuval üzerindeki yerleşim."""
    sohbet = kategori == "Sohbet"
    if TEK_KAMERA:
        on_ek = "tek_sohbet_" if sohbet else "tek_oyun_"
        kameralar = [kutu(on_ek, "cam1", (0, 350, 1080, 600) if sohbet else (270, 0, 540, 350))]
    else:
        on_ek = "sohbet_" if sohbet else "oyun_"
        kameralar = [kutu(on_ek, "cam1", (0, 0, 1080, 600) if sohbet else (0, 0, 540, 350)),
                     kutu(on_ek, "cam2", (0, 600, 1080, 600) if sohbet else (540, 0, 540, 350))]
    oyun = None if sohbet else kutu(on_ek, "oyun", (0, 350, 1080, 608))
    logo = kutu(on_ek, "logo", (390, 200 if sohbet else 20, 300, 100))
    altyazi_y = int(ayarlar.get(f"{on_ek}altyazi_y", 1300 if sohbet else 1000))
    return kameralar, oyun, logo, altyazi_y


def filtre_olustur(kategori, has_logo, ass_ana, ass_kanal):
    kameralar, oyun, logo, _ = duzen(kategori)
    kirpmalar = kaynak_kirpma(kategori)
    parcalar = ["[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:2[bg]"]

    katmanlar = []
    for (kw, kh, kx, ky), (x, y, w, h) in zip(kirpmalar, kameralar):
        katmanlar.append((f"crop={kw}:{kh}:{kx}:{ky},scale={w}:{h}", x, y))
    if oyun:
        x, y, w, h = oyun
        oyun_katmani = (f"scale={w}:{h}", x, y)
        # Tek kamerada kamera oyunun üstünde, çift kamerada oyun kameraların üstünde durur.
        katmanlar = [oyun_katmani] + katmanlar if TEK_KAMERA else katmanlar + [oyun_katmani]

    onceki = "bg"
    for i, (filtre, x, y) in enumerate(katmanlar):
        parcalar.append(f"[0:v]{filtre}[k{i}]")
        parcalar.append(f"[{onceki}][k{i}]overlay={x}:{y}[v{i}]")
        onceki = f"v{i}"

    lx, ly, lw, lh = logo
    if has_logo:
        parcalar.append(f"[1:v]scale={lw}:{lh}[logo]")
        parcalar.append(f"[{onceki}][logo]overlay={lx}:{ly}[vl]")
        onceki = "vl"
    elif KANAL_YAZISI:
        kanal_yazisi_ass_hazirla(ass_kanal, KANAL_YAZISI, lx, ly)
        parcalar.append(f"[{onceki}]subtitles='{ass_kanal}'[vl]")
        onceki = "vl"

    parcalar.append(f"[{onceki}]subtitles='{ass_ana}'[out]")
    return "; ".join(parcalar)


def main():
    print(f"\n--- ICERIK FABRIKASI ({PROJE_ADI.upper()}, {'TEK' if TEK_KAMERA else 'CIFT'} KAMERA) BASLATILDI ---")

    if not os.path.exists(GIRIS_VIDEOSU):
        print(f"[HATA] Video bulunamadi: {GIRIS_VIDEOSU}")
        return 1
    if not os.path.exists(ALTYAZI_YOLU):
        print(f"[HATA] Altyazi dosyasi bulunamadi! Lutfen arayuzden SBV dosyasini secin. ({ALTYAZI_YOLU})")
        return 1

    print("[BILGI] YouTube Altyazisi (SBV) isleniyor...")
    segments_list = sbv_oku(ALTYAZI_YOLU, KELIME_DUZELTMELER)
    if not segments_list:
        print("[HATA] Altyazi dosyasindan hic satir okunamadi.")
        return 1

    gecmis_konular_metni = "Yok"
    if os.path.exists(GECMIS_ANLAR_DOSYASI):
        with open(GECMIS_ANLAR_DOSYASI, "r", encoding="utf-8") as f:
            gecmis_konular_metni = f.read().strip() or "Yok"

    from google import genai
    client = genai.Client(api_key=api_anahtari(ayarlar))

    print(f"[BILGI] Gemini AI'dan saatlik analiz bekleniyor ({AI_MODEL})...")
    try:
        secilen_anlar = saatlik_gemini_analizi(client, AI_MODEL, OYUN_ADI, KANAL_ETIKETLERI, segments_list,
                                               gecmis_konular_metni, KESIT_SAYISI)
    except Exception as e:
        print(f"[HATA] (Yapay Zeka): {e}")
        return 1

    from tqdm import tqdm
    sohbet_sinir = zamani_saniyeye_cevir(SOHBET_BITIS)
    has_logo = os.path.exists("logo.png")
    kullanilan_sureler = []
    ass_kanal = os.path.join(PROJE_KLASORU, "temp_subs", "kanal.ass").replace("\\", "/")
    ass_ana = os.path.join(PROJE_KLASORU, "temp_subs", "main.ass").replace("\\", "/")

    with open(GECMIS_ANLAR_DOSYASI, "a", encoding="utf-8") as f_hafiza:
        for an in tqdm(secilen_anlar, desc="Render Asamasi"):
            bas = max(0, float(an["baslangic"]) - 1.5)
            bit = float(an["bitis"]) + 1.5

            if any(not (bit <= k_bas or bas >= k_bit) for k_bas, k_bit in kullanilan_sureler):
                continue
            kullanilan_sureler.append((bas, bit))

            kategori = "Sohbet" if bas < sohbet_sinir else "Oyun"
            dosya_ismi = f"{dosya_adi_temizle(an['baslik'])}.mp4"
            cikti = os.path.join(PROJE_KLASORU, f"{kategori}_Shorts", dosya_ismi)

            ass_altyazi_hazirla(segments_list, bas, bit, ass_ana, duzen(kategori)[3])
            f_comp = filtre_olustur(kategori, has_logo, ass_ana, ass_kanal)
            input_args = ['-i', GIRIS_VIDEOSU] + (['-i', 'logo.png'] if has_logo else [])

            subprocess.run([FFMPEG, '-nostdin', '-ss', str(bas)] + input_args +
                           ['-t', str(bit - bas), '-filter_complex', f_comp, '-map', '[out]', '-map', '0:a?',
                            '-c:v', 'libx264', '-preset', 'ultrafast', '-y', cikti, '-loglevel', 'error'], check=True)

            f_hafiza.write(f"- Konu: {an.get('konu_ozeti', '')} (Saniye: {bas}-{bit})\n")
            metadata_csv_ekle(METADATA_FILE, kategori, dosya_ismi, an, OYUN_ADI)

    print(f"[BILGI] Bitti. Ciktilar: {os.path.abspath(PROJE_KLASORU)}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
