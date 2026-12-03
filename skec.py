"""NOVER - seslendirmeli mesajlaşma skeçleri (Reels).

Ekranda bir sohbet akar: "yazıyor..." göstergesi, baloncuklar, ürün fotoğrafı mesajı, "2 gün sonra..." geçişleri,
ürünün tam ekran tanıtımı ve fiyat damgası. Her karakter farklı bir sesle konuşur (edge-tts, Türkçe nöral sesler).
Seslendirme alınamazsa video yine üretilir (yazılar + efektler), günlükte uyarı yazılır.

Senaryolar: anne, baba, kanka, maas, hediye
"""
import array
import asyncio
import hashlib
import math
import os
import subprocess
import tempfile
import time

from PIL import Image, ImageDraw, ImageFilter

import reels as R
import hikaye as Hk
import reel_motor as M

W, H, FPS, SR = M.W, M.H, 30, 44100
KOYU, KREM, SARI, KIRMIZI, VURGU = M.KOYU, M.KREM, M.SARI, M.KIRMIZI, M.VURGU

# (ses, hız, perde) - aynı ses motorundan farklı karakterler
SESLER = {
    "anne": ("tr-TR-EmelNeural", "-4%", "-6Hz"),
    "kiz": ("tr-TR-EmelNeural", "+8%", "+16Hz"),
    "kanka_k": ("tr-TR-EmelNeural", "+16%", "+2Hz"),
    "ogul": ("tr-TR-AhmetNeural", "+6%", "+8Hz"),
    "baba": ("tr-TR-AhmetNeural", "-10%", "-12Hz"),
    "kanka_e": ("tr-TR-AhmetNeural", "+16%", "+0Hz"),
    "cuzdan": ("tr-TR-AhmetNeural", "-14%", "-20Hz"),
    "anlatici": ("tr-TR-AhmetNeural", "+6%", "+0Hz"),
}
DURUM = {"ses_ok": 0, "ses_yok": 0}
# kalıcı önbellek: Actions'ta .resim_onbellek her çalışmada geri yüklenir -> aynı cümle tekrar üretilmez (ücretli kredi boşa gitmez)
_KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".resim_onbellek", "ses")
os.makedirs(_KLASOR, exist_ok=True)


def _ayar():
    try:
        import json
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ayarlar.json"), encoding="utf-8")).get("seslendirme") or {}
    except Exception:
        return {}


SES_AYAR = _ayar()
KADIN_ROLLER = {"anne", "kiz", "kanka_k", "sunucu_k"}


def _edge_ses(ses):
    """ayarlar.json'daki seçili ses adıyla, karakter perde/hız ayarını korur."""
    v, r, p = SESLER[ses]
    secili = SES_AYAR.get("edge_kadin" if ses in KADIN_ROLLER else "edge_erkek")
    if secili and v.startswith("tr-TR-"):
        v = secili
        if "Multilingual" in v:  # doğal seslerde yapay perde oynaması yapma, sadece hafif hız
            p = "+0Hz"
    return v, r, p


