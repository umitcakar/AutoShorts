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


def json3_oku(yol, duzeltmeler):
    """YouTube otomatik altyazısı (json3). Kelime zamanları 'kelimeler' alanında saklanır."""
    with open(yol, encoding="utf-8") as f:
        veri = json.load(f)
    segmentler = []
    for olay in veri.get("events", []):
        parcalar = olay.get("segs") or []
        metin = "".join(p.get("utf8", "") for p in parcalar).replace("\n", " ").strip()
        if not metin:
            continue
        bas = olay.get("tStartMs", 0) / 1000
        bit = bas + olay.get("dDurationMs", 0) / 1000
        seg = YaziSegmenti(bas, bit, kelime_duzelt(metin, duzeltmeler))
        seg.kelimeler = [(bas + p.get("tOffsetMs", 0) / 1000, p.get("utf8", "").strip())
                         for p in parcalar if p.get("utf8", "").strip()]
        segmentler.append(seg)
    # Otomatik altyazıda satırlar üst üste biner; her satırı bir sonrakinin başında bitir
    for onceki, sonraki in zip(segmentler, segmentler[1:]):
        onceki.end = min(onceki.end, sonraki.start) if sonraki.start > onceki.start else onceki.end
    return segmentler


def vtt_oku(yol, duzeltmeler):
    segmentler = []
    with open(yol, encoding="utf-8") as f:
        bloklar = f.read().split("\n\n")
    for blok in bloklar:
        satirlar = [s for s in blok.strip().split("\n") if s.strip()]
        zaman = next((i for i, s in enumerate(satirlar) if "-->" in s), None)
        if zaman is None:
            continue
        bas, bit = [p.strip().split(" ")[0] for p in satirlar[zaman].split("-->")]
        metin = re.sub(r"<[^>]+>", "", " ".join(satirlar[zaman + 1:])).strip()
        if metin and (not segmentler or segmentler[-1].text != metin):
            if bas.count(":") == 1:
                bas, bit = "0:" + bas, "0:" + bit
            segmentler.append(YaziSegmenti(sbv_sure_saniyeye_cevir(bas), sbv_sure_saniyeye_cevir(bit),
                                           kelime_duzelt(metin, duzeltmeler)))
    return segmentler


def altyazi_oku(yol, duzeltmeler):
    uzanti = os.path.splitext(yol)[1].lower()
    if uzanti == ".json3":
        return json3_oku(yol, duzeltmeler)
    if uzanti == ".vtt":
        return vtt_oku(yol, duzeltmeler)
    return sbv_oku(yol, duzeltmeler)


ASS_BASLIK = ("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
              "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
              "MarginR, MarginV, Encoding\n")
ASS_OLAYLAR = "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"


def kisa_parcalar(seg, en_fazla_kelime=5):
    """Uzun altyazı satırını, süreyi kelime sayısına göre paylaştırarak kısa parçalara böler.
    Kelime zamanları (json3) varsa onları kullanır."""
    kelimeler = getattr(seg, "kelimeler", None)
    if kelimeler:
        for i in range(0, len(kelimeler), en_fazla_kelime):
            grup = kelimeler[i:i + en_fazla_kelime]
            son = kelimeler[i + en_fazla_kelime][0] if i + en_fazla_kelime < len(kelimeler) else seg.end
            yield grup[0][0], max(son, grup[0][0] + 0.3), " ".join(k for _, k in grup)
        return
    kelime = seg.text.split()
    if not kelime:
        return
    sure = (seg.end - seg.start) / len(kelime)
    for i in range(0, len(kelime), en_fazla_kelime):
        grup = kelime[i:i + en_fazla_kelime]
        yield seg.start + i * sure, seg.start + (i + len(grup)) * sure, " ".join(grup)


def ass_altyazi_hazirla(segments_list, bas, bit, dosya_yolu, y_pozisyonu):
    y_pozisyonu = min(1840, y_pozisyonu)
    with open(dosya_yolu, "w", encoding="utf-8") as f:
        f.write(ASS_BASLIK)
        f.write(f"Style: Default,Impact,90,&H0000FFFF,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,5,0,2,40,40,{int(1920 - y_pozisyonu)},1\n")
        f.write(ASS_OLAYLAR)
        parcalar = sorted(p for seg in segments_list if seg.end > bas and seg.start < bit
                          for p in kisa_parcalar(seg) if bas < p[1] and p[0] < bit)
        for i, (p_bas, p_bit, metin) in enumerate(parcalar):
            # Aynı anda tek satır görünsün: bir parça, sonrakinin başladığı anda biter
            if i + 1 < len(parcalar):
                p_bit = min(p_bit, max(p_bas + 0.2, parcalar[i + 1][0]))
            s_time = saniyeyi_ass_formatina_cevir(max(0, p_bas - bas))
            e_time = saniyeyi_ass_formatina_cevir(min(bit - bas, p_bit - bas))
            f.write(f"Dialogue: 0,{s_time},{e_time},Default,,0,0,0,,{metin}\n")


