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

    if not ret: return None
    roi = cv2.selectROI(f"{ekran_adi} Sec ve ENTER'a Bas", frame, False, False)
    cv2.destroyAllWindows()
    if roi == (0, 0, 0, 0): return None
    return {"W": int(roi[2]), "H": int(roi[3]), "X": int(roi[0]), "Y": int(roi[1])}

print("🎬 ÇİFT KAMERA KOORDİNAT BULUCU 🎬")
# Sohbet için 60 saniye (1 dk), Oyun için 300 saniye (5 dk) ileri sarıyoruz!
sk1 = koordinat_al(VIDEO_YOLU, SOHBET_ZAMANI, "1-Sohbet SOL Kamera", ekstra_saniye=60)
sk2 = koordinat_al(VIDEO_YOLU, SOHBET_ZAMANI, "2-Sohbet SAG Kamera", ekstra_saniye=60)
ok1 = koordinat_al(VIDEO_YOLU, OYUN_ZAMANI, "3-Oyun SOL Kamera", ekstra_saniye=300)
ok2 = koordinat_al(VIDEO_YOLU, OYUN_ZAMANI, "4-Oyun SAG Kamera", ekstra_saniye=300)

if sk1 and sk2 and ok1 and ok2:
    ayarlar["koordinatlar_2cam"] = {
        "S_K1_W": sk1['W'], "S_K1_H": sk1['H'], "S_K1_X": sk1['X'], "S_K1_Y": sk1['Y'],
        "S_K2_W": sk2['W'], "S_K2_H": sk2['H'], "S_K2_X": sk2['X'], "S_K2_Y": sk2['Y'],
        "O_K1_W": ok1['W'], "O_K1_H": ok1['H'], "O_K1_X": ok1['X'], "O_K1_Y": ok1['Y'],
        "O_K2_W": ok2['W'], "O_K2_H": ok2['H'], "O_K2_X": ok2['X'], "O_K2_Y": ok2['Y']
    }
    with open("ayarlar.json", "w", encoding="utf-8") as f:
        json.dump(ayarlar, f, indent=4, ensure_ascii=False)
    print("✅ 4 Kamera Koordinatı sisteme kaydedildi!")
