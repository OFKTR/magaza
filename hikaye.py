"""NOVER - Instagram hikâye görselleri ve öne çıkan kapakları.

hikaye.json'daki her öne çıkan (Kadın Bot, Babet...) için her modelden bir 1080x1920 hikâye görseli,
her öne çıkan için bir kapak ve bir 'Nasıl sipariş verilir' bilgi seti üretir.
Çıktı: site/hikaye/  (index.html = telefondan indir / linki kopyala / Paylaştım işaretle)

Çalıştırma: guncelle.py'den sonra  ->  python3 hikaye.py
"""
import html
import json
import os
import re
import sys

from PIL import Image, ImageDraw

import reels as R

W, H, KOYU, KREM, VURGU = R.W, R.H, R.KOYU, R.KREM, R.VURGU
SITE_URL = "https://noverayakkabi.com"


def kisa_ad(u):
    ad = u.get("ad", "")
    ad = re.sub(r"^\s*[A-Z0-9]{3,}[A-Z0-9\-]*\s*-\s*", "", ad)  # baştaki ürün kodu
    if " - " in ad:
        ad = ad.rsplit(" - ", 1)[0]  # sondaki renk
    if not ad.isupper():  # sondaki tedarikçi kısaltması (CKT, KRT...); tamamı büyük harfli adlarda BOT gibi kelimeleri silmesin
        ad = re.sub(r"\b[A-Z]{2,4}\b(?=\s*$)", "", ad).strip()
    if ad.isupper():
        ad = " ".join(w[:1] + w[1:].replace("I", "ı").replace("İ", "i").lower() for w in ad.split())
    dolgu = {"kadın", "erkek", "ortopedik", "bağcıksız", "rahat", "taban", "tabanlı", "ayakkabı", "ayakkabısı", "günlük", "unisex"}
    kel = [k for k in ad.split() if R.kucuk(k).replace("i", "ı") not in dolgu and R.kucuk(k) not in {R.kucuk(x) for x in dolgu}]
    s = ""
    for k in kel:
        if len(s) + len(k) + 1 > 30:
            break
        s = (s + " " + k).strip()
    return s or ad[:30]


