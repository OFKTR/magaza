"""NOVER - arama motoru (Google) dosyaları.

guncelle.py her çalıştığında bunu çağırır ve site/ klasörüne şunları yazar:
  - urun/<ad>.html     : her ürün için ayrı, Google'ın okuyabileceği sayfa (Product verisiyle)
  - <kategori>.html    : kategori sayfaları (kadin-ayakkabi.html, erkek-bot.html ...)
  - sitemap.xml        : tüm sayfaların listesi (Search Console'a bu gönderilir)
  - robots.txt         : Google'a site haritasının yerini söyler
Ana sayfaya da başlık/açıklama/canonical/sosyal medya etiketleri ve mağaza bilgisi ekler.
"""
import html
import json
import os
import re
import shutil
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

IG = ""

TR_HARF = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")


def slug(s):
    s = (s or "").translate(TR_HARF).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:80].strip("-") or "urun"


def e(s):
    return html.escape(str(s or ""), quote=True)


def tr_buyuk_kucuk(s):
    """'SIYAH' -> 'Siyah' (Türkçe i/ı'ya dikkat ederek)."""
    def kelime(w):
        if len(w) <= 3 or any(c.isdigit() for c in w):  # CST, MN002 gibi kodlar olduğu gibi kalsın
            return w
        # Bayi verisinde İ çoğunlukla düz I yazılıyor (SIYAH = SİYAH), o yüzden I -> i
        return w[0] + w[1:].replace("I", "i").replace("İ", "i").lower()
    return " ".join(kelime(w) if w.isupper() else w for w in s.split(" "))


def temiz_ad(ad):
    """'MN002 - CST Loafer Pelle Erkek Ayakkabı SIYAH' -> 'CST Loafer Pelle Erkek Ayakkabı Siyah'"""
    ad = re.sub(r"^\s*[A-Z0-9]{3,}[A-Z0-9\-]*\s*-\s*", "", ad or "")
    return tr_buyuk_kucuk(ad.strip())


CSS = """:root{color-scheme:light dark;--bg:light-dark(#fff,#141210);--ink:light-dark(#141210,#f3ede5);--soft:light-dark(#5d544b,#bdb2a5);--kraft:light-dark(#efe0cb,#2a221a);--line:light-dark(#e6dccd,#3a3027);--wa:#1a9e4b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:inherit}.wrap{max-width:1100px;margin:0 auto;padding:0 18px}
header{border-bottom:1px solid var(--line)}header .wrap{display:flex;gap:18px;align-items:center;min-height:60px;flex-wrap:nowrap}
.logo{font-weight:900;font-size:22px;letter-spacing:.06em;text-decoration:none}header nav{display:flex;gap:16px;overflow-x:auto;white-space:nowrap;max-width:100%;padding-bottom:2px}header nav a{color:var(--soft);text-decoration:none;font-size:15px}
h1{font-size:clamp(26px,4vw,40px);line-height:1.1;margin:22px 0 10px}.yol{font-size:14px;color:var(--soft);margin-top:16px}
.urun{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px;margin:10px 0 40px}
.foto img{width:100%;aspect-ratio:4/5;object-fit:cover;background:var(--kraft);border-radius:10px}
.foto .k{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:8px}.foto .k img{aspect-ratio:1}
.fiyat{font-size:30px;font-weight:800;margin:6px 0}.bedenler{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.bedenler span{border:1px solid var(--line);border-radius:8px;padding:6px 12px}
.btn{display:inline-block;background:var(--wa);color:#fff;text-decoration:none;font-weight:700;padding:14px 22px;border-radius:10px;margin:8px 8px 0 0}
.btn.ikinci{background:transparent;color:var(--ink);border:1px solid var(--line)}
ul.ozellik{padding-left:18px;color:var(--soft)}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:16px 0 40px}
.kart{text-decoration:none;display:block}.kart img,.kart .bos{width:100%;aspect-ratio:4/5;object-fit:cover;background:var(--kraft);border-radius:10px;display:block}
.kart{position:relative}.kart .yn{position:absolute;top:8px;left:8px;background:var(--wa);color:#fff;font:800 11px/1 system-ui;letter-spacing:.06em;padding:5px 7px;border-radius:4px}
.kart b{display:block;font-size:15px;margin-top:6px;font-weight:600}.kart i{font-style:normal;font-weight:800}
.ozet{border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:14px 0;font-size:15px}.ozet p{margin:4px 0}
.sss{margin:30px 0}.sss details{border-bottom:1px solid var(--line);padding:12px 0}.sss summary{cursor:pointer;font-weight:700}.sss p{color:var(--soft);margin:8px 0 0}
footer{border-top:1px solid var(--line);margin-top:30px;padding:24px 0;color:var(--soft);font-size:14px}footer a{margin-right:12px}
@media(max-width:760px){.urun{grid-template-columns:1fr}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}"""


