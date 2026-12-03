"""NOVER - Reels videolarına telifsiz fon müziği ekler.

Instagram'a API ile (otomatik) paylaşılan videolara Instagram'ın kendi müzik kütüphanesi eklenemez.
Bu yüzden müzik videonun içine gömülür. Parçalar depodaki muzik/ klasöründen alınır
(.mp3, .m4a, .wav, .ogg). Klasör boşsa video olduğu gibi kalır.

Sadece ticari kullanıma izin veren müzik koy: Pixabay Music veya Meta Sound Collection.
Popüler şarkılar (Spotify, YouTube'daki şarkılar) koyma: video sessize alınır veya kaldırılır.

Kullanım (gunluk.py çağırır):  muzik.ekle("site/gunluk/2026-12-04.mp4", sira=12)
"""
import json
import os
import shutil
import subprocess
import tempfile

import reels as R

KLASOR = os.path.join(R.KOK, "muzik")
UZANTI = (".mp3", ".m4a", ".wav", ".ogg", ".aac")


def parcalar():
    if not os.path.isdir(KLASOR):
        return []
    return sorted(os.path.join(KLASOR, f) for f in os.listdir(KLASOR) if f.lower().endswith(UZANTI))


def _sure(ff, yol):
    """ffprobe yoksa ffmpeg çıktısından süreyi okur."""
    probe = "ffprobe" if ff == "ffmpeg" else None
    if probe:
        try:
            out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "json", yol],
                                 capture_output=True, text=True, timeout=60).stdout
            return float(json.loads(out)["format"]["duration"])
        except Exception:
            pass
    try:
        err = subprocess.run([ff, "-i", yol], capture_output=True, text=True, timeout=60).stderr
        import re
        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return 0.0


def _ses_var(ff, yol):
    try:
        err = subprocess.run([ff, "-i", yol], capture_output=True, text=True, timeout=60).stderr
        return "Audio:" in err
    except Exception:
        return False


def ekle(video, sira=0, ses=0.85):
    """Videoya sıradaki parçayı ekler (yerinde değiştirir). Eklenen parçanın adını döner, yoksa None."""
    liste = parcalar()
    ff = R.ffmpeg_yolu()
    if not liste or not ff or not os.path.exists(video):
        return None
    parca = liste[sira % len(liste)]
    sure = _sure(ff, video)
    if sure <= 0:
        return None
    msure = _sure(ff, parca)
    # Parçanın girişi genelde sakin: uzun parçalarda biraz ileriden başla (videonun süresi kadar yer kalsın)
    bas = 0.0
    if msure > sure + 20:
        bas = min(12.0, msure - sure - 5)
    son = max(0.1, sure - 1.2)
    # loudnorm: farklı sitelerden inen parçaların ses seviyesi eşitlenir (Instagram'ın önerdiği seviyeye yakın)
    muz = (f"[1:a]atrim=0:{sure + 0.5:.2f},asetpts=PTS-STARTPTS,loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,volume={ses},"
           f"afade=t=in:st=0:d=0.6,afade=t=out:st={son:.2f}:d=1.2[m]")
    if _ses_var(ff, video):
        # videodaki efekt sesleri (woosh, tık) müziğin üstünde kalsın
        filtre = muz + ";[0:a]volume=1.0[v];[v][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
    else:
        filtre = muz + ";[m]anull[a]"
    with tempfile.TemporaryDirectory() as tmp:
        cikti = os.path.join(tmp, "m.mp4")
        komut = [ff, "-y", "-loglevel", "error", "-i", video, "-ss", f"{bas:.2f}", "-stream_loop", "-1", "-i", parca,
                 "-filter_complex", filtre, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-t", f"{sure:.2f}",
                 "-movflags", "+faststart", cikti]
        r = subprocess.run(komut, capture_output=True, text=True, timeout=300)
        if r.returncode or not os.path.exists(cikti) or os.path.getsize(cikti) < 1000:
            print("muzik: eklenemedi:", (r.stderr or "")[-300:])
            return None
        shutil.move(cikti, video)
    return os.path.basename(parca)