def yaz_ortali(c, y, metin, f, renk, golge=True):
    if golge:
        c.text((W // 2 + 3, y + 3), metin, font=f, fill=(0, 0, 0), anchor="mt")
    c.text((W // 2, y), metin, font=f, fill=renk, anchor="mt")


def hikaye_gorseli(foto, ust, ad, renk_sayisi, fiyat, eski):
    im = Image.open(foto).convert("RGB")
    olc = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * olc) + 1, int(im.height * olc) + 1), Image.LANCZOS)
    x0, y0 = (im.width - W) // 2, (im.height - H) // 2
    bg = im.crop((x0, y0, x0 + W, y0 + H))
    gol = Image.new("L", (1, H))
    for y in range(H):
        gol.putpixel((0, y), int(220 * max(0.0, 1 - y / 860) ** 1.4))
    bg = Image.composite(Image.new("RGB", (W, H), KOYU), bg, gol.resize((W, H)))
    c = ImageDraw.Draw(bg)
    c.text((60, 150), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
    c.text((W - 60, 150), ust, font=R.font("Poppins-Medium.ttf", 40), fill=KREM, anchor="rm")
    fb = R.font("Poppins-Bold.ttf", 70)
    yy = 240
    for s in R.satir_bol(c, ad, fb, W - 140)[:2]:
        yaz_ortali(c, yy, s, fb, KREM)
        yy += 84
    if renk_sayisi > 1:
        yaz_ortali(c, yy + 6, f"{renk_sayisi} renk seçeneği", R.font("Poppins-Medium.ttf", 46), KREM)
        yy += 70
    yy += 20
    fp = R.font("Poppins-Bold.ttf", 88)
    if eski and eski > fiyat:
        fe = R.font("Poppins-Medium.ttf", 52)
        ew, pw = c.textlength(R.tl(eski), font=fe), c.textlength(R.tl(fiyat), font=fp)
        x = W // 2 - (ew + 30 + pw) / 2
        c.text((x, yy + 50), R.tl(eski), font=fe, fill=(190, 180, 168), anchor="lm")
        c.line((x - 4, yy + 52, x + ew + 4, yy + 48), fill=(220, 80, 70), width=6)
        c.text((x + ew + 30, yy + 50), R.tl(fiyat), font=fp, fill=VURGU, anchor="lm")
    else:
        c.text((W // 2, yy + 50), R.tl(fiyat), font=fp, fill=VURGU, anchor="mm")
    yy += 130
    fg = R.font("Poppins-Bold.ttf", 44)
    t = "Kapıda ödeme · Ücretsiz kargo"
    tw = c.textlength(t, font=fg)
    c.rounded_rectangle((W // 2 - tw / 2 - 34, yy, W // 2 + tw / 2 + 34, yy + 84), 42, fill=VURGU)
    c.text((W // 2, yy + 42), t, font=fg, fill=KOYU, anchor="mm")
    return bg


def kapak(buyuk, kucuk_yazi):
    """Öne çıkan kapağı: Instagram ortadaki daireyi gösterir, yazılar ortada."""
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    r = 430
    c.ellipse((W // 2 - r, H // 2 - r, W // 2 + r, H // 2 + r), fill=VURGU)
    boy = 190
    while boy > 60 and c.textlength(buyuk, font=R.font("Poppins-Bold.ttf", boy)) > 2 * r - 150:
        boy -= 6
    c.text((W // 2, H // 2 - 10), buyuk, font=R.font("Poppins-Bold.ttf", boy), fill=KOYU, anchor="mm")
    if kucuk_yazi:
        c.text((W // 2, H // 2 + boy // 2 + 60), kucuk_yazi, font=R.font("Poppins-Medium.ttf", 70), fill=KOYU, anchor="mm")
    return im


def bilgi_kartlari(wa):
    kartlar = [
        ("Nasıl sipariş verilir?", ["1. Sitede modeli ve", "numaranı seç", "2. WhatsApp'tan tek mesajla", "siparişini ver", "3. Kargon kapına gelsin"]),
        ("Kapıda ödeme", ["Ürünü kargocudan", "teslim alırken ödersin.", "Önceden para göndermezsin,", "risk yok."]),
        ("Ücretsiz kargo", ["Tüm siparişlerde", "kargo ücretsiz.", "Siparişin hızla", "kargoya verilir."]),
        ("Numara olmazsa?", ["Numara uymazsa değişim,", "14 gün içinde iade hakkı.", "WhatsApp'tan yazman yeterli."]),
        ("Sipariş için", ["WhatsApp", wa, "", "noverayakkabi.com"]),
    ]
    out = []
    for i, (baslik, satirlar) in enumerate(kartlar, 1):
        im = Image.new("RGB", (W, H), KOYU)
        c = ImageDraw.Draw(im)
        c.text((60, 150), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
        c.text((W - 60, 150), f"{i}/{len(kartlar)}", font=R.font("Poppins-Medium.ttf", 40), fill=KREM, anchor="rm")
        fb = R.font("Poppins-Bold.ttf", 92)
        y = 560
        for s in R.satir_bol(c, baslik, fb, W - 140):
            yaz_ortali(c, y, s, fb, VURGU, golge=False)
            y += 110
        y += 70
        for s in satirlar:
            boy = 80 if s == wa else 60
            if s:
                yaz_ortali(c, y, s, R.font("Poppins-Bold.ttf" if s == wa else "Poppins-Medium.ttf", boy), KREM, golge=False)
            y += boy + 34
        out.append(im)
    return out


def main():
    ayar_yolu = os.path.join(R.KOK, "hikaye.json")
    veri_yolu = os.path.join(R.SITE, "urunler.json")
    if not (os.path.exists(ayar_yolu) and os.path.exists(veri_yolu)):
        print("hikaye: hikaye.json veya site/urunler.json yok, atlanıyor")
        return
    ayar = json.load(open(ayar_yolu, encoding="utf-8"))
    veri = json.load(open(veri_yolu, encoding="utf-8"))
    urunler = veri.get("urunler", [])
    wa = R.wa_goster((veri.get("meta") or {}).get("wa") or "0505 037 47 19")
    hedef = os.path.join(R.SITE, "hikaye")
    os.makedirs(hedef, exist_ok=True)
    gruplar = []  # (ad, kapak dosyası, [kart sözlükleri])
    for gi, oc in enumerate(ayar.get("one_cikanlar", []), 1):
        katlar = [R.kucuk(k) for k in oc.get("kat", [])]
        uygun = [u for u in urunler if any(k in R.kucuk(u.get("kat", "")) for k in katlar)]
        modeller = {}
        for u in uygun:
            modeller.setdefault(u.get("model") or u.get("ad"), []).append(u)
        kartlar = []
        for model, us in modeller.items():
            # o modelin fotoğrafı olan ilk rengi
            u, foto = None, None
            for aday in us:
                foto = next((p for p in map(R.yerel_resim, aday.get("resim") or []) if p), None)
                if foto:
                    u = aday
                    break
            if not u:
                continue
            renkler = {R.kucuk(R.renk_adi(x)) for x in us if R.renk_adi(x)}
            dosya = f"{gi:02d}-{len(kartlar) + 1:02d}.jpg"
            try:
                hikaye_gorseli(foto, oc["ad"], kisa_ad(u), len(renkler), u.get("fiyat", 0), u.get("psf", 0)).save(
                    os.path.join(hedef, dosya), quality=84, optimize=True)
            except Exception as e:
                print("hikaye: görsel üretilemedi:", u.get("ad"), e)
                continue
            kartlar.append({"dosya": dosya, "id": str(u.get("id")), "ad": kisa_ad(u), "fiyat": u.get("fiyat", 0),
                            "renk": len(renkler), "link": f"{SITE_URL}/#u-{u.get('id')}"})
            if len(kartlar) >= oc.get("adet", 8):
                break
        if not kartlar:
            print(f"hikaye: '{oc['ad']}' için ürün yok, atlanıyor")
            continue
        kp = f"kapak-{gi:02d}.jpg"
        kapak(oc.get("kapak", oc["ad"]).upper(), oc.get("alt", "")).save(os.path.join(hedef, kp), quality=88)
        gruplar.append((oc["ad"], kp, kartlar))
        print(f"hikaye: {oc['ad']}: {len(kartlar)} görsel")
    # bilgi seti
    b = ayar.get("bilgi") or {}
    if b:
        kartlar = []
        for i, im in enumerate(bilgi_kartlari(wa), 1):
            dosya = f"bilgi-{i}.jpg"
            im.save(os.path.join(hedef, dosya), quality=88)
            kartlar.append({"dosya": dosya, "id": "bilgi-" + str(i), "ad": "Bilgi kartı " + str(i), "fiyat": 0, "renk": 0, "link": SITE_URL})
        kapak(b.get("kapak", "NASIL?"), b.get("alt", "")).save(os.path.join(hedef, "kapak-bilgi.jpg"), quality=88)
        gruplar.insert(0, (b.get("ad", "Nasıl?"), "kapak-bilgi.jpg", kartlar))
    sayfa_yaz(hedef, gruplar)
    open(os.path.join(hedef, "rapor.txt"), "w", encoding="utf-8").write(
        "\n".join(f"{ad}: {len(k)} görsel | " + "; ".join(x["ad"] + " " + R.tl(x["fiyat"]) for x in k[:4]) for ad, _, k in gruplar) + "\n")


def sayfa_yaz(hedef, gruplar):
    e = html.escape
    sekmeler = "".join(f'<button type="button" data-g="{i}" aria-pressed="{str(i == 0).lower()}">{e(ad)}<small></small></button>'
                       for i, (ad, _, _) in enumerate(gruplar))
    bolumler = ""
    for i, (ad, kp, kartlar) in enumerate(gruplar):
        k = "".join(
            f'<div class="k" data-id="{e(x["id"])}"><img src="{e(x["dosya"])}" loading="lazy" alt="{e(x["ad"])}">'
            f'<span class="tar"></span>'
            f'<div class="b"><a class="ind" href="{e(x["dosya"])}" download>İndir</a>'
            f'<button type="button" class="kop" data-l="{e(x["link"])}">Linki kopyala</button>'
            f'<button type="button" class="pay">Paylaştım</button></div></div>'
            for x in kartlar)
        bolumler += (f'<section data-g="{i}"{"" if i == 0 else " hidden"}>'
                     f'<div class="kap"><img src="{e(kp)}" alt="{e(ad)} kapağı"><div><b>"{e(ad)}" öne çıkanı</b>'
                     f'<p>Önce kapağı indir. Öne çıkanı oluştururken "Kapağı düzenle"den bu görseli seç.</p>'
                     f'<a class="ind" href="{e(kp)}" download>Kapağı indir</a></div></div>'
                     f'<div class="g">{k}</div><p class="bos" hidden>Bu öne çıkanda paylaşmadığın görsel kalmadı.</p></section>')
    sayfa = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>NOVER hikâye görselleri</title>
<style>body{{font-family:system-ui,sans-serif;background:#141210;color:#f3ede5;margin:0 auto;padding:16px;max-width:1100px}}h1{{font-size:22px;margin:4px 0}}
p,li{{color:#bdb2a5;font-size:15px}}ol{{padding-left:20px;margin:6px 0 12px}}
.t{{display:flex;gap:8px;overflow-x:auto;padding-bottom:6px;margin:10px 0;scrollbar-width:none}}.t::-webkit-scrollbar{{display:none}}
.t button,.f button{{flex:none;font:600 15px system-ui;min-height:42px;padding:0 16px;border-radius:21px;border:1.5px solid #f3ede5;background:none;color:#f3ede5}}
.t button[aria-pressed=true],.f button[aria-pressed=true]{{background:#f3ede5;color:#141210}}.t small{{margin-left:6px;opacity:.7}}
.f{{display:flex;gap:8px;margin:0 0 14px;flex-wrap:wrap}}
.kap{{display:flex;gap:14px;align-items:center;background:#211e1b;border-radius:14px;padding:12px;margin-bottom:14px}}.kap img{{width:84px;height:84px;object-fit:cover;border-radius:50%}}
.kap p{{margin:4px 0 8px;font-size:14px}}.kap .ind{{display:inline-block;padding:10px 16px}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px}}.k{{background:#211e1b;border-radius:12px;padding:8px;display:flex;flex-direction:column;gap:6px}}
.k[hidden]{{display:none}}.k.ok{{opacity:.5}}.k img{{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px}}.tar{{font-size:13px;color:#7fd39a;font-weight:700;min-height:1em}}
.b{{display:grid;gap:6px}}.b a,.b button,.kap .ind{{font:700 14px system-ui;min-height:42px;border-radius:9px;border:0;display:grid;place-items:center;text-decoration:none;cursor:pointer}}
.ind{{background:#d6b48a;color:#141210}}.kop{{background:#3a342e;color:#f3ede5}}.pay{{background:#1a9e4b;color:#fff}}.k.ok .pay{{background:#3a342e}}</style></head><body>
<h1>Hikâye görselleri</h1>
<ol><li><b>İndir</b>'e bas, görseli telefonuna kaydet.</li><li>Instagram'da hikâye oluştur, görseli seç.</li>
<li><b>Linki kopyala</b>'ya bas. Hikâyede çıkartma → <b>Bağlantı</b> seç, linki yapıştır. Ürün sayfası açılır.</li>
<li>Paylaştıktan sonra hikâyedeki <b>Öne çıkar</b>'a bas, ilgili öne çıkana ekle. Sonra burada <b>Paylaştım</b>'a bas.</li></ol>
<div class="t" role="group" aria-label="Öne çıkanlar">{sekmeler}</div>
<div class="f" role="group" aria-label="Filtre"><button type="button" data-f="0" aria-pressed="true">Paylaşmadıklarım</button><button type="button" data-f="1" aria-pressed="false">Paylaştıklarım</button><button type="button" data-f="" aria-pressed="false">Hepsi</button></div>
{bolumler or '<p>Henüz görsel yok.</p>'}
<script>
const PK='nover_hikaye_v1';let P={{}};try{{P=JSON.parse(localStorage.getItem(PK)||'{{}}')||{{}}}}catch(e){{}}
const kaydet=()=>{{try{{localStorage.setItem(PK,JSON.stringify(P))}}catch(e){{}}}};let F='0',G='0';
const ciz=()=>{{document.querySelectorAll('section').forEach(s=>{{let gor=0,kalan=0;s.hidden=s.dataset.g!==G;
s.querySelectorAll('.k').forEach(k=>{{const d=P[k.dataset.id];k.classList.toggle('ok',!!d);if(!d)kalan++;
k.querySelector('.tar').textContent=d?'✓ '+new Date(d).toLocaleDateString('tr-TR'):'';k.querySelector('.pay').textContent=d?'Geri al':'Paylaştım';
const g=F===''||(F==='1')===!!d;k.hidden=!g;if(g)gor++}});s.querySelector('.bos').hidden=gor>0;
const b=document.querySelector('.t button[data-g="'+s.dataset.g+'"]');b.querySelector('small').textContent=kalan;b.setAttribute('aria-pressed',s.dataset.g===G)}});
document.querySelectorAll('.f button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===F))}};
const kopya=(t,yazi,btn,eski)=>{{const ok=()=>{{btn.textContent='Kopyalandı ✓';setTimeout(()=>btn.textContent=eski,1500)}};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(yazi).then(ok,()=>prompt('Linki kopyala:',yazi));else prompt('Linki kopyala:',yazi)}};
document.addEventListener('click',e=>{{const t=e.target.closest('button');if(!t)return;
if(t.dataset.g!==undefined){{G=t.dataset.g;ciz();return}}if(t.dataset.f!==undefined){{F=t.dataset.f;ciz();return}}
const k=t.closest('.k');if(!k)return;
if(t.classList.contains('pay')){{const d=k.dataset.id;if(P[d])delete P[d];else P[d]=Date.now();kaydet();ciz();return}}
if(t.classList.contains('kop'))kopya(t,t.dataset.l,t,'Linki kopyala')}});
ciz();
</script></body></html>"""
    open(os.path.join(hedef, "index.html"), "w", encoding="utf-8").write(sayfa)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # görseller yüzünden site yayını asla durmasın
        print("hikaye: hata, atlanıyor:", e)
        sys.exit(0)