def iskelet(baslik, aciklama, yol, govde, site, mag, kat_linkleri, ek_head="", gorsel=""):
    url = site + yol
    ig_link = ((f'<p>Instagram: <a href="https://instagram.com/{e(IG)}" rel="noopener">@{e(IG)}</a> · ' if IG else "<p>")
               + '<a href="/iade-ve-teslimat.html">Teslimat ve iade</a> · <a href="/sss.html">Sık sorulan sorular</a></p>')
    og_resim = f'<meta property="og:image" content="{e(gorsel)}">' if gorsel else ""
    menu = '<a href="/yeni-sezon.html"><b>Yeni sezon</b></a>' + "".join(f'<a href="/{s}.html">{e(a)}</a>' for a, s in kat_linkleri[:5])
    alt = "".join(f'<a href="/{s}.html">{e(a)}</a>' for a, s in kat_linkleri)
    return f"""<!doctype html>
<html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(baslik)}</title>
<meta name="description" content="{e(aciklama)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(mag)}">
<meta property="og:title" content="{e(baslik)}"><meta property="og:description" content="{e(aciklama)}">
<meta property="og:url" content="{e(url)}"><meta property="og:locale" content="tr_TR">{og_resim}
{ek_head}
<style>{CSS}</style>
</head><body>
<header><div class="wrap"><a class="logo" href="/">{e(mag)}</a><nav>{menu}</nav></div></header>
<main class="wrap">{govde}</main>
<footer><div class="wrap"><p>{e(mag)} — kadın ve erkek ayakkabı, bot, babet ve terlik. Türkiye'nin her yerine kargo, kapıda ödeme.</p><p>{alt}</p>{ig_link}</div></footer>
</body></html>"""


def tam(site, yol):
    return site + yol if (yol or "").startswith("/") else (yol or "")


# --- Kargo ve iade politikası (iade-ve-teslimat.html ile birebir aynı olmalı) ---
HAZIRLIK_GUN = (1, 3)   # siparişin kargoya verilme süresi (iş günü)
TESLIMAT_GUN = (1, 4)   # kargoda geçen süre (iş günü, tahmini)
IADE_GUN = 14


def iade_politikasi(site):
    return {"@type": "MerchantReturnPolicy", "applicableCountry": "TR",
            "returnPolicyCountry": "TR",
            "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
            "merchantReturnDays": IADE_GUN, "returnMethod": "https://schema.org/ReturnByMail",
            "returnFees": "https://schema.org/FreeReturn", "refundType": "https://schema.org/FullRefund",
            "merchantReturnLink": f"{site}/iade-ve-teslimat.html"}


def _sure(a, b):
    return {"@type": "QuantitativeValue", "minValue": a, "maxValue": b, "unitCode": "DAY"}


def kargo_detayi():
    """Ürün teklifine eklenen kargo bilgisi (ücretsiz, Türkiye geneli)."""
    return {"@type": "OfferShippingDetails",
            "shippingRate": {"@type": "MonetaryAmount", "value": 0, "currency": "TRY"},
            "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "TR"},
            "deliveryTime": {"@type": "ShippingDeliveryTime", "handlingTime": _sure(*HAZIRLIK_GUN),
                             "transitTime": _sure(*TESLIMAT_GUN)}}


