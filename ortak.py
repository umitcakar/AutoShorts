"""Tek ve çift kamera üreticilerinin ortak kullandığı yardımcılar."""
import os, sys, json, datetime, csv, re, time

AYARLAR_DOSYASI = "ayarlar.json"


def calisma_klasorune_gec():
    """Göreli yolların (ayarlar.json, logo.png, Projeler/) her zaman program klasörüne göre çözülmesini sağlar."""
    if getattr(sys, "frozen", False):
        klasor = os.path.dirname(sys.executable)
    else:
        klasor = os.path.dirname(os.path.abspath(sys.argv[0]))
    os.chdir(klasor)


def ayarlari_yukle():
    if not os.path.exists(AYARLAR_DOSYASI):
        print(f"[HATA] {AYARLAR_DOSYASI} bulunamadi. ayarlar.example.json dosyasini kopyalayip duzenleyin "
              "veya arayuzden ayarlari kaydedin.")
        sys.exit(1)
    with open(AYARLAR_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)


def api_anahtari(ayarlar):
    anahtar = ayarlar.get("api_key") or os.environ.get("GEMINI_API_KEY", "")
    if not anahtar:
        print("[HATA] Gemini API anahtari yok. Arayuzden girin ya da GEMINI_API_KEY ortam degiskenini ayarlayin.")
        sys.exit(1)
    return anahtar


class YaziSegmenti:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = float(start), float(end), text


def zamani_saniyeye_cevir(zm):
    p = str(zm).strip().split(":")
    if len(p) == 1: return int(p[0]) * 60
    elif len(p) == 2: return int(p[0]) * 60 + int(p[1])
    elif len(p) == 3: return int(p[0]) * 3600 + int(p[1]) * 60 + int(p[2])
    return 0


def sbv_sure_saniyeye_cevir(s):
    try:
        h, m, s_ms = s.strip().split(':')
        s, ms = s_ms.replace(',', '.').split('.')
        return float(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000)
    except Exception:
        return 0.0


def dosya_adi_temizle(metin):
    return re.sub(r'[\\/*?:"<>|]', "", metin).strip()


def saniyeyi_ass_formatina_cevir(saniye):
    td = datetime.timedelta(seconds=saniye)
    ts = int(td.total_seconds())
    return f"{ts // 3600}:{(ts % 3600) // 60:02d}:{ts % 60:02d}.{int((td.microseconds / 1000000) * 100):02d}"


def kelime_duzelt(metin, duzeltmeler):
    for yanlis, dogru in duzeltmeler.items():
        metin = metin.replace(yanlis, dogru)
    return metin


def sbv_oku(yol, duzeltmeler):
    segmentler = []
    with open(yol, 'r', encoding='utf-8') as f:
        for block in f.read().split('\n\n'):
            lines = block.strip().split('\n')
            if len(lines) >= 2 and ',' in lines[0]:
                bas, bit = lines[0].split(',')[:2]
                text = kelime_duzelt(" ".join(lines[1:]).strip(), duzeltmeler)
                if text:
                    segmentler.append(YaziSegmenti(sbv_sure_saniyeye_cevir(bas), sbv_sure_saniyeye_cevir(bit), text))
    return segmentler


ASS_BASLIK = ("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
              "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
              "MarginR, MarginV, Encoding\n")
ASS_OLAYLAR = "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"


def ass_altyazi_hazirla(segments_list, bas, bit, dosya_yolu, y_pozisyonu):
    with open(dosya_yolu, "w", encoding="utf-8") as f:
        f.write(ASS_BASLIK)
        f.write(f"Style: Default,Impact,95,&H0000FFFF,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,2,10,10,{int(1920 - y_pozisyonu)},1\n")
        f.write(ASS_OLAYLAR)
        for seg in segments_list:
            if seg.end > bas and seg.start < bit:
                s_time = saniyeyi_ass_formatina_cevir(max(0, seg.start - bas))
                e_time = saniyeyi_ass_formatina_cevir(min(bit - bas, seg.end - bas))
                f.write(f"Dialogue: 0,{s_time},{e_time},Default,,0,0,0,,{seg.text.strip()}\n")


