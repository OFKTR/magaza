"""NOVER - Instagram Reels slayt videoları.

reels.json'daki her video için ürünleri bulur (ad içinde 'ara' kelimelerinin hepsi geçmeli),
her rengin ilk fotoğrafından 1080x1920 slaytlar çizer ve site/reels/<dosya>.mp4 üretir.
site/reels/index.html telefondan izleyip indirmek için basit bir sayfadır (arama motorlarına kapalı).
Müzik eklenmez: Instagram'da paylaşırken uygulamanın kendi müziği eklenir (telif sorunu olmaz).

Çalıştırma: guncelle.py'den sonra  ->  python3 reels.py
"""
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

KOK = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(KOK, "site")
W, H = 1080, 1920
SLAYT_SN, GECIS_SN, SON_SN, FPS = 1.7, 0.35, 2.2, 30
EN_FAZLA_SLAYT = 8
KOYU, KREM, VURGU = (20, 18, 16), (243, 237, 229), (214, 180, 138)


def font(ad, boy):
    for yol in (os.path.join(KOK, "fonts", ad), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(yol):
            return ImageFont.truetype(yol, boy)
    return ImageFont.load_default()


def kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def tl(n):
    return f"{int(n):,}".replace(",", ".") + " TL"


def ffmpeg_yolu():
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def renk_adi(u):
    r = (u.get("renk") or "").strip()
    if r and len(r) <= 22:
        return r.title() if r.isupper() else r
    ad = u.get("ad", "")
    if " - " in ad:
        return ad.rsplit(" - ", 1)[1].strip().title()
    return ""


_INDIRILEN = {}
RAPOR = []


def yerel_resim(yol):
    """Sitedeki küçültülmüş fotoğraf; yoksa (henüz indirilmemiş yeni ürün) orijinal adresten indirir."""
    if yol.startswith("/"):
        p = os.path.join(SITE, yol.lstrip("/"))
        return p if os.path.exists(p) else None
    if yol.startswith("http"):
        if yol in _INDIRILEN:
            return _INDIRILEN[yol]
        p = None
        try:
            import urllib.request
            req = urllib.request.Request(yol, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as yanit:
                veri = yanit.read()
            p = os.path.join(tempfile.gettempdir(), "reels_" + str(abs(hash(yol))) + ".img")
            open(p, "wb").write(veri)
            Image.open(p).verify()
        except Exception:
            p = None
        _INDIRILEN[yol] = p
        return p
    return None


def satir_bol(c, metin, f, gen):
    kelimeler, satirlar, s = metin.split(), [], ""
    for k in kelimeler:
        dene = (s + " " + k).strip()
        if c.textlength(dene, font=f) <= gen or not s:
            s = dene
        else:
            satirlar.append(s)
            s = k
    if s:
        satirlar.append(s)
    return satirlar


def slayt(foto, baslik, renk, fiyat, eski, sira, toplam):
    im = Image.open(foto).convert("RGB")
    # arka plan: fotoğrafın bulanık, karartılmış hali
    olc = max(W / im.width, H / im.height)
    bg = im.resize((int(im.width * olc) + 1, int(im.height * olc) + 1)).crop((0, 0, W, H))
    bg = bg.filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), KOYU), 0.55)
    # ürün fotoğrafı: kesilmeden, ortada
    alan_ust, alan_alt = 300, 1260
    olc = min((W - 80) / im.width, (alan_alt - alan_ust) / im.height)
    fw, fh = int(im.width * olc), int(im.height * olc)
    f2 = im.resize((fw, fh), Image.LANCZOS)
    maske = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(maske).rounded_rectangle((0, 0, fw, fh), 28, fill=255)
    x, y = (W - fw) // 2, alan_ust + (alan_alt - alan_ust - fh) // 2
    bg.paste(f2, (x, y), maske)
    c = ImageDraw.Draw(bg)
    # marka
    c.rounded_rectangle((60, 70, 300, 150), 14, fill=VURGU)
    c.text((180, 110), "NOVER", font=font("Poppins-Bold.ttf", 50), fill=KOYU, anchor="mm")
    if toplam > 1:
        c.text((W - 60, 110), f"{sira}/{toplam}", font=font("Poppins-Medium.ttf", 40), fill=KREM, anchor="rm")
    # başlık
    fb = font("Poppins-Bold.ttf", 76)
    satirlar = satir_bol(c, baslik, fb, W - 160)[:2]
    yy = 190
    for s in satirlar:
        c.text((W // 2 + 3, yy + 3), s, font=fb, fill=(0, 0, 0), anchor="mt")
        c.text((W // 2, yy), s, font=fb, fill=KREM, anchor="mt")
        yy += 92
    # renk etiketi
    if renk:
        fr = font("Poppins-Bold.ttf", 44)
        tw = c.textlength(renk, font=fr)
        c.rounded_rectangle((W // 2 - tw / 2 - 30, alan_alt - 40, W // 2 + tw / 2 + 30, alan_alt + 40), 40, fill=KREM)
        c.text((W // 2, alan_alt), renk, font=fr, fill=KOYU, anchor="mm")
    # alt panel
    c.rounded_rectangle((40, 1330, W - 40, 1640), 28, fill=KOYU)
    fp = font("Poppins-Bold.ttf", 96)
    fiyat_yazi = tl(fiyat)
    if eski and eski > fiyat:
        fe = font("Poppins-Medium.ttf", 54)
        ew = c.textlength(tl(eski), font=fe)
        pw = c.textlength(fiyat_yazi, font=fp)
        x0 = W // 2 - (ew + 30 + pw) / 2
        c.text((x0, 1420), tl(eski), font=fe, fill=(160, 150, 140), anchor="lm")
        c.line((x0 - 4, 1422, x0 + ew + 4, 1418), fill=(200, 80, 70), width=6)
        c.text((x0 + ew + 30, 1420), fiyat_yazi, font=fp, fill=VURGU, anchor="lm")
    else:
        c.text((W // 2, 1420), fiyat_yazi, font=fp, fill=VURGU, anchor="mm")
    c.text((W // 2, 1525), "Kapıda ödeme · Ücretsiz kargo", font=font("Poppins-Bold.ttf", 50), fill=KREM, anchor="mm")
    c.text((W // 2, 1595), "noverayakkabi.com", font=font("Poppins-Medium.ttf", 42), fill=(190, 180, 168), anchor="mm")
    return bg


def son_kart(wa):
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    c.rounded_rectangle((W // 2 - 260, 460, W // 2 + 260, 620), 24, fill=VURGU)
    c.text((W // 2, 540), "NOVER", font=font("Poppins-Bold.ttf", 110), fill=KOYU, anchor="mm")
    satirlar = [("Sipariş için WhatsApp", 64, KREM), (wa, 84, VURGU), ("", 40, KREM),
                ("Kapıda ödeme", 60, KREM), ("Ücretsiz kargo", 60, KREM), ("Numara olmazsa değişim", 60, KREM),
                ("", 40, KREM), ("noverayakkabi.com", 56, (190, 180, 168))]
    y = 760
    for s, b, r in satirlar:
        if s:
            c.text((W // 2, y), s, font=font("Poppins-Bold.ttf", b), fill=r, anchor="mm")
        y += b + 34
    return im


def wa_goster(wa):
    d = "".join(ch for ch in str(wa) if ch.isdigit())
    if d.startswith("90") and len(d) == 12:
        d = "0" + d[2:]
    if len(d) == 11:
        return f"{d[:4]} {d[4:7]} {d[7:9]} {d[9:]}"
    return str(wa)


def video_yap(ff, kareler, cikti):
    n = len(kareler)
    sureler = [SLAYT_SN] * (n - 1) + [SON_SN]
    girdiler = []
    for k, s in zip(kareler, sureler):
        girdiler += ["-loop", "1", "-t", f"{s + GECIS_SN:.2f}", "-i", k]
    filtre, son, ofset = [], "[0:v]", 0.0
    for i in range(1, n):
        ofset += sureler[i - 1]
        etiket = f"[x{i}]"
        filtre.append(f"{son}[{i}:v]xfade=transition=fade:duration={GECIS_SN}:offset={ofset:.2f}{etiket}")
        son = etiket
    filtre.append(f"{son}format=yuv420p,fps={FPS}[v]")
    komut = [ff, "-y", "-loglevel", "error", *girdiler, "-filter_complex", ";".join(filtre), "-map", "[v]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS), "-movflags", "+faststart", cikti]
    subprocess.run(komut, check=True)


def main():
    ayar_yolu = os.path.join(KOK, "reels.json")
    veri_yolu = os.path.join(SITE, "urunler.json")
    if not (os.path.exists(ayar_yolu) and os.path.exists(veri_yolu)):
        print("reels: reels.json veya site/urunler.json yok, atlanıyor")
        return
    ff = ffmpeg_yolu()
    if not ff:
        print("reels: ffmpeg bulunamadı, atlanıyor")
        return
    ayar = json.load(open(ayar_yolu, encoding="utf-8"))
    veri = json.load(open(veri_yolu, encoding="utf-8"))
    urunler = veri.get("urunler", [])
    wa = wa_goster((veri.get("meta") or {}).get("wa") or "0505 037 47 19")
    hedef = os.path.join(SITE, "reels")
    os.makedirs(hedef, exist_ok=True)
    yapilan = []
    for v in ayar.get("videolar", []):
        ara = [kucuk(a) for a in v.get("ara", [])]
        kat = kucuk(v.get("kat", ""))
        bulunan = [u for u in urunler if all(a in kucuk(u.get("ad", "")) for a in ara) and (not kat or kat in kucuk(u.get("kat", "")))]
        slaytlar, gorulen = [], set()
        for u in bulunan:
            r = renk_adi(u)
            anahtar = (u.get("model", ""), kucuk(r)) if r else None
            if anahtar and anahtar in gorulen:
                continue
            foto = next((p for p in map(yerel_resim, u.get("resim") or []) if p), None)
            if not foto:
                continue
            if anahtar:
                gorulen.add(anahtar)
            slaytlar.append((foto, r, u))
            if len(slaytlar) >= EN_FAZLA_SLAYT:
                break
        if len(slaytlar) == 1:  # tek renk: aynı ürünün diğer fotoğrafları
            u = slaytlar[0][2]
            for p in [yerel_resim(x) for x in (u.get("resim") or [])[1:4]]:
                if p:
                    slaytlar.append((p, slaytlar[0][1], u))
        if not slaytlar:
            RAPOR.append(f"{v.get('dosya')}: {len(bulunan)} ürün eşleşti, fotoğraf yok. Örnek: " + "; ".join(f"{u.get('ad')} | kat={u.get('kat')} | resim={(u.get('resim') or ['-'])[0]}" for u in bulunan[:2]))
            print(f"reels: '{v.get('dosya')}' için ürün/fotoğraf bulunamadı ({', '.join(v.get('ara', []))}; {len(bulunan)} ürün eşleşti)")
            continue
        fiyatlar = [u.get("fiyat", 0) for u in bulunan if u.get("fiyat")] or [s[2].get("fiyat", 0) for s in slaytlar]
        ortak_fiyat = min(fiyatlar)
        with tempfile.TemporaryDirectory() as tmp:
            kareler = []
            for i, (foto, renk, u) in enumerate(slaytlar, 1):
                yol = os.path.join(tmp, f"{i:02d}.png")
                slayt(foto, v.get("baslik", ""), renk, u.get("fiyat", ortak_fiyat), u.get("psf", 0), i, len(slaytlar)).save(yol)
                kareler.append(yol)
            yol = os.path.join(tmp, "son.png")
            son_kart(wa).save(yol)
            kareler.append(yol)
            cikti = os.path.join(hedef, v["dosya"] + ".mp4")
            try:
                video_yap(ff, kareler, cikti)
            except Exception as e:
                print(f"reels: {v['dosya']} üretilemedi: {e}")
                continue
            kapak = os.path.join(hedef, v["dosya"] + ".jpg")
            Image.open(kareler[0]).convert("RGB").resize((540, 960)).save(kapak, quality=80)
        fy = tl(ortak_fiyat) if len(set(fiyatlar)) == 1 else tl(ortak_fiyat) + "'den başlayan fiyatlarla"
        aciklama = v.get("aciklama", "").replace("{fiyat}", fy).replace("{wa}", wa)
        yapilan.append((v, len(slaytlar), ortak_fiyat, aciklama))
        print(f"reels: {v['dosya']}.mp4 hazır ({len(slaytlar)} renk/foto)")
    kartlar = "".join(
        f'<div class="k" data-d="{html.escape(v["dosya"])}"><div class="ust"><b>{html.escape(v.get("baslik", ""))}</b><span class="tar"></span></div>'
        f'<video src="{html.escape(v["dosya"])}.mp4" poster="{html.escape(v["dosya"])}.jpg" controls playsinline preload="none"></video>'
        f'<span class="alt">{n} slayt · {tl(f)}</span>'
        f'<textarea readonly rows="4">{html.escape(a)}</textarea>'
        f'<div class="b"><a class="ind" href="{html.escape(v["dosya"])}.mp4" download>İndir</a>'
        f'<button type="button" class="kop">Açıklamayı kopyala</button>'
        f'<button type="button" class="pay">Paylaştım</button></div></div>'
        for v, n, f, a in yapilan)
    sayfa = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>NOVER Reels videoları</title>
<style>body{{font-family:system-ui,sans-serif;background:#141210;color:#f3ede5;margin:0;padding:16px;max-width:1100px;margin-inline:auto}}h1{{font-size:22px;margin:4px 0}}
p,li{{color:#bdb2a5;font-size:15px}}ol{{padding-left:20px;margin:6px 0 12px}}
.f{{display:flex;gap:8px;margin:10px 0 16px;flex-wrap:wrap}}.f button{{font:600 15px system-ui;min-height:42px;padding:0 16px;border-radius:21px;border:1.5px solid #f3ede5;background:none;color:#f3ede5}}
.f button[aria-pressed=true]{{background:#f3ede5;color:#141210}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}}.k{{background:#211e1b;border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:8px}}
.k[hidden]{{display:none}}.k.ok{{opacity:.5}}.ust{{display:flex;justify-content:space-between;gap:8px;align-items:center}}.tar{{font-size:13px;color:#7fd39a;font-weight:700;white-space:nowrap}}
video{{width:100%;aspect-ratio:9/16;border-radius:10px;background:#000}}.alt{{color:#bdb2a5;font-size:14px}}
textarea{{width:100%;box-sizing:border-box;background:#141210;color:#f3ede5;border:1px solid #3a342e;border-radius:8px;padding:8px;font:14px system-ui;resize:vertical}}
.b{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}.b a,.b button{{font:700 15px system-ui;min-height:46px;border-radius:10px;border:0;display:grid;place-items:center;text-decoration:none;cursor:pointer}}
.ind{{background:#d6b48a;color:#141210}}.kop{{background:#3a342e;color:#f3ede5}}.pay{{grid-column:1/-1;background:#1a9e4b;color:#fff}}.k.ok .pay{{background:#3a342e}}</style></head><body>
<h1>Reels videoları</h1>
<ol><li><b>İndir</b> ile videoyu telefonuna kaydet.</li><li>Instagram'da + → Reels → videoyu seç, müziği uygulamadan ekle.</li>
<li><b>Açıklamayı kopyala</b>, açıklama kısmına yapıştır ve paylaş.</li><li>Sonra <b>Paylaştım</b>'a bas: video soluklaşır, tarihi yazılır. (İşaretler bu telefonda saklanır.)</li></ol>
<div class="f" role="group" aria-label="Filtre"><button type="button" data-f="0" aria-pressed="true">Paylaşmadıklarım</button><button type="button" data-f="1" aria-pressed="false">Paylaştıklarım</button><button type="button" data-f="" aria-pressed="false">Hepsi</button></div>
<div class="g" id="g">{kartlar or '<p>Henüz video yok.</p>'}</div><p id="bos" hidden>Bu listede video yok.</p>
<script>
const PK='nover_reels_v1';let P={{}};try{{P=JSON.parse(localStorage.getItem(PK)||'{{}}')||{{}}}}catch(e){{}}
const kaydet=()=>{{try{{localStorage.setItem(PK,JSON.stringify(P))}}catch(e){{}}}};let F='0';
const ciz=()=>{{let gor=0;document.querySelectorAll('.k').forEach(k=>{{const d=P[k.dataset.d];k.classList.toggle('ok',!!d);
k.querySelector('.tar').textContent=d?'✓ '+new Date(d).toLocaleDateString('tr-TR'):'';k.querySelector('.pay').textContent=d?'Paylaşılmadı olarak işaretle':'Paylaştım';
const g=F===''||(F==='1')===!!d;k.hidden=!g;if(g)gor++}});document.getElementById('bos').hidden=gor>0;
document.querySelectorAll('.f button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===F))}};
document.addEventListener('click',e=>{{const t=e.target.closest('button');if(!t)return;const k=t.closest('.k');
if(t.dataset.f!==undefined){{F=t.dataset.f;ciz();return}}
if(t.classList.contains('pay')){{const d=k.dataset.d;if(P[d])delete P[d];else P[d]=Date.now();kaydet();ciz();return}}
if(t.classList.contains('kop')){{const ta=k.querySelector('textarea');const ok=()=>{{t.textContent='Kopyalandı ✓';setTimeout(()=>t.textContent='Açıklamayı kopyala',1500)}};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(ta.value).then(ok,()=>{{ta.select();document.execCommand('copy');ok()}});else{{ta.select();document.execCommand('copy');ok()}}}}}});
ciz();
</script></body></html>"""
    adlar = [u.get("ad", "") for u in urunler if "lily" in kucuk(u.get("ad", ""))][:3]
    RAPOR.append("lily içeren adlar: " + " || ".join(adlar))
    open(os.path.join(hedef, "rapor.txt"), "w", encoding="utf-8").write("\n".join(RAPOR) + "\n")
    open(os.path.join(hedef, "index.html"), "w", encoding="utf-8").write(sayfa)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # videolar yüzünden site yayını asla durmasın
        print("reels: hata, atlanıyor:", e)
        sys.exit(0)