def kargo_hizmeti():
    """Mağaza düzeyinde kargo politikası (Organization > hasShippingService)."""
    is_gunleri = ["https://schema.org/" + g for g in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")]
    return {"@type": "ShippingService", "name": "Ücretsiz kargo",
            "description": "Türkiye'nin 81 iline ücretsiz kargo, kapıda ödeme.",
            "handlingTime": {"@type": "ServicePeriod", "businessDays": is_gunleri,
                             "duration": _sure(*HAZIRLIK_GUN)},
            "shippingConditions": [{"@type": "ShippingConditions",
                                    "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "TR"},
                                    "shippingRate": {"@type": "MonetaryAmount", "value": 0, "currency": "TRY"},
                                    "transitTime": {"@type": "ServicePeriod", "businessDays": is_gunleri,
                                                    "duration": _sure(*TESLIMAT_GUN)}}]}


def sss_listesi(tel):
    """Müşterilerin en çok sorduğu sorular. Cevaplar iade-ve-teslimat.html ile tutarlı."""
    return [
        ("Kapıda ödeme var mı?",
         "Evet. Önceden para göndermen gerekmez; ürün kapına geldiğinde ödemeyi kargo görevlisine yaparsın."),
        ("Kargo ücretli mi, siparişim ne zaman gelir?",
         f"Kargo Türkiye'nin 81 iline ücretsiz. Siparişler genellikle {HAZIRLIK_GUN[0]}–{HAZIRLIK_GUN[1]} iş günü içinde "
         "kargoya verilir, kargo takip bilgisi sana iletilir. Teslimat süresi bulunduğun ile göre değişir."),
        ("Numara olmazsa ne oluyor?",
         "Numara olmadıysa değişim yapıyoruz. İlk değişim veya iade gönderiminin kargo ücreti bize aittir."),
        ("İade edebilir miyim?",
         f"Teslimattan sonraki {IADE_GUN} gün içinde, giyilmemiş ve kutusunda olan ürünü iade edebilirsin. "
         f"Ücret, ürün bize ulaşıp kontrol edildikten sonra en geç {IADE_GUN} gün içinde iade edilir."),
        ("Nasıl sipariş veririm?",
         f"Beğendiğin modeli aç, numaranı seç ve 'WhatsApp'tan sipariş ver' butonuna bas. "
         f"İstersen doğrudan {tel} numarasına yazabilirsin."),
        ("Hangi numarayı seçmeliyim?",
         "Normalde giydiğin numarayı seçmen yeterli. Emin değilsen WhatsApp'tan modeli ve genelde giydiğin numarayı yaz, birlikte seçelim."),
        ("NOVER nedir?",
         "NOVER; kadın ve erkek ayakkabı, bot, babet ve terlik satan bir online mağaza. "
         "Tüm siparişler ücretsiz kargo ve kapıda ödeme ile gönderilir."),
    ]


def sss_html(sorular, baslik="Sık sorulan sorular"):
    return (f'<section class="sss"><h2>{e(baslik)}</h2>'
            + "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in sorular)
            + "</section>")


def sss_ld(sorular):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in sorular]}