def _eleven(metin, ses, yol):
    anahtar = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not anahtar or SES_AYAR.get("saglayici") != "elevenlabs":
        return False
    sesler = SES_AYAR.get("eleven_sesler") or {}
    vid = sesler.get(ses) or sesler.get("kadin" if ses in KADIN_ROLLER else "erkek")
    if not vid:
        return False
    import json
    import urllib.request
    model = SES_AYAR.get("eleven_model", "eleven_multilingual_v2")
    govde = {"text": metin, "model_id": model,
             "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.3, "use_speaker_boost": True}}
    if "v2_5" in model or "flash" in model or "v3" in model:
        govde["language_code"] = "tr"
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128",
                                 data=json.dumps(govde).encode(), method="POST",
                                 headers={"xi-api-key": anahtar, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=60) as y:
            open(yol, "wb").write(y.read())
        return os.path.getsize(yol) > 500
    except Exception as e:
        print("skec: ElevenLabs hatası, ücretsiz sese geçiliyor:", e)
        return False


# ---------------- seslendirme ----------------
def tts(metin, ses):
    """Metni seslendirir, mp3 yolunu döner (alınamazsa None)."""
    v, r, p = _edge_ses(ses)
    eleven = bool(os.environ.get("ELEVENLABS_API_KEY")) and SES_AYAR.get("saglayici") == "elevenlabs"
    imza = f"eleven|{SES_AYAR.get('eleven_sesler')}|{SES_AYAR.get('eleven_model')}|{ses}" if eleven else f"{v}|{r}|{p}"
    yol = os.path.join(_KLASOR, hashlib.md5(f"{imza}|{metin}".encode()).hexdigest()[:16] + ".mp3")
    if os.path.exists(yol) and os.path.getsize(yol) > 500:
        return yol
    if os.environ.get("SESSIZ") == "1":
        return None
    if eleven and _eleven(metin, ses, yol):
        DURUM["ses_ok"] += 1
        return yol
    try:
        import edge_tts
    except ImportError:
        return None
    for deneme in range(3):
        try:
            async def calis():
                await edge_tts.Communicate(metin, v, rate=r, pitch=p).save(yol)
            asyncio.run(calis())
            if os.path.exists(yol) and os.path.getsize(yol) > 500:
                DURUM["ses_ok"] += 1
                return yol
        except Exception as e:
            hata = e
            time.sleep(1.5 * (deneme + 1))
    print("skec: seslendirme alınamadı:", metin[:40], "-", locals().get("hata"))
    return None


def pcm(yol):
    ff = R.ffmpeg_yolu()
    out = subprocess.run([ff, "-v", "error", "-i", yol, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(out[: len(out) // 2 * 2])
    return a


def konus(metin, ses):
    """(örnekler, süre). Ses yoksa okuma süresi tahmini ve sessizlik."""
    yol = tts(metin, ses)
    if yol:
        try:
            a = pcm(yol)
            # baştaki/sondaki sessizliği kırp
            esik = 300
            bas = next((i for i, x in enumerate(a) if abs(x) > esik), 0)
            son = len(a) - next((i for i, x in enumerate(reversed(a)) if abs(x) > esik), 0)
            a = a[max(0, bas - 800): min(len(a), son + 1500)]
            return a, len(a) / SR
        except Exception as e:
            print("skec: ses çözülemedi:", e)
    DURUM["ses_yok"] += 1
    return None, 0.35 + len(metin) * 0.058


# ---------------- görsel parçalar ----------------
UST_BAR = 330          # sohbet başlığının alt kenarı
GORUNUR_UST, GORUNUR_ALT = UST_BAR + 30, 1480
GELEN, GIDEN = (255, 255, 255), (255, 238, 210)
YAZI_RENK, SAAT_RENK, TIK = (22, 20, 18), (140, 132, 124), (60, 150, 230)


_DUVAR = None


def duvar():
    """Sohbet arka planı: sıcak bej + silik desen."""
    global _DUVAR
    if _DUVAR is None:
        z = Image.new("RGB", (W, H), (236, 228, 214))
        d = ImageDraw.Draw(z)
        rnd = __import__("random").Random(3)
        for _ in range(120):
            x, y = rnd.uniform(0, W), rnd.uniform(0, H)
            s = rnd.uniform(14, 30)
            renk = (222, 212, 196)
            t = rnd.choice("ckyo")
            if t == "c":
                d.ellipse((x - s, y - s, x + s, y + s), outline=renk, width=4)
            elif t == "k":  # kalp
                d.ellipse((x - s, y - s / 2, x, y + s / 2), fill=renk)
                d.ellipse((x, y - s / 2, x + s, y + s / 2), fill=renk)
                d.polygon([(x - s, y + 2), (x + s, y + 2), (x, y + s * 1.3)], fill=renk)
            elif t == "y":  # yıldız
                pts = []
                for i in range(10):
                    a = math.pi / 5 * i - math.pi / 2
                    rr = s if i % 2 == 0 else s / 2.3
                    pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
                d.polygon(pts, fill=renk)
            else:  # ayakkabı izi
                d.rounded_rectangle((x - s * 0.5, y - s, x + s * 0.5, y + s * 0.6), s * 0.4, fill=renk)
                d.ellipse((x - s * 0.45, y + s * 0.7, x + s * 0.45, y + s * 1.3), fill=renk)
        _DUVAR = z
    return _DUVAR


def baslik_cubugu(isim, yaziyor):
    im = Image.new("RGBA", (W, UST_BAR), (30, 27, 24, 255))
    d = ImageDraw.Draw(im)
    y = 250
    d.line((50, y - 18, 34, y, 50, y + 18), fill=(235, 230, 222), width=7, joint="curve")
    d.ellipse((80, y - 50, 180, y + 50), fill=VURGU)
    d.text((130, y), isim[:1].upper(), font=M.F(52), fill=KOYU, anchor="mm")
    d.text((205, y - 22), isim, font=M.F(46), fill=(250, 246, 240), anchor="lm")
    d.text((205, y + 28), "yazıyor..." if yaziyor else "çevrimiçi", font=M.F(32, False),
           fill=(120, 214, 150) if yaziyor else (190, 182, 172), anchor="lm")
    for i, x in enumerate((900, 990)):  # sağdaki simgeler
        if i == 0:
            d.rounded_rectangle((x - 26, y - 18, x + 14, y + 18), 8, outline=(235, 230, 222), width=5)
            d.polygon([(x + 14, y - 4), (x + 32, y - 16), (x + 32, y + 16), (x + 14, y + 4)], fill=(235, 230, 222))
        else:
            for k in (-16, 0, 16):
                d.ellipse((x - 5, y + k - 5, x + 5, y + k + 5), fill=(235, 230, 222))
    return im


def balon(metin, giden, saat, foto=None):
    f = M.F(54, False)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    satirlar = R.satir_bol(olc, metin, f, 760) if metin else []
    lh = 70
    tw = max([olc.textlength(s, font=f) for s in satirlar] + [0])
    fw, fh = (640, 560) if foto else (0, 0)
    w = int(max(tw + 60, fw + 24 if foto else 0, 230))
    h = 22 + (fh + 14 if foto else 0) + len(satirlar) * lh + 46
    pad = 14
    im = Image.new("RGBA", (w + pad * 2 + 20, h + pad * 2), (0, 0, 0, 0))
    g = Image.new("L", im.size, 0)
    ox = pad + (0 if giden else 20)
    ImageDraw.Draw(g).rounded_rectangle((ox, pad + 5, ox + w, pad + h + 5), 30, fill=70)
    im.paste(Image.new("RGBA", im.size, (0, 0, 0, 255)), (0, 0), g.filter(ImageFilter.GaussianBlur(7)))
    d = ImageDraw.Draw(im)
    renk = GIDEN if giden else GELEN
    d.rounded_rectangle((ox, pad, ox + w, pad + h), 30, fill=renk)
    if giden:  # kuyruk
        d.polygon([(ox + w - 30, pad), (ox + w + 18, pad), (ox + w - 4, pad + 34)], fill=renk)
    else:
        d.polygon([(ox + 30, pad), (ox - 18, pad), (ox + 4, pad + 34)], fill=renk)
    y = pad + 22
    if foto:
        kart = Image.new("RGB", (fw, fh), (250, 248, 244))
        p, _ = M.kesik(foto)
        o = min(fw * 0.9 / p.width, fh * 0.9 / p.height)
        pp = p.resize((int(p.width * o), int(p.height * o)), Image.LANCZOS)
        kart.paste(pp, ((fw - pp.width) // 2, (fh - pp.height) // 2), pp)
        m = Image.new("L", (fw, fh), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, fw - 1, fh - 1), 22, fill=255)
        im.paste(kart, (ox + 12, y - 10), m)
        y += fh + 4
    for s in satirlar:
        d.text((ox + 30, y), s, font=f, fill=YAZI_RENK)
        y += lh
    fs = M.F(28, False)
    sx = ox + w - 26
    if giden:
        for k in (0, 14):
            d.line((sx - 40 + k, pad + h - 26, sx - 32 + k, pad + h - 18, sx - 18 + k, pad + h - 34), fill=TIK, width=4)
        sx -= 54
    d.text((sx, pad + h - 26), saat, font=fs, fill=SAAT_RENK, anchor="rm")
    return im, (0 if giden else 20)


def yaziyor_balonu():
    im = Image.new("RGBA", (230, 110), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20, 10, 200, 100), 30, fill=GELEN)
    d.polygon([(50, 10), (2, 10), (24, 44)], fill=GELEN)
    return im


def yaziyor_ciz(z, x, y, t):
    z.paste(*(lambda im: (im, (int(x), int(y)), im))(yaziyor_balonu()))
    d = ImageDraw.Draw(z)
    for i in range(3):
        k = (math.sin(t * 9 - i * 0.9) + 1) / 2
        cx, cy = x + 75 + i * 40, y + 55 - k * 10
        c = int(150 + 80 * (1 - k))
        d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(c, c - 6, c - 12))


def panel_yazi(metin, boy, zemin_renk):
    """Sarı panel üstünde kinetik yazı (kanca)."""
    y = M.Yazi(metin, boy, SARI, gen=W - 220)
    return y


# ---------------- zaman çizelgesi ----------------
class Skec:
    def __init__(self, isim, ben, kanca, saat="21:4"):
        self.isim, self.ben, self.kanca = isim, ben, kanca
        self.adimlar = []
        self.saat = saat

    def m(self, kim, metin, ses_metni=None):
        self.adimlar.append(("mesaj", kim, metin, ses_metni, None))
        return self

    def foto(self, kim, metin, yol, ses_metni=None):
        self.adimlar.append(("mesaj", kim, metin, ses_metni, yol))
        return self

    def ara(self, metin, ses=None, ses_metni=None):
        self.adimlar.append(("ara", ses, metin, ses_metni, None))
        return self

    def urun(self, kim, metin, yol, fiyat, psf=0, ses_metni=None):
        self.adimlar.append(("urun", kim, metin, ses_metni, (yol, fiyat, psf)))
        return self

    def kapanis(self, metin, yol, fiyat, ses_metni=None):
        self.adimlar.append(("kapanis", "anlatici", metin, ses_metni, (yol, fiyat)))
        return self


def kur(sk, wa, ig):
    """Skeçi zaman çizelgesine çevirir: (çiz(t), süre, ses_listesi, efektler)."""
    t = 0.25
    balonlar, tam, sesler, efekt, yaziyor = [], [], [], [], []
    dakika = 41
    for tur, kim, metin, ses_metni, ek in sk.adimlar:
        if tur == "mesaj":
            giden = kim == sk.ben
            a, d = konus(ses_metni or metin, kim)
            if not giden:
                yaziyor.append((t, t + 0.5))
                t += 0.5
            im, ox = balon(metin, giden, f"21:{dakika}", foto=ek)
            dakika += 1 if len(balonlar) % 2 else 0
            balonlar.append({"t": t, "im": im, "giden": giden})
            efekt.append((t, "pop"))
            if a is not None:
                sesler.append((t + 0.08, a))
            t += d + 0.15
        else:
            a, d = konus(ses_metni or metin, kim) if kim else (None, 0)
            if tur == "ara":
                sure = max(1.2, d + 0.4)
                bas_ses = 0.25
            elif tur == "urun":
                sure = max(2.4, d + 0.9)
                bas_ses = 0.35
            else:
                sure = max(3.8, d + 1.3)
                bas_ses = 0.3
            tam.append({"tur": tur, "bas": t, "son": t + sure, "metin": metin, "ek": ek, "d": d, "bas_ses": bas_ses})
            efekt.append((t, "woosh"))
            if tur in ("urun", "kapanis"):
                efekt += [(t + 0.5, "bum"), (t + 0.52, "ding")]
            if a is not None:
                sesler.append((t + bas_ses, a))
            t += sure + 0.05
    toplam = t + 0.2

    # sohbet yerleşimi (içerik koordinatı)
    y = 0
    for b in balonlar:
        b["y"] = y
        y += b["im"].height - 6
    olay = sorted([(b["t"], b["y"] + b["im"].height) for b in balonlar] +
                  [(s, (max([b["y"] + b["im"].height for b in balonlar if b["t"] <= s] + [0])) + 110) for s, _ in yaziyor])
    gorunur = GORUNUR_ALT - GORUNUR_UST

    def hedef(i):
        return max(0, olay[i][1] - gorunur) if i >= 0 else 0

    def kaydir(t):
        i = max([k for k, (ot, _) in enumerate(olay) if ot <= t] + [-1])
        if i < 0:
            return 0
        onceki = max(hedef(j) for j in range(-1, i))
        return onceki + (hedef(i) - onceki) * M.ease((t - olay[i][0]) / 0.25)

    cubuk = {False: baslik_cubugu(sk.isim, False), True: baslik_cubugu(sk.isim, True)}
    kanca = M.Yazi(sk.kanca, 70, SARI, gen=W - 230) if sk.kanca else None
    hazir = {}
    for s in tam:
        if s["tur"] == "ara":
            hazir[id(s)] = M.Yazi(s["metin"], 120, KOYU)
        elif s["tur"] == "urun":
            yol, fiyat, psf = s["ek"]
            hazir[id(s)] = (M.Yazi(s["metin"], 76, SARI, gen=W - 160), M.fiyat_damga(fiyat, psf),
                            M.rozet("Kapıda ödeme · Ücretsiz kargo", 42, M.BEYAZ, KOYU, pad=(28, 12)))
        else:
            yol, fiyat = s["ek"]
            hazir[id(s)] = (M.Yazi(s["metin"], 66, KREM, gen=W - 150), M.fiyat_damga(fiyat),
                            M.rozet("Takip et: @" + ig, 46, M.BEYAZ, KOYU, pad=(28, 10)) if ig else None)

    def kinetik_ara(s, n):
        return max(0.05, min(0.16, (s["d"] * 0.9) / max(1, n))) if s["d"] else 0.07

    def ciz(t):
        for s in tam:
            if s["bas"] <= t < s["son"] + 0.05:
                x = t - s["bas"]
                if s["tur"] == "ara":
                    z = M.arka(KOYU).copy()
                    y_ = hazir[id(s)]
                    y_.ciz(z, W / 2, 820 - y_.h / 2, x, ara=0.09)
                    return M.flas(z, x)
                if s["tur"] == "urun":
                    yz, dm, cip = hazir[id(s)]
                    z = M.arka(SARI).copy()
                    yz.ciz(z, W / 2, 230, x - s["bas_ses"], ara=kinetik_ara(s, len(yz.p)))
                    M.urun(z, s["ek"][0], W / 2, 900, x, bh=700)
                    M.koy(z, dm, 790, 1180, M.damga_olcek(x, 0.5), aci=7)
                    M.koy(z, cip, W / 2, 1440, M.pop(x - 0.8, 0.2))
                    return M.salla(M.flas(z, x), x, 0.5)
                yz, dm, igr = hazir[id(s)]
                z = M.arka(KREM).copy()
                yz.ciz(z, W / 2, 210, x - s["bas_ses"], ara=kinetik_ara(s, len(yz.p)))
                M.urun(z, s["ek"][0], W / 2, 800, x, bh=520, bw=700)
                M.koy(z, dm, 790, 1060, M.damga_olcek(x, 0.5), aci=7)
                if igr:
                    M.koy(z, igr, W / 2, 1250, M.pop(x - 0.9, 0.2))
                if x > 1.0:
                    M.cta_ciz(z, wa, x - 1.0)
                return M.salla(M.flas(z, x), x, 0.5)
        # sohbet ekranı
        z = duvar().copy()
        off = kaydir(t)
        yz = any(a <= t < b for a, b in yaziyor)
        for b in balonlar:
            if b["t"] > t:
                continue
            yy = GORUNUR_UST + b["y"] - off
            if yy + b["im"].height < UST_BAR or yy > H:
                continue
            x = W - 36 - b["im"].width if b["giden"] else 36
            s = M.pop(t - b["t"], 0.2)
            if s < 0.999:
                M.koy(z, b["im"], x + b["im"].width / 2, yy + b["im"].height / 2, s)
            else:
                z.paste(b["im"], (int(x), int(yy)), b["im"])
        if yz:
            son = max([b["y"] + b["im"].height for b in balonlar if b["t"] <= t] + [0])
            yaziyor_ciz(z, 36, GORUNUR_UST + son - off, t)
        z.paste(cubuk[yz], (0, 0), cubuk[yz])
        if kanca and t < 3.2:
            k = 1 - M.ease((t - 2.8) / 0.4) if t > 2.8 else 1
            pw, ph = W - 140, kanca.h + 70
            pan = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            ImageDraw.Draw(pan).rounded_rectangle((0, 0, pw - 1, ph - 1), 34, fill=SARI + (255,))
            kanca.ciz(pan, pw / 2, 35, t)
            M.koy(z, pan, W / 2, 1250 + (1 - k) * 500, M.pop(t, 0.25) if t < 0.3 else 1)
        return z

    return ciz, toplam, sesler, efekt


def kaydet(ciz, toplam, sesler, efekt, cikti, kapak):
    n = int(toplam * SR) + SR // 5
    mix = array.array("f", bytes(4 * n))
    for t, a in sesler:
        b = int(t * SR)
        for i in range(min(len(a), n - b)):
            mix[b + i] += a[i] / 32768.0 * 0.95
    sev = {"woosh": 0.25, "pop": 0.16, "tik": 0.2, "ding": 0.3, "bum": 0.4}
    for t, tur in efekt:
        if tur not in M._SES:
            M._SES[tur] = M._sentez(tur)
        s = M._SES[tur]
        b = int(t * SR)
        for i in range(max(0, min(len(s), n - b))):
            mix[b + i] += s[i] * sev[tur]
    tepe = max(1e-6, max(abs(x) for x in mix))
    k = min(1.0, 0.95 / tepe)
    veri = array.array("h", (int(max(-1.0, min(1.0, x * k)) * 32000) for x in mix))
    ff = R.ffmpeg_yolu()
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        import wave
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(veri.tobytes())
        p = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", cikti],
                             stdin=subprocess.PIPE)
        try:
            for i in range(int(toplam * FPS)):
                p.stdin.write(ciz(i / FPS).convert("RGB").tobytes())
        finally:
            p.stdin.close()
            p.wait()
    if p.returncode:
        raise RuntimeError("ffmpeg hata %s" % p.returncode)
    if kapak:
        ciz(1.6).convert("RGB").resize((540, 960)).save(kapak, quality=84)


# ---------------- senaryolar ----------------
def _fiyat_soz(f):
    return f"{int(f)} lira"


def _ben(cins):
    return ("kiz", "Kızım") if cins == "Kadın" else ("ogul", "Oğlum")


def s_anne(u, us, ay):
    ben, hitap = _ben(u.get("cins"))
    p, f = M.foto(u), u.get("fiyat", 0)
    ta = M.tur_adi(u)
    sk = Skec("Annem", ben, "Her annenin o klasik cümlesi")
    sk.m("anne", f"{hitap}, bu soğukta o ayakkabıyla mı çıkıyorsun?")
    sk.m("anne", "Üşürsün, hasta olursun, sonra bana gelme!")
    sk.m(ben, "Anne yaa, bir şey olmaz.")
    sk.ara("2 gün sonra...", "anlatici", "İki gün sonra")
    sk.foto(ben, f"Bak, yeni {ta}um geldi!" if ta == "bot" else "Bak, yenisi geldi!", p,
            f"Bak, yeni {ta}um geldi!" if ta == "bot" else "Bak, yenisi geldi!")
    sk.m("anne", "Aaa çok güzelmiş! Kaça aldın?")
    sk.m(ben, f"{R.tl(f)}. Kapıda ödedim, kargo da bedava.", f"{_fiyat_soz(f)}. Kapıda ödedim, kargo da bedava.")
    sk.m("anne", "Bana da al o zaman!" if u.get("cins") == "Kadın" else "Aynısından babana da al!")
    sk.m(ben, "Anne, parası?")
    sk.m("anne", "Annenim ben, ondan para mı alınır?")
    sk.kapanis("Anneni etiketle! Sipariş için profildeki WhatsApp'tan yaz, kapıda öde.", p, f)
    return sk, "Her annenin o klasik cümlesi 😅 Anneni etiketle 👇"


def s_baba(u, us, ay):
    p, f = M.foto(u), u.get("fiyat", 0)
    sk = Skec("Babam", "ogul", "Türk babası ve 15 yıllık botu")
    sk.m("baba", "Oğlum yeni bot alma, benimkini giy.")
    sk.m("ogul", "Baba, onun tabanı delik.")
    sk.m("baba", "Delik değil o, havalandırma!")
    sk.m("ogul", "15 yıllık o baba...", "On beş yıllık o baba...")
    sk.ara("Ertesi gün...", "anlatici", "Ertesi gün")
    sk.urun("ogul", "Baba bak, yenisini aldım!", p, f, u.get("psf", 0))
    sk.m("baba", "Kaça aldın bunu?")
    sk.m("ogul", f"{R.tl(f)}. Kapıda ödedim, kargo bedava.", f"{_fiyat_soz(f)}. Kapıda ödedim, kargo bedava.")
    sk.m("baba", "Hmm. Fena değil.")
    sk.m("baba", "Benim numaram 43, haberin olsun.", "Benim numaram kırk üç, haberin olsun.")
    sk.kapanis("Babanı etiketle! Sipariş için profildeki WhatsApp'tan yaz.", p, f)
    return sk, "Türk babası ve 15 yıllık botu 😂 Babanı etiketle 👇"


def s_kanka(u, us, ay):
    kadin = u.get("cins") == "Kadın"
    ben, kanka = ("kiz", "kanka_k") if kadin else ("ogul", "kanka_e")
    p, f = M.foto(u), u.get("fiyat", 0)
    ta = M.tur_adi(u)
    hitap = "Kızım" if kadin else "Kanka"
    sk = Skec("Kanka", ben, f"Arkadaşın {ta}unu fark edince" if ta == "bot" else "Arkadaşın ayakkabını fark edince")
    sk.m(kanka, f"{hitap} dün giydiğin {ta} neydi öyle?")
    sk.m(ben, "Hangisi?")
    sk.m(kanka, "Numara yapma, nereden aldın?")
    sk.m(ben, "Söylemem, sırrım o.")
    sk.m(kanka, "Lütfen! Bir hafta çay benden.")
    sk.foto(ben, "Tamam... NOVER'den. Kapıda ödemeli, kargo bedava.", p,
            "Tamam... Nover'den. Kapıda ödemeli, kargo bedava.")
    sk.m(kanka, f"{R.tl(f)} mı?! Neden daha önce söylemedin!", f"{_fiyat_soz(f)} mı? Neden daha önce söylemedin!")
    sk.kapanis("Bu ayakkabıyı soracak o arkadaşını etiketle!", p, f)
    return sk, "Her grupta 'bunu nereden aldın' diye soran biri vardır 👀 O arkadaşını etiketle 👇"


def s_maas(u, us, ay):
    ben, _ = _ben(u.get("cins"))
    p, f = M.foto(u), u.get("fiyat", 0)
    ta = M.tur_adi(u)
    sk = Skec("Cüzdanım", ben, "Maaş günü ben ve cüzdanım")
    sk.m(ben, "Maaş yattı!")
    sk.m("cuzdan", "Kira, fatura, market...")
    sk.m("cuzdan", f"Kalan: {R.tl(f)}", f"Kalan: {_fiyat_soz(f)}.")
    sk.m(ben, f"Tam {ta} parası!" if ta == "bot" else "Tam ayakkabı parası!")
    sk.m("cuzdan", "Sakın. Sakın!")
    sk.urun(ben, "Çok geç, sipariş verdim. Kapıda ödeyeceğim.", p, f, u.get("psf", 0))
    sk.m("cuzdan", "Bari kargo bedava mı?")
    sk.m(ben, "Bedava tabii!")
    sk.m("cuzdan", "Peki... Seni affettim.")
    sk.kapanis("Maaşı yatınca ilk ne alırsın? Yorumlara yaz! Sipariş için profildeki WhatsApp'tan yaz.", p, f)
    return sk, "Maaş günü ben ve cüzdanım 😅 Maaş yatınca ilk ne alırsın? Yorumlara yaz 👇"


def s_hediye(u, us, ay):
    kadin = u.get("cins") == "Kadın"
    sevgili, ben = ("kiz", "ogul") if kadin else ("ogul", "kiz")
    p, f = M.foto(u), u.get("fiyat", 0)
    gun = "Yılbaşında" if ay in (12, 1) else ("Sevgililer Günü'nde" if ay == 2 else "Doğum günümde")
    gun_ses = gun.replace("'", "")
    ara = "31 Aralık..." if ay in (12, 1) else ("14 Şubat..." if ay == 2 else "Doğum günü...")
    sk = Skec("Aşkım", ben, "Hediye krizi: bu sene çorap yok")
    sk.m(sevgili, f"{gun} bana ne alacaksın?", f"{gun_ses} bana ne alacaksın?")
    sk.m(ben, "Sürpriz!")
    sk.m(sevgili, "Geçen sene de sürpriz dedin, çorap aldın.")
    sk.m(ben, "Bu sene farklı, söz.")
    sk.ara(ara, "anlatici", ara.replace("...", "").replace("31", "Otuz bir").replace("14", "On dört"))
    sk.foto(ben, "Mutlu yıllar!" if ay in (12, 1) else "Hediyen geldi!", p)
    sk.m(sevgili, "Aşkııım bu ne güzel!", "Aşkım bu ne güzel!")
    sk.m(sevgili, "Çorap borcunu kapattın.")
    sk.kapanis("Hediye alacağın kişiyi etiketle! Sipariş için profildeki WhatsApp'tan yaz.", p, f)
    return sk, "Hediye krizi: bu sene çorap yok 🎁 Hediye alacağın kişiyi etiketle 👇"


SENARYO = {"anne": s_anne, "baba": s_baba, "kanka": s_kanka, "maas": s_maas, "hediye": s_hediye}


def uret(senaryo, us, wa, ig, cikti, kapak, ay):
    u = us[0]
    once = dict(DURUM)
    sk, ilk = SENARYO[senaryo](u, us, ay)
    ciz, toplam, sesler, efekt = kur(sk, wa, ig)
    kaydet(ciz, toplam, sesler, efekt, cikti, kapak)
    print(f"skec: {senaryo} {os.path.basename(cikti)} {toplam:.1f} sn, seslendirilen satır {DURUM['ses_ok'] - once['ses_ok']}, sessiz {DURUM['ses_yok'] - once['ses_yok']}")
    return ilk


def gunluk_sira(cins):
    return ["anne", "kanka", "maas", "hediye"] + (["baba"] if cins == "Erkek" else [])