def kanal_yazisi_ass_hazirla(dosya_yolu, metin, x_pozisyonu, y_pozisyonu):
    """logo.png yoksa logonun yerine yazılan kanal yazısı (ör. 'YouTube: KanalAdin')."""
    with open(dosya_yolu, "w", encoding="utf-8") as f:
        f.write(ASS_BASLIK)
        f.write("Style: Default,Impact,50,&H000000FF,&H000000FF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,8,10,10,10,1\n")
        f.write(ASS_OLAYLAR)
        f.write(f"Dialogue: 0,0:00:00.00,0:05:00.00,Default,,0,0,0,,{{\\pos({int(x_pozisyonu + 150)},{int(y_pozisyonu + 50)})}}{metin}\n")


ANLAR_SEMASI = {"type": "array", "items": {"type": "object", "properties": {
    "baslangic": {"type": "number"}, "bitis": {"type": "number"}, "puan": {"type": "integer"},
    "baslik": {"type": "string"}, "aciklama": {"type": "string"}, "konu_ozeti": {"type": "string"},
    "etiketler": {"type": "string"}}, "required": ["baslangic", "bitis", "puan", "baslik", "aciklama", "konu_ozeti", "etiketler"]}}


def chat_zirveleri(yogunluk, bas, bit, adet=8):
    """Chat'in normalden belirgin şekilde hızlandığı anlar: [(saniye, mesaj_sayisi), ...]"""
    if not yogunluk:
        return []
    degerler = list(yogunluk.values())
    ort = sum(degerler) / len(degerler)
    std = (sum((d - ort) ** 2 for d in degerler) / len(degerler)) ** 0.5
    esik = ort + 1.5 * std
    zirveler = sorted(((sn, n) for sn, n in yogunluk.items() if bas <= sn < bit and n >= esik), key=lambda x: -x[1])
    return sorted(zirveler[:adet])


