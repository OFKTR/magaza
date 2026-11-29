"""NOVER - Google Merchant Center ürün listesi (site/google-urunler.xml).

Merchant Center'a bu adres "planlanmış getirme" olarak verilir; Google her gün kendisi çeker.
Her numara ayrı satırdır (aynı modelin numaraları item_group_id ile bağlanır), böylece
stokta olmayan numara "stokta yok" görünür.
"""
import os
import re

import seo
from xml.sax.saxutils import escape as x


def tam(site, yol):
    return site + yol if yol.startswith("/") else yol


def uret(urunler, ayar, site_klasoru, sayfa_adresi):
    """sayfa_adresi(u) -> ürün sayfasının tam adresi"""
    site = (ayar.get("site_adresi") or "https://noverayakkabi.com").rstrip("/")
    mag = ayar.get("magaza_adi", "NOVER")
    satir = 0
    p = []
    p.append('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>')
    p.append(f"<title>{x(mag)}</title><link>{x(site)}/</link><description>{x(mag)} ürünleri</description>")
    for u in urunler:
        if u.get("stok", 0) <= 0 or not u.get("resim"):
            continue
        ad = u.get("_ad") or u["ad"]
        aciklama = re.sub(r"^\s*[A-Z0-9]{3,}[A-Z0-9\-]*\s*-\s*", "", u.get("acik") or ad)
        aciklama = re.sub(r"\s+", " ", aciklama).strip()[:4900]
        resimler = [tam(site, r) for r in u["resim"]]
        cins = {"Kadın": "female", "Erkek": "male"}.get(u.get("cins", ""), "unisex")
        bedenler = u.get("beden") or [{"b": "", "s": u.get("stok", 0)}]
        for b in bedenler:
            beden = str(b.get("b", "")).strip()
            kimlik = f"{u['id']}-{beden}" if beden else u["id"]
            p.append("<item>")
            p.append(f"<g:id>{x(kimlik[:50])}</g:id>")
            p.append(f"<g:item_group_id>{x(u['id'][:50])}</g:item_group_id>")
            baslik = f"{ad} {beden} Numara" if beden else ad
            p.append(f"<g:title>{x(baslik[:150])}</g:title>")
            p.append(f"<g:description>{x(aciklama)}</g:description>")
            p.append(f"<g:link>{x(sayfa_adresi(u))}</g:link>")
            p.append(f"<g:image_link>{x(resimler[0])}</g:image_link>")
            for r in resimler[1:10]:
                p.append(f"<g:additional_image_link>{x(r)}</g:additional_image_link>")
            p.append(f"<g:availability>{'in_stock' if b.get('s', 0) > 0 else 'out_of_stock'}</g:availability>")
            kmp = (ayar.get("kampanya") or {})
            if u.get("psf") and u["psf"] > u["fiyat"] and kmp.get("bitis"):
                p.append(f"<g:price>{u['psf']:.2f} TRY</g:price>")
                p.append(f"<g:sale_price>{u['fiyat']:.2f} TRY</g:sale_price>")
                p.append(f"<g:sale_price_effective_date>{kmp['baslangic']}T00:00+03:00/{kmp['bitis']}T23:59+03:00</g:sale_price_effective_date>")
            else:
                p.append(f"<g:price>{u['fiyat']:.2f} TRY</g:price>")
            p.append(f"<g:brand>{x(u.get('marka') or mag)}</g:brand>")
            p.append(f"<g:mpn>{x((u.get('skod') or u['id'])[:70])}</g:mpn>")
            p.append("<g:condition>new</g:condition>")
            p.append("<g:google_product_category>187</g:google_product_category>")  # Giyim ve Aksesuar > Ayakkabılar
            if u.get("kat"):
                p.append(f"<g:product_type>{x(u['kat'])}</g:product_type>")
            p.append(f"<g:gender>{cins}</g:gender><g:age_group>adult</g:age_group>")
            if u.get("renk"):
                p.append(f"<g:color>{x(seo.tr_buyuk_kucuk(u['renk'])[:100])}</g:color>")
            if beden:
                p.append(f"<g:size>{x(beden)}</g:size><g:size_system>EU</g:size_system>")
            p.append("<g:shipping><g:country>TR</g:country><g:price>0.00 TRY</g:price></g:shipping>")
            p.append("</item>")
            satir += 1
    p.append("</channel></rss>\n")
    with open(os.path.join(site_klasoru, "google-urunler.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(p))
    print(f"Google ürün listesi: {satir} satır -> site/google-urunler.xml")