def jsonld(veri):
    return '<script type="application/ld+json">' + json.dumps(veri, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def uret(cikti, ayar, site_klasoru):
    site = (ayar.get("site_adresi") or "https://noverayakkabi.com").rstrip("/")
    mag = ayar.get("magaza_adi", "NOVER")
    meta = cikti.get("meta", {})
    global IG
    IG = (ayar.get("instagram") or "").strip().lstrip("@")
    urunler = [u for u in cikti.get("urunler", []) if u.get("stok", 0) > 0]
    wa = meta.get("wa") or ayar.get("whatsapp", "")
    bugun = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d")
    tel = ayar.get("telefon_yazisi") or ("+" + wa if wa else "")

    # Eski üretilmiş dosyaları temizle (stoktan kalkan ürünlerin sayfası kalmasın)
    ud = os.path.join(site_klasoru, "urun")
    shutil.rmtree(ud, ignore_errors=True)
    os.makedirs(ud, exist_ok=True)
    kat_kayit = os.path.join(site_klasoru, "_kategoriler.json")
    if os.path.exists(kat_kayit):
        for s in json.load(open(kat_kayit, encoding="utf-8")):
            p = os.path.join(site_klasoru, s + ".html")
            if os.path.exists(p):
                os.remove(p)

    # Ürün adresleri (aynı adlı iki ürün çakışmasın)
    kullanilan = set()
    for u in urunler:
        s = slug(temiz_ad(u["ad"]))
        if s in kullanilan:
            s = f"{s}-{slug(u['id'])[-8:]}"
        kullanilan.add(s)
        u["_slug"] = s
        u["_ad"] = temiz_ad(u["ad"])

    # Kategoriler: ürünün kendi kategorisi + Kadın/Erkek genel sayfası
    kategoriler = {}
    for u in urunler:
        kat = (u.get("kat") or "").strip()
        if kat:
            kategoriler.setdefault(kat, []).append(u)
        cins = u.get("cins")
        if cins:
            kategoriler.setdefault(f"{cins} Ayakkabı ve Bot", []).append(u)
    # Tek başına "Kadın Ayakkabı" gibi bir kategori zaten varsa genel sayfayla çakışmasın
    kat_slug = {k: slug(k) for k in kategoriler}
    sirali = sorted(kategoriler, key=lambda k: (-("Ayakkabı ve Bot" in k), -len(kategoriler[k]), k))
    kat_linkleri = [(k, kat_slug[k]) for k in sirali]
    with open(kat_kayit, "w", encoding="utf-8") as f:
        json.dump([kat_slug[k] for k in sirali], f)

    def fiyat_yaz(x):
        return f"{x:,.0f}".replace(",", ".") + " TL"

    def kart(u):
        r = u.get("kucuk") or (u.get("resim") or [""])[0]
        img = f'<img src="{e(r)}" alt="{e(u["_ad"])}" loading="lazy" decoding="async" width="480" height="600">' if r else '<span class="bos"></span>'
        yeni_ = '<em class="yn">YENİ SEZON</em>' if u.get("yeni") else ""
        return f'<a class="kart" href="/urun/{u["_slug"]}.html">{img}{yeni_}<b>{e(u["_ad"])}</b><i>{fiyat_yaz(u["fiyat"])}</i></a>'

    sitemap = [(site + "/", bugun, "1.0")]

    # --- Ürün sayfaları ---
    for u in urunler:
        ad_ = u["_ad"]
        resimler = u.get("resim") or []
        resimler_tam = [tam(site, r) for r in resimler]
        bedenler = [b["b"] for b in u.get("beden", []) if b.get("s", 0) > 0]
        kat = u.get("kat", "")
        aciklama_satir = [l.strip() for l in (u.get("acik") or "").split("\n") if l.strip()]
        aciklama_satir = [l for l in aciklama_satir if temiz_ad(l) != ad_]
        desc = (f"{ad_} — {fiyat_yaz(u['fiyat'])}. "
                + (f"Numaralar: {', '.join(bedenler)}. " if bedenler else "")
                + "Kapıda ödeme, ücretsiz kargo, WhatsApp'tan kolay sipariş.")[:300]
        yol = f"/urun/{u['_slug']}.html"
        mesaj = quote(f"Merhaba, {ad_} ({u.get('skod') or u['id']}) için sipariş vermek istiyorum. Numaram: ")
        foto = (f'<img src="{e(resimler[0])}" alt="{e(ad_)}">' if resimler else '<img alt="">')
        if len(resimler) > 1:
            foto += '<div class="k">' + "".join(f'<img src="{e(r)}" alt="{e(ad_)} - {i+2}" loading="lazy">' for i, r in enumerate(resimler[1:5])) + "</div>"
        kat_link = f'<a href="/{kat_slug[kat]}.html">{e(kat)}</a> › ' if kat in kat_slug else ""
        benzer = [x for x in kategoriler.get(kat, []) if x is not u][:4]
        govde = f"""<p class="yol"><a href="/">Ana sayfa</a> › {kat_link}{e(ad_)}</p>
<div class="urun"><div class="foto">{foto}</div><div>
<h1>{e(ad_)}</h1>
<p class="fiyat">{fiyat_yaz(u['fiyat'])}</p>
<div class="ozet"><p><b>Ücretsiz kargo</b> · <b>Kapıda ödeme</b> · Numara olmazsa değişim</p>
<p>{HAZIRLIK_GUN[0]}–{HAZIRLIK_GUN[1]} iş gününde kargoda · {IADE_GUN} gün içinde iade · <a href="/sss.html">Sık sorulan sorular</a></p></div>
{('<p>Stoktaki numaralar:</p><div class="bedenler">' + ''.join(f'<span>{e(b)}</span>' for b in bedenler) + '</div>') if bedenler else ''}
<a class="btn" href="https://wa.me/{e(wa)}?text={mesaj}" rel="nofollow">WhatsApp'tan sipariş ver</a>
<a class="btn ikinci" href="/#u-{e(u['id'])}">Mağazada gör</a>
{('<a class="btn ikinci" href="https://wa.me/' + e(wa) + '?text=' + quote(f"Merhaba, {ad_} ({u.get('skod') or u['id']}) için numara konusunda yardım istiyorum. Genelde giydiğim numara: ") + '" rel="nofollow">Numaranı birlikte seçelim</a>') if bedenler else ''}
<ul class="ozellik">{''.join(f'<li>{e(l)}</li>' for l in aciklama_satir[:8])}
<li>Renk: {e(tr_buyuk_kucuk(u.get('renk', '')))}</li><li>Kapıda ödeme seçeneği</li><li>Türkiye'nin her yerine kargo</li></ul>
</div></div>
{('<h2>Benzer ürünler</h2><div class="grid">' + ''.join(kart(x) for x in benzer) + '</div>') if benzer else ''}"""
        urun_ld = {
            "@context": "https://schema.org", "@type": "Product",
            "name": ad_, "sku": u.get("skod") or u["id"], "brand": {"@type": "Brand", "name": u.get("marka") or mag},
            "description": " ".join(aciklama_satir)[:500] or ad_,
            "category": kat, "color": tr_buyuk_kucuk(u.get("renk", "")),
            "offers": {"@type": "Offer", "url": site + yol, "priceCurrency": "TRY", "price": str(u["fiyat"]),
                       "availability": "https://schema.org/InStock", "itemCondition": "https://schema.org/NewCondition",
                       "seller": {"@type": "Organization", "name": mag},
                       "shippingDetails": kargo_detayi(), "hasMerchantReturnPolicy": iade_politikasi(site)},
        }
        if resimler:
            urun_ld["image"] = resimler_tam[:5]
        yol_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Ana sayfa", "item": site + "/"}]
            + ([{"@type": "ListItem", "position": 2, "name": kat, "item": f"{site}/{kat_slug[kat]}.html"}] if kat in kat_slug else [])}
        sayfa = iskelet(f"{ad_} | {mag}", desc, yol, govde, site, mag, kat_linkleri,
                        jsonld(urun_ld) + jsonld(yol_ld), resimler_tam[0] if resimler else "")
        with open(os.path.join(ud, u["_slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(sayfa)
        sitemap.append((site + yol, bugun, "0.6"))

    # --- Kategori sayfaları ---
    for k in sirali:
        lst = kategoriler[k]
        en_ucuz = min(x["fiyat"] for x in lst)
        baslik = f"{k} Modelleri ve Fiyatları | {mag}"
        desc = (f"{k}: {len(lst)} model, {fiyat_yaz(en_ucuz)}'den başlayan fiyatlarla. "
                "Kapıda ödeme, ücretsiz kargo, WhatsApp'tan kolay sipariş.")
        en_pahali = max(x["fiyat"] for x in lst)
        k_sss = [(f"{k} fiyatları ne kadar?",
                  f"NOVER'de {k.lower()} modelleri {fiyat_yaz(en_ucuz)} ile {fiyat_yaz(en_pahali)} arasında. "
                  f"Şu an {len(lst)} model stokta; fiyatlara kargo dahil.")] + sss_listesi(tel)[:5]
        govde = (f'<p class="yol"><a href="/">Ana sayfa</a> › {e(k)}</p><h1>{e(k)}</h1>'
                 f'<div class="ozet"><p><b>{len(lst)} model stokta</b>, fiyatlar {fiyat_yaz(en_ucuz)}\'den başlıyor.</p>'
                 f'<p>Ücretsiz kargo · Kapıda ödeme · Numara olmazsa değişim · {IADE_GUN} gün içinde iade</p></div>'
                 f'<p>Beğendiğin modeli açıp numaranı seç, WhatsApp\'tan yaz; kapıda ödeme ile gönderelim.</p>'
                 f'<div class="grid">{"".join(kart(x) for x in lst)}</div>' + sss_html(k_sss, f"{k} hakkında sık sorulanlar"))
        liste_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": k,
                    "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{site}/urun/{x['_slug']}.html"}
                                        for i, x in enumerate(lst[:100])]}
        sayfa = iskelet(baslik, desc, f"/{kat_slug[k]}.html", govde, site, mag, kat_linkleri,
                        jsonld(liste_ld) + jsonld(sss_ld(k_sss)), tam(site, (lst[0].get("resim") or [""])[0]))
        with open(os.path.join(site_klasoru, kat_slug[k] + ".html"), "w", encoding="utf-8") as f:
            f.write(sayfa)
        sitemap.append((f"{site}/{kat_slug[k]}.html", bugun, "0.8"))

    # --- Yeni sezon kataloğu (lookbook) ---
    yeniler = sorted([u for u in urunler if u.get("yeni")], key=lambda u: u["yeni"])
    if yeniler:
        ay = datetime.now(timezone(timedelta(hours=3)))
        sezon = (f"Sonbahar–Kış {ay.year if ay.month >= 9 else ay.year - 1}" if ay.month >= 9 or ay.month <= 2
                 else f"İlkbahar–Yaz {ay.year}")

        def bolum(baslik_, lst):
            if not lst:
                return ""
            ilk_, kalan = lst[0], lst[1:24]
            r0 = ilk_.get("resim") or [""]
            vitrin = (f'<a class="vitrin" href="/urun/{ilk_["_slug"]}.html"><img src="{e(r0[0])}" alt="{e(ilk_["_ad"])}">'
                      f'<span><small>Sezonun yenisi</small><b>{e(ilk_["_ad"])}</b><i>{fiyat_yaz(ilk_["fiyat"])}</i></span></a>')
            return (f'<section class="sezon"><h2>{e(baslik_)}</h2>{vitrin}'
                    f'<div class="grid lb">{"".join(kart(x) for x in kalan)}</div></section>')

        kadin = [u for u in yeniler if u.get("cins") == "Kadın"]
        erkek = [u for u in yeniler if u.get("cins") == "Erkek"]
        diger = [u for u in yeniler if u.get("cins") not in ("Kadın", "Erkek")]
        ek_css = """<style>.hero{background:#141210;color:#f3ede5;border-radius:14px;padding:clamp(28px,6vw,64px) clamp(20px,5vw,56px);margin:18px 0 30px}
.hero small{letter-spacing:.3em;text-transform:uppercase;color:#d6b48a;font-weight:700}.hero h1{font-size:clamp(38px,8vw,84px);margin:10px 0 8px;letter-spacing:-.03em}
.hero p{max-width:56ch;color:#bdb2a5;margin:0}.hero .btn{margin-top:20px}
.sezon h2{font-size:clamp(26px,4vw,40px);margin:34px 0 14px;letter-spacing:-.02em}
.vitrin{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:0;background:#efe0cb;border-radius:14px;overflow:hidden;text-decoration:none;color:#141210}
.vitrin img{width:100%;aspect-ratio:4/5;object-fit:cover;background:#fff;display:block}.vitrin span{padding:clamp(18px,4vw,44px);display:flex;flex-direction:column;justify-content:flex-end;gap:8px}
.vitrin small{letter-spacing:.25em;text-transform:uppercase;font-weight:700;color:#6b5338}.vitrin b{font-size:clamp(22px,3.4vw,36px);line-height:1.1}.vitrin i{font-style:normal;font-size:22px;font-weight:800}
.lb{grid-template-columns:repeat(3,minmax(0,1fr))}@media(max-width:760px){.vitrin{grid-template-columns:1fr}.lb{grid-template-columns:repeat(2,minmax(0,1fr))}}</style>"""
        govde = (f'<div class="hero"><small>NOVER · {e(sezon)}</small><h1>Yeni Sezon</h1>'
                 f'<p>Bu sezon gelen kadın ve erkek modelleri. {len(yeniler)} yeni model; ücretsiz kargo ve kapıda ödeme ile.</p>'
                 f'<a class="btn" href="https://wa.me/{e(wa)}?text={quote("Merhaba, yeni sezon modelleri hakkında bilgi almak istiyorum.")}" rel="nofollow">WhatsApp\'tan sor</a></div>'
                 + bolum("Kadın · Yeni Sezon", kadin) + bolum("Erkek · Yeni Sezon", erkek) + bolum("Yeni gelenler", diger))
        liste_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": f"Yeni Sezon {sezon}",
                    "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{site}/urun/{x['_slug']}.html"}
                                        for i, x in enumerate(yeniler[:100])]}
        sayfa = iskelet(f"Yeni Sezon Ayakkabı Modelleri {sezon} | {mag}",
                        f"{mag} yeni sezon kadın ve erkek ayakkabı, bot ve babet modelleri ({sezon}). Ücretsiz kargo, kapıda ödeme.",
                        "/yeni-sezon.html", govde, site, mag, kat_linkleri, ek_css + jsonld(liste_ld),
                        tam(site, (yeniler[0].get("resim") or [""])[0]))
        with open(os.path.join(site_klasoru, "yeni-sezon.html"), "w", encoding="utf-8") as f:
            f.write(sayfa)
        sitemap.append((f"{site}/yeni-sezon.html", bugun, "0.9"))
        print(f"Yeni sezon sayfası: {len(yeniler)} ürün ({len(kadin)} kadın, {len(erkek)} erkek)")

    # --- Sık sorulan sorular sayfası ---
    sorular = sss_listesi(tel)
    govde = (f'<p class="yol"><a href="/">Ana sayfa</a> › Sık sorulan sorular</p><h1>Sık sorulan sorular</h1>'
             f'<div class="ozet"><p><b>Kısaca:</b> Kargo ücretsiz, ödeme kapıda. Numara olmazsa değişim yapılır, '
             f'{IADE_GUN} gün içinde iade edebilirsin. Sipariş ve sorular için WhatsApp: {e(tel)}</p></div>'
             + sss_html(sorular, "Sorular ve cevaplar")
             + f'<p><a class="btn" href="https://wa.me/{e(wa)}" rel="nofollow">WhatsApp\'tan sor</a> '
               f'<a class="btn ikinci" href="/iade-ve-teslimat.html">Teslimat ve iade koşulları</a></p>')
    sayfa = iskelet(f"Sık Sorulan Sorular: Kargo, Kapıda Ödeme, Değişim ve İade | {mag}",
                    f"{mag} sık sorulan sorular: ücretsiz kargo, kapıda ödeme, numara değişimi ve {IADE_GUN} gün içinde iade.",
                    "/sss.html", govde, site, mag, kat_linkleri, jsonld(sss_ld(sorular)))
    with open(os.path.join(site_klasoru, "sss.html"), "w", encoding="utf-8") as f:
        f.write(sayfa)
    sitemap.append((f"{site}/sss.html", bugun, "0.7"))
    sitemap.append((f"{site}/iade-ve-teslimat.html", bugun, "0.5"))

    # --- llms.txt: yapay zekâ asistanları (ChatGPT, Perplexity, Claude, Gemini) için mağaza özeti ---
    llms = [f"# {mag}", "",
            f"> {mag}, Türkiye'de kadın ve erkek ayakkabı, bot, babet ve terlik satan bir online mağazadır. "
            f"Türkiye'nin 81 iline ücretsiz kargo, kapıda ödeme, numara değişimi ve {IADE_GUN} gün içinde iade.", "",
            f"- Sipariş: ürün sayfasından WhatsApp ile ({tel})",
            f"- Ödeme: kapıda ödeme (önceden para gönderilmez)",
            f"- Kargo: ücretsiz, siparişler {HAZIRLIK_GUN[0]}–{HAZIRLIK_GUN[1]} iş gününde kargoya verilir",
            f"- İade: teslimattan sonra {IADE_GUN} gün, ilk iade/değişim kargosu ücretsiz",
            f"- Stoktaki ürün sayısı: {len(urunler)}", ""]
    if IG:
        llms.append(f"- Instagram: https://www.instagram.com/{IG}/")
    llms += ["", "## Kategoriler", ""]
    for k in sirali:
        lst = kategoriler[k]
        llms.append(f"- [{k}]({site}/{kat_slug[k]}.html): {len(lst)} model, "
                    f"{fiyat_yaz(min(x['fiyat'] for x in lst))}–{fiyat_yaz(max(x['fiyat'] for x in lst))}")
    llms += ["", "## Bilgi sayfaları", "",
             f"- [Sık sorulan sorular]({site}/sss.html)",
             f"- [Teslimat, değişim ve iade]({site}/iade-ve-teslimat.html)",
             f"- [Yeni sezon]({site}/yeni-sezon.html)" if yeniler else "",
             f"- [Tüm ürünler (site haritası)]({site}/sitemap.xml)", ""]
    with open(os.path.join(site_klasoru, "llms.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(x for x in llms if x is not None))

    # --- Google Merchant Center ürün listesi ---
    try:
        import google_urunler
        google_urunler.uret(urunler, ayar, site_klasoru, lambda u: f"{site}/urun/{u['_slug']}.html")
    except Exception as ex:
        print("UYARI: Google ürün listesi üretilemedi:", ex)

    # --- sitemap.xml & robots.txt ---
    with open(os.path.join(site_klasoru, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for loc, tarih, onc in sitemap:
            f.write(f"<url><loc>{e(loc)}</loc><lastmod>{tarih}</lastmod><priority>{onc}</priority></url>\n")
        f.write("</urlset>\n")
    gizle = ayar.get("arama_motorundan_gizle", False)
    with open(os.path.join(site_klasoru, "robots.txt"), "w", encoding="utf-8") as f:
        if gizle:
            f.write("User-agent: *\nDisallow: /\n")
        else:
            # Arama ve yapay zekâ asistanlarının botları (ChatGPT araması, Perplexity, Claude, Gemini) siteyi okuyabilsin
            botlar = ["OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Perplexity-User", "Claude-SearchBot",
                      "Claude-User", "Googlebot", "Bingbot"]
            f.write("User-agent: *\nAllow: /\nDisallow: /katalog.html\n\n"
                    + "".join(f"User-agent: {b}\nAllow: /\nDisallow: /katalog.html\n\n" for b in botlar))
        f.write(f"Sitemap: {site}/sitemap.xml\n")

    # --- Ana sayfa için <head> etiketleri ve tarayıcısız da okunabilen kategori linkleri ---
    resim1 = tam(site, next(((x.get("resim") or [""])[0] for x in urunler if x.get("resim")), ""))
    magaza_ld = {
        "@context": "https://schema.org", "@type": "OnlineStore", "@id": site + "/#magaza", "name": mag, "url": site + "/",
        "description": "Kadın ve erkek ayakkabı, bot, babet ve terlik. Kapıda ödeme, ücretsiz kargo.",
        "telephone": "+" + wa if wa else None,
        "contactPoint": {"@type": "ContactPoint", "telephone": "+" + wa, "contactType": "customer service",
                         "availableLanguage": "Turkish", "areaServed": "TR"} if wa else None,
        "areaServed": "TR", "currenciesAccepted": "TRY", "paymentAccepted": "Kapıda ödeme",
        "hasMerchantReturnPolicy": iade_politikasi(site),
        "hasShippingService": kargo_hizmeti(),
    }
    if resim1:
        magaza_ld["image"] = resim1
    if IG:
        magaza_ld["sameAs"] = [f"https://www.instagram.com/{IG}/"]
    magaza_ld = {k: v for k, v in magaza_ld.items() if v}
    site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": mag, "url": site + "/"}
    dogrulama = (ayar.get("google_dogrulama") or "").strip()
    head = "\n".join(filter(None, [
        f'<link rel="canonical" href="{site}/">',
        f'<meta name="google-site-verification" content="{e(dogrulama)}">' if dogrulama else "",
        f'<meta property="og:type" content="website"><meta property="og:site_name" content="{e(mag)}">',
        f'<meta property="og:title" content="{e(ayar.get("seo_baslik", mag))}">',
        f'<meta property="og:url" content="{site}/"><meta property="og:locale" content="tr_TR">',
        f'<meta property="og:image" content="{e(resim1)}">' if resim1 else "",
        jsonld(magaza_ld), jsonld(site_ld),
    ]))
    linkler = ('<nav class="wrap seo-linkler" aria-label="Kategoriler"><h3>Kategoriler</h3><div>'
               + '<a href="/yeni-sezon.html">Yeni sezon</a>'
               + "".join(f'<a href="/{s}.html">{e(a)}</a>' for a, s in kat_linkleri)
               + '<a href="/sss.html">Sık sorulan sorular</a><a href="/iade-ve-teslimat.html">Teslimat ve iade</a>'
               + "</div></nav>")
    print(f"SEO: {len(urunler)} ürün sayfası, {len(sirali)} kategori sayfası, sitemap.xml ({len(sitemap)} adres)")
    return head, linkler
