import cv2
import json
from ortak import calisma_klasorune_gec, ayarlari_yukle, zamani_saniyeye_cevir

calisma_klasorune_gec()
ayarlar = ayarlari_yukle()

VIDEO_YOLU = ayarlar["video_yolu"]
SOHBET_ZAMANI = ayarlar["sohbet_baslangic"]
OYUN_ZAMANI = ayarlar["sohbet_bitis"]

def koordinat_al(video_yolu, zaman_metni, ekran_adi, ekstra_saniye=0):
    saniye = zamani_saniyeye_cevir(zaman_metni) + ekstra_saniye
    cap = cv2.VideoCapture(video_yolu)
    cap.set(cv2.CAP_PROP_POS_MSEC, saniye * 1000) 
    ret, frame = cap.read()
    cap.release()

    if not ret:
        print(f"❌ {ekran_adi} için video okunamadı!")
        return None

    roi = cv2.selectROI(f"{ekran_adi} Kamerasini Sec ve ENTER'a Bas", frame, False, False)
    cv2.destroyAllWindows()
    if roi == (0, 0, 0, 0): return None
    return {"W": int(roi[2]), "H": int(roi[3]), "X": int(roi[0]), "Y": int(roi[1])}

print("🎬 TEK KAMERA KOORDİNAT BULUCU 🎬")
# Sohbet için 60 saniye (1 dk), Oyun için 300 saniye (5 dk) ileri sarıyoruz!
sohbet_degerleri = koordinat_al(VIDEO_YOLU, SOHBET_ZAMANI, "SOHBET", ekstra_saniye=60)
oyun_degerleri = koordinat_al(VIDEO_YOLU, OYUN_ZAMANI, "OYUN", ekstra_saniye=300)

if sohbet_degerleri and oyun_degerleri:
    ayarlar["koordinatlar_1cam"] = {
        "S_W": sohbet_degerleri['W'], "S_H": sohbet_degerleri['H'], "S_X": sohbet_degerleri['X'], "S_Y": sohbet_degerleri['Y'],
        "O_W": oyun_degerleri['W'], "O_H": oyun_degerleri['H'], "O_X": oyun_degerleri['X'], "O_Y": oyun_degerleri['Y']
    }
    with open("ayarlar.json", "w", encoding="utf-8") as f:
        json.dump(ayarlar, f, indent=4, ensure_ascii=False)
    print("✅ Koordinatlar sisteme kaydedildi!")