def anlari_bul(client, model, segments_list, cizelge, gecmis_konular_metni, kanal_etiketleri="",
               toplam_kesit=8, video_basligi="", chat_yogunlugu=None, parca_suresi=3600, ses_yogunlugu=None):
    """Her sohbet/oyun parçasını ayrı ayrı Gemini'ye sorar; en yüksek puanlı `toplam_kesit` anı döndürür.

    Her anın içine "sahne" ve "oyun" alanları eklenir; sahne değişimini kesen anlar elenir.
    """
    from google.genai import types
    icerik = [p for p in cizelge if p["sahne"] in ("sohbet", "oyun") and p["bit"] - p["bas"] >= 45]
    toplam_sure = sum(p["bit"] - p["bas"] for p in icerik) or 1

    etiket_kurali = "Etiketler hashtag içermesin ve virgülle ayrılmış en az 15 alakalı etiket içersin."
    if kanal_etiketleri.strip():
        etiket_kurali += f" Etiketlere mutlaka şunları da ekle: {kanal_etiketleri}."

    adaylar = []
    for p in icerik:
        bas = p["bas"]
        while bas < p["bit"] - 30:
            bit = min(p["bit"], bas + parca_suresi)
            segler = [s for s in segments_list if s.start >= bas and s.end <= bit]
            if len(segler) < 5:
                bas = bit
                continue
            istenen = max(1, round(toplam_kesit * 1.5 * (bit - bas) / toplam_sure))
            dokum = "\n".join(f"[{s.start:.1f}-{s.end:.1f}] {s.text}" for s in segler)
            sahne_tarifi = (f"Bu bölüm {p['oyun'] or 'bir oyun'} oynanan kısım." if p["sahne"] == "oyun"
                            else "Bu bölüm oyun oynanmayan, yayıncıların sohbet ettiği kısım.")
            zirveler = chat_zirveleri(chat_yogunlugu, bas, bit)
            chat_notu = ""
            if zirveler:
                chat_notu = ("\nİzleyici chat'inin birden hızlandığı anlar (genelde komik/heyecanlı anları gösterir): " +
                             ", ".join(f"{sn}. saniye ({n} mesaj/10 sn)" for sn, n in zirveler) + "\n")
            ses_zirveleri = chat_zirveleri(ses_yogunlugu, bas, bit, adet=10)
            if ses_zirveleri:
                chat_notu += ("\nSesin birden yükseldiği anlar (bağırma, kahkaha, heyecan olabilir): " +
                              ", ".join(f"{sn}. saniye" for sn, _ in ses_zirveleri) + "\n")
            prompt = f"""Sen profesyonel bir YouTube Shorts editörü ve SEO uzmanısın.
Yayın başlığı: "{video_basligi}". {sahne_tarifi}
Aşağıdaki altyazı dökümünden {istenen} adet, 15-60 saniyelik, tek başına izlenince anlaşılan, komik, fail,
heyecanlı veya merak uyandıran kesit bul. Her kesite 1-10 arası "puan" ver (10 = viral olabilir).{chat_notu}
KURALLAR:
1. Önceki videolarda işlenen konulardan uzak dur: {gecmis_konular_metni}
2. Başlıklar ilgi çekici ve tıklanabilir olsun, Türkçe olsun. Türkçe karakterleri (ç, ğ, ı, ö, ş, ü) doğru kullan,
   yazım hatası yapma. Hiçbir alanda emoji kullanma.
3. {etiket_kurali}
4. Başlangıç ve bitiş, dökümdeki mutlak saniye değerleri olmalı; kesit bir cümlenin ortasında başlamasın/bitmesin.

Altyazı Dökümü:
{dokum}
"""
            for deneme in range(1, 4):
                try:
                    res = client.models.generate_content(
                        model=model, contents=prompt,
                        config=types.GenerateContentConfig(response_mime_type="application/json",
                                                           response_schema=ANLAR_SEMASI))
                    for an in json.loads(res.text):
                        an["baslangic"] = max(p["bas"], float(an["baslangic"]))
                        an["bitis"] = min(p["bit"], float(an["bitis"]))
                        if 10 <= an["bitis"] - an["baslangic"] <= 75:
                            an["sahne"], an["oyun"] = p["sahne"], p["oyun"]
                            adaylar.append(an)
                    print(f"[BILGI] {p['sahne']} bolumu {int(bas // 60)}-{int(bit // 60)}. dk analiz edildi.")
                    break
                except Exception as e:
                    if deneme == 3 or "API_KEY_INVALID" in str(e):
                        raise
                    bekleme = 40 if "RESOURCE_EXHAUSTED" in str(e) else deneme * 10
                    print(f"[UYARI] Analiz tekrar denenecek ({deneme}/3), {bekleme} sn bekleniyor: {str(e)[:200]}")
                    time.sleep(bekleme)
            bas = bit

    adaylar.sort(key=lambda a: -int(a.get("puan", 0)))
    secilen = []
    for an in adaylar:
        if all(an["bitis"] <= s["baslangic"] or an["baslangic"] >= s["bitis"] for s in secilen):
            secilen.append(an)
        if len(secilen) >= toplam_kesit:
            break
    return sorted(secilen, key=lambda a: a["baslangic"])


def kanal_sec(kanallar, sahne, oyun):
    """ayarlar.json'daki "kanallar" listesine göre Short'un yükleneceği kanalı seçer."""
    if not kanallar:
        return ""
    if sahne == "sohbet":
        return next((k["ad"] for k in kanallar if k.get("tur") == "sohbet"), "")
    oyun_kucuk = (oyun or "").lower()
    for k in kanallar:
        if k.get("tur") == "oyun" and any(a.lower() in oyun_kucuk for a in k.get("oyunlar", [])):
            return k["ad"]
    return next((k["ad"] for k in kanallar if k.get("tur") == "diger"), "")


def metadata_csv_ekle(metadata_file, kategori, dosya_ismi, an, oyun_adi):
    file_exists = os.path.isfile(metadata_file)
    with open(metadata_file, "a", newline="", encoding="utf-8-sig") as csv_f:
        writer = csv.writer(csv_f)
        if not file_exists:
            writer.writerow(["Kategori", "Dosya Adi", "Baslik", "Aciklama", "Etiketler", "Oyun", "Kanal", "Puan", "Baslangic"])
        writer.writerow([kategori, dosya_ismi, an.get("baslik", ""), an.get("aciklama", ""), an.get("etiketler", ""),
                         oyun_adi, an.get("kanal", ""), an.get("puan", ""), round(an.get("baslangic", 0), 1)])
