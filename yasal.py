"""NOVER - yasal sayfalar (taslak).

ayarlar.json > "satici" alanları doldurulunca şu sayfalar üretilir ve sitenin altına link eklenir:
  on-bilgilendirme.html, mesafeli-satis-sozlesmesi.html, kvkk.html
Alanlar boşsa hiçbir sayfa üretilmez (yarım bilgiyle yayına çıkmasın diye).

ÖNEMLİ: Bu metinler genel taslaktır; bayi ve/veya bir hukukçu ile kontrol edilmelidir.
"""
import html
import os

ALANLAR = ["unvan", "adres", "telefon", "eposta", "vergi_no_veya_mersis"]


def e(s):
    return html.escape(str(s or ""), quote=True)


def _sayfa(baslik, govde, mag):
    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(baslik)} | {e(mag)}</title><meta name="robots" content="noindex, follow">
<style>body{{margin:0;font:16px/1.65 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#141210;background:#fff}}main{{max-width:780px;margin:0 auto;padding:24px 18px 60px}}
a{{color:inherit}}h1{{font-size:30px;line-height:1.15}}h2{{font-size:19px;margin-top:26px}}.logo{{font-weight:900;letter-spacing:.06em;text-decoration:none;font-size:22px}}
table{{border-collapse:collapse;width:100%}}td{{border-top:1px solid #e6dccd;padding:6px 8px 6px 0;vertical-align:top}}td:first-child{{font-weight:700;width:38%}}</style>
</head><body><main><a class="logo" href="/">{e(mag)}</a><h1>{e(baslik)}</h1>{govde}
<p><a href="/">← Mağazaya dön</a></p></main></body></html>"""


def uret(ayar, site_klasoru):
    s = ayar.get("satici") or {}
    eksik = [a for a in ALANLAR if not str(s.get(a, "")).strip()]
    if eksik:
        print(f"Yasal sayfalar üretilmedi; ayarlar.json > satici içinde eksik: {', '.join(eksik)}")
        return False
    mag = ayar.get("magaza_adi", "NOVER")
    site = (ayar.get("site_adresi") or "https://noverayakkabi.com").rstrip("/")
    tablo = (f"<table><tr><td>Satıcı unvanı</td><td>{e(s['unvan'])}</td></tr>"
             f"<tr><td>Adres</td><td>{e(s['adres'])}</td></tr>"
             f"<tr><td>Telefon</td><td>{e(s['telefon'])}</td></tr>"
             f"<tr><td>E-posta</td><td>{e(s['eposta'])}</td></tr>"
             f"<tr><td>Vergi no / MERSİS no</td><td>{e(s['vergi_no_veya_mersis'])}</td></tr>"
             f"<tr><td>Satış kanalı</td><td>{e(mag)} ({e(site)}) ve WhatsApp: {e(ayar.get('telefon_yazisi', ''))}</td></tr></table>")
    ortak_iade = """<p>Alıcı, ürünü teslim aldığı günden itibaren <b>14 gün</b> içinde hiçbir gerekçe göstermeden ve cezai şart ödemeden
sözleşmeden cayma hakkına sahiptir. Cayma bildirimi bu süre içinde telefon, WhatsApp veya e-posta ile yapılabilir.
Cayma hakkı kullanıldığında ürün, bildirimden itibaren 10 gün içinde satıcıya geri gönderilir; ürünün giyilmemiş,
kullanılmamış ve kutusuyla birlikte olması gerekir. Satıcı, cayma bildiriminin kendisine ulaştığı tarihten itibaren
<b>14 gün</b> içinde, teslimat masrafları dahil tahsil edilen tüm ödemeleri alıcının ödeme yaptığı yöntemle iade eder.
İlk iade/değişim gönderiminin kargo ücreti satıcıya, aynı sipariş için ikinci ve sonraki gönderimlerin kargo ücreti alıcıya aittir.</p>"""

    on = _sayfa("Ön Bilgilendirme Formu", f"""<h2>1. Satıcı bilgileri</h2>{tablo}
<h2>2. Ürün ve fiyat</h2><p>Siparişe konu ürünün adı, rengi, numarası, adedi ve vergiler dahil toplam satış fiyatı sipariş
sırasında sitede ve WhatsApp sipariş mesajında gösterilir. Kargo ücretsizdir. Kapıda ödeme seçeneğinde ek ücret alınmaz;
havale/EFT ile ödemede sitede belirtilen indirim uygulanır.</p>
<h2>3. Ödeme ve teslimat</h2><p>Ödeme kapıda (nakit/kart, kargo firmasının imkânlarına göre) veya havale/EFT ile yapılır.
Sipariş genellikle 1–3 iş günü içinde kargoya verilir; teslimat süresi her durumda sipariş tarihinden itibaren 30 günü geçmez.</p>
<h2>4. Cayma hakkı</h2>{ortak_iade}
<h2>5. Şikâyet ve itiraz</h2><p>Şikâyetler yukarıdaki iletişim bilgileriyle satıcıya iletilebilir. Tüketici, Ticaret Bakanlığınca
her yıl belirlenen parasal sınırlar dahilinde Tüketici Hakem Heyetine veya Tüketici Mahkemesine başvurabilir.</p>""", mag)

    mss = _sayfa("Mesafeli Satış Sözleşmesi", f"""<h2>Madde 1 – Taraflar</h2><p><b>Satıcı:</b></p>{tablo}
<p><b>Alıcı:</b> Siparişi veren ve sipariş sırasında adı, adresi ve telefonu alınan kişi.</p>
<h2>Madde 2 – Konu</h2><p>Bu sözleşme, alıcının {e(mag)} üzerinden siparişini verdiği ürünün satışı ve teslimi ile ilgili
olarak 6502 sayılı Tüketicinin Korunması Hakkında Kanun ve Mesafeli Sözleşmeler Yönetmeliği uyarınca tarafların hak ve
yükümlülüklerini düzenler.</p>
<h2>Madde 3 – Ürün, fiyat ve ödeme</h2><p>Ürünün türü, rengi, numarası, adedi ve vergiler dahil satış fiyatı sipariş
sırasında bildirilen bilgilerdir. Kargo ücretsizdir. Ödeme kapıda veya havale/EFT ile yapılır.</p>
<h2>Madde 4 – Teslimat</h2><p>Ürün, alıcının bildirdiği adrese kargo ile teslim edilir. Teslim süresi sipariş tarihinden itibaren
30 günü geçemez. Ürün stokta kalmamışsa satıcı alıcıyı bilgilendirir ve varsa yapılan ödemeyi 14 gün içinde iade eder.</p>
<h2>Madde 5 – Cayma hakkı</h2>{ortak_iade}
<h2>Madde 6 – Ayıplı ürün</h2><p>Teslim edilen ürün ayıplı ise alıcı, 6502 sayılı Kanun'daki seçimlik haklarını (sözleşmeden dönme,
bedel indirimi, ücretsiz onarım veya ayıpsız misli ile değiştirme) kullanabilir.</p>
<h2>Madde 7 – Uyuşmazlık</h2><p>Uyuşmazlıklarda Ticaret Bakanlığınca ilan edilen parasal sınırlar dahilinde alıcının veya satıcının
yerleşim yerindeki Tüketici Hakem Heyetleri ile Tüketici Mahkemeleri yetkilidir.</p>
<h2>Madde 8 – Yürürlük</h2><p>Alıcı, siparişi vermeden önce ön bilgilendirme formunu ve bu sözleşmeyi okuduğunu kabul eder.
Sözleşme, siparişin satıcı tarafından onaylanmasıyla yürürlüğe girer.</p>""", mag)

    kvkk = _sayfa("KVKK Aydınlatma Metni", f"""<p>6698 sayılı Kişisel Verilerin Korunması Kanunu kapsamında, veri sorumlusu sıfatıyla
aşağıda bilgileri bulunan satıcı tarafından kişisel verileriniz aşağıda açıklanan şekilde işlenmektedir.</p>{tablo}
<h2>İşlenen veriler</h2><p>Ad-soyad, telefon numarası, teslimat adresi, sipariş içeriği ve WhatsApp üzerinden yapılan yazışmalar.</p>
<h2>İşleme amaçları</h2><p>Siparişin alınması, faturalandırılması ve teslim edilmesi; iade, değişim ve müşteri taleplerinin
karşılanması; yasal yükümlülüklerin yerine getirilmesi.</p>
<h2>Hukuki sebep</h2><p>Sözleşmenin kurulması ve ifası, kanunlarda açıkça öngörülmesi ve veri sorumlusunun hukuki yükümlülüğü.</p>
<h2>Aktarım</h2><p>Verileriniz yalnızca siparişin teslimi ve faturalandırılması için ürün tedarikçisi, kargo firması ve
yasal olarak yetkili kamu kurumlarıyla paylaşılır.</p>
<h2>Haklarınız</h2><p>KVKK'nın 11. maddesi uyarınca verilerinizin işlenip işlenmediğini öğrenme, bilgi talep etme, düzeltilmesini
veya silinmesini isteme ve diğer haklarınızı kullanmak için yukarıdaki iletişim bilgilerinden başvurabilirsiniz.</p>""", mag)

    for ad, sayfa in (("on-bilgilendirme.html", on), ("mesafeli-satis-sozlesmesi.html", mss), ("kvkk.html", kvkk)):
        with open(os.path.join(site_klasoru, ad), "w", encoding="utf-8") as f:
            f.write(sayfa)
    print("Yasal sayfalar üretildi (ön bilgilendirme, mesafeli satış, KVKK)")
    return True