def kanal_yazisi_ass_hazirla(dosya_yolu, metin, x_pozisyonu, y_pozisyonu):
    """logo.png yoksa logonun yerine yazılan kanal yazısı (ör. 'YouTube: KanalAdin')."""
    with open(dosya_yolu, "w", encoding="utf-8") as f:
        f.write(ASS_BASLIK)
        f.write("Style: Default,Impact,50,&H000000FF,&H000000FF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,8,10,10,10,1\n")
        f.write(ASS_OLAYLAR)
        f.write(f"Dialogue: 0,0:00:00.00,0:05:00.00,Default,,0,0,0,,{{\\pos({int(x_pozisyonu + 150)},{int(y_pozisyonu + 50)})}}{metin}\n")


def saatlik_gemini_analizi(client, model, oyun_adi, kanal_etiketleri, segments_list, gecmis_konular_metni, toplam_kesit=8):
    """Uzun yayınları saatlik parçalara bölüp her parçadan kesit adayları ister."""
    son_saniye = max((seg.end for seg in segments_list), default=0)
    parca_sayisi = max(1, (int(son_saniye) + 3599) // 3600)
    aday_sayisi = max(1, (toplam_kesit + parca_sayisi - 1) // parca_sayisi)
    secilen_anlar = []

    etiket_kurali = "Etiketler hashtag içermesin ve virgülle ayrılmış en az 15 alakalı etiket içersin."
    if kanal_etiketleri.strip():
        etiket_kurali += f" Etiketlere mutlaka şunları da ekle: {kanal_etiketleri}."

    for parca_no in range(parca_sayisi):
        parca_bas = parca_no * 3600
        parca_bit = (parca_no + 1) * 3600
        parca_segmentleri = [seg for seg in segments_list if seg.end > parca_bas and seg.start < parca_bit]
        if not parca_segmentleri:
            continue

        parca_metni = "\n".join(f"[{seg.start:.2f}-{seg.end:.2f}] {seg.text}" for seg in parca_segmentleri)
        prompt = f"""Sen profesyonel bir YouTube Shorts yöneticisi ve SEO uzmanısın.
Bu bir {oyun_adi} yayınıdır. Bu altyazı dökümünün {parca_no + 1}. saatlik bölümüdür.
Bu bölümden tam olarak {aday_sayisi} adet, 15-60 saniyelik, merak uyandıran, komik, fail veya heyecanlı kesit bul.

ÖNEMLİ KURALLAR:
1. Önceki videolarda şu konular işlendi, bunlardan uzak dur: {gecmis_konular_metni}
2. Başlıklar ilgi çekici ve tıklanabilir olmalı.
3. Hiçbir alanda emoji kullanma.
4. {etiket_kurali}
5. Başlangıç ve bitiş değerleri aşağıdaki dökümdeki mutlak saniye değerleri olmalı.
6. Sadece saf JSON döndür:
[
  {{"baslangic": 3612.5, "bitis": 3645.0, "baslik": "Videonun Basligi", "aciklama": "SEO uyumlu aciklama", "konu_ozeti": "Sahnenin kisa ozeti", "etiketler": "oyun, oyun turkce, shorts, kesfet"}}
]

Altyazı Dökümü:
{parca_metni}
"""

        for deneme in range(1, 4):
            try:
                res = client.models.generate_content(model=model, contents=prompt)
                match = re.search(r'\[\s*\{.*?\}\s*\]', res.text, re.DOTALL)
                secilen_anlar.extend(json.loads(match.group(0)) if match else json.loads(res.text.strip()))
                print(f"[BILGI] {parca_no + 1}/{parca_sayisi}. saat analiz edildi.")
                break
            except Exception as e:
                if deneme == 3 or "API_KEY_INVALID" in str(e):
                    raise
                bekleme = deneme * 10
                print(f"[UYARI] Saatlik analiz tekrar denenecek ({deneme}/3), {bekleme} saniye bekleniyor: {e}")
                time.sleep(bekleme)

    return secilen_anlar


def metadata_csv_ekle(metadata_file, kategori, dosya_ismi, an, oyun_adi):
    file_exists = os.path.isfile(metadata_file)
    with open(metadata_file, "a", newline="", encoding="utf-8-sig") as csv_f:
        writer = csv.writer(csv_f)
        if not file_exists:
            writer.writerow(["Kategori", "Dosya Adi", "Baslik", "Aciklama", "Etiketler", "Oyun"])
        writer.writerow([kategori, dosya_ismi, an.get("baslik", ""), an.get("aciklama", ""), an.get("etiketler", ""), oyun_adi])
