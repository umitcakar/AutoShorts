"""YouTube altyazısı olmayan yayınlar için konuşmayı yazıya döker (faster-whisper, kelime zamanlarıyla).

Sonuç proje klasöründe desifre.json olarak saklanır; aynı yayın için tekrar yapılmaz.
"""
import os, sys, json
from ortak import YaziSegmenti, kelime_duzelt


def _nvidia_dll_yollari():
    """pip ile kurulan nvidia-cublas / nvidia-cudnn DLL'lerini Windows'ta bulunur hale getirir."""
    for yol in sys.path:
        for paket in ("cublas", "cudnn", "cuda_nvrtc"):
            klasor = os.path.join(yol, "nvidia", paket, "bin")
            if os.path.isdir(klasor):
                os.environ["PATH"] = klasor + os.pathsep + os.environ["PATH"]
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(klasor)


def _model_yukle(model_adi):
    from faster_whisper import WhisperModel
    _nvidia_dll_yollari()
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            print(f"[BILGI] Whisper ekran kartinda calisiyor ({model_adi}).")
            return WhisperModel(model_adi, device="cuda", compute_type="float16")
    except Exception as e:
        print(f"[UYARI] Ekran karti kullanilamadi ({e}); islemci ile devam ediliyor (yavas olabilir).")
    print("[BILGI] Whisper islemcide calisiyor (small model).")
    return WhisperModel("small", device="cpu", compute_type="int8")


def desifre_et(video, cikti_json, duzeltmeler, ipucu="", model_adi="large-v3-turbo", dil="tr"):
    if not os.path.exists(cikti_json):
        print("[BILGI] YouTube altyazisi yok, konusmalar Whisper ile yaziya dokuluyor (uzun yayinlarda zaman alir)...")
        model = _model_yukle(model_adi)
        parcalar, bilgi = model.transcribe(video, language=dil, word_timestamps=True, vad_filter=True,
                                           initial_prompt=ipucu or None, beam_size=5)
        sonuc, son_rapor = [], 0
        for p in parcalar:
            sonuc.append({"start": p.start, "end": p.end, "text": p.text.strip(),
                          "words": [[w.start, w.word.strip()] for w in (p.words or []) if w.word.strip()]})
            if p.end - son_rapor >= 600:
                son_rapor = p.end
                print(f"[BILGI] Desifre: {int(p.end // 60)}/{int(bilgi.duration // 60)} dk")
        gecici = cikti_json + ".tmp"
        with open(gecici, "w", encoding="utf-8") as f:
            json.dump(sonuc, f, ensure_ascii=False)
        os.replace(gecici, cikti_json)
    return desifre_oku(cikti_json, duzeltmeler)


def desifre_oku(yol, duzeltmeler):
    with open(yol, encoding="utf-8") as f:
        veri = json.load(f)
    segmentler = []
    for p in veri:
        seg = YaziSegmenti(p["start"], p["end"], kelime_duzelt(p["text"], duzeltmeler))
        seg.kelimeler = [(t, kelime_duzelt(k, duzeltmeler)) for t, k in p.get("words", [])]
        segmentler.append(seg)
    return segmentler
