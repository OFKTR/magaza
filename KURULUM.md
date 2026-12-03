# NOVER: Ücretsiz, kendi kendini güncelleyen mağaza

Bu mağaza her 3 saatte bir kendiliğinden şunları yapar:

1. Bayinin XML'ini indirir (tüm ürünler, fotoğraflar, numaralar, stoklar).
2. Satış fiyatını, KDV ve iyzico kesintisi ödendikten sonra her çiftten cebine **net 500 TL** kalacak şekilde hesaplar.
3. Her modelin stokta olan **her numarası için bir iyzico ödeme linki** oluşturur. Fiyat veya stok değişince linki günceller, numara tükenince linki kapatır, stok geri gelince yeniden açar.
4. Siteyi yeniden yayınlar.

Müşteri modeli ve numarayı seçer, **"Kartla öde"** butonuna basar, iyzico'nun güvenli sayfasında adresini ve kartını girer. Para iyzico hesabına geçer, sana e-posta veya uygulama bildirimi gelir. Sen de siparişi bayi paneline girersin.

**Aylık ücret yok.** Sadece iyzico her satıştan komisyon keser.

## Klasördekiler

| Dosya | Ne işe yarar |
|---|---|
| `ayarlar.json` | Mağaza adı, iletişim, kâr, komisyon, marka seçimi |
| `guncelle.py` | XML'i okur, fiyatları hesaplar, siteyi hazırlar |
| `iyzico_link.py` | iyzico ödeme linklerini oluşturur ve günceller |
| `sablon.html` | Mağaza sayfasının tasarımı |
| `site/index.html` | Program tarafından üretilen, ürünleri içinde olan hazır sayfa. Bilgisayarında çift tıklayıp önizleyebilirsin. |
| `.github/workflows/guncelle.yml` | 3 saatte bir otomatik çalışan görev |
| `ornek.xml` | Anahtarlar girilmeden önce sitenin dolu görünmesi için örnek katalog |

## 1. iyzico hesabını hazırla

1. iyzico.com'da üye işyeri hesabı aç. Şahıs şirketin varsa **ticari** hesap aç.
2. Panelde **Link** ürününü etkinleştir.
3. **Ayarlar** bölümünden **API anahtarı** ve **Güvenlik anahtarı**nı (secret key) kopyala.
   - Bireysel hesapta API anahtarı verilmiyorsa iyzico'ya "iyzico Link API kullanmak istiyorum" diye sor.
4. Önce deneme yapmak istersen sandbox-merchant.iyzipay.com adresinden ücretsiz **deneme hesabı** açabilirsin (gerçek para çekilmez).

## 2. GitHub'a kur (bir kerelik, yaklaşık 15 dakika)

1. github.com'da ücretsiz hesap aç.
2. **+ > New repository**. Adı `magaza`, **Public**, **Create**.
3. **uploading an existing file** bağlantısına tıkla ve bu klasörün içindekileri sürükle.
   - `.github` klasörü yüklenmezse: **Add file > Create new file**, adı `.github/workflows/guncelle.yml`, içine aynı dosyanın içeriğini yapıştır.
4. **Settings > Secrets and variables > Actions > New repository secret** ile şu 3 gizli bilgiyi ekle:

| Name | Secret |
|---|---|
| `XML_URL` | Bayi XML linkin |
| `IYZICO_API_KEY` | iyzico API anahtarı |
| `IYZICO_SECRET_KEY` | iyzico güvenlik anahtarı |

   Deneme hesabıyla test etmek için ayrıca `IYZICO_BASE_URL` = `https://sandbox-api.iyzipay.com` ekle. Gerçek satışa geçince bu satırı sil.

5. **Settings > Pages > Source** kısmında **GitHub Actions** seç.
6. **Actions** sekmesi > **Katalogu guncelle ve yayinla** > **Run workflow**.

İlk çalıştırmada yüzlerce ödeme linki oluşturulacağı için iş birkaç dakika sürer. Her turda en fazla 300 yeni link açılır, gerisi sonraki turlarda tamamlanır. Linki henüz hazır olmayan numarada sitede "Bu numaranın ödemesi hazırlanıyor" yazar.

Site adresi: `https://KULLANICIADIN.github.io/magaza/`

**XML linkini ve iyzico anahtarlarını kimseyle paylaşma, sadece Secrets bölümüne yaz.** Bu bilgiler sitede görünmez.

## 3. Ayarlar (`ayarlar.json`)

GitHub'da dosyaya tıkla, kalem simgesiyle düzenle, **Commit changes** de. Site birkaç dakikada güncellenir.

| Ayar | Anlamı | Şu anki değer |
|---|---|---|
| `net_kar_tl` | KDV ve iyzico kesintisinden sonra her çiftten cebine kalacak para | 300 |
| `alis_kdv_dahil` | XML'deki `buying_price` KDV dahil mi? | false (KDV hariç kabul edildi) |
| `kdv_orani` | Alışa eklenecek KDV | 10 |
| `odeme_komisyon_yuzde` | iyzico'nun kestiği oran (komisyonun KDV'si dahil, yuvarlak) | 4 |
| `kargo_payi_tl` | Bayi kargo ücretini senden alıyorsa çift başı kargo tutarı | 0 |
| `yuvarla` | Fiyatı yukarı yuvarlar (1.529 TL yerine 1.549 TL) | 50 |
| `sadece_markalar` | Boşsa tüm markalar satılır. Örnek: `["CHEKICH"]` | boş |
| `gizlenecek_kategoriler` / `gizlenecek_kodlar` | Satmak istemediklerin | boş |
| `ozel_fiyatlar` | Bir ürüne elle fiyat. Örnek: `{"MN002F25490SH": 1799}` | örnek |
| `satis_acik` | `false` iken site sadece vitrindir, ödeme linki oluşturulmaz. `true` iken iyzico anahtarları girilmişse linkler oluşturulur. | true |
| `arama_motorundan_gizle` | `true` iken site Google'da çıkmaz. Satışa başlayınca `false` yap. | true |
| `taksit` | Müşteriye taksit seçeneği (komisyonu artırır) | false |
| `psf_goster` | XML'deki `Price` alanını üstü çizili gösterir | false |

**Örnek hesap (bayi fiyatı 880 TL olan model, satış fiyatı 1.599 TL):**

| | TL |
|---|---|
| Müşteri öder | 1.599 |
| iyzico keser (%4) | −64 |
| Bayiye ödenir (880 + %10 KDV) | −968 |
| Devlete KDV farkı (145 − 88) | −57 |
| **Cebine kalan** | **≈ 510** |

Gelir vergisi ve aylık sabit giderler (muhasebeci gibi) bu hesaba dahil değildir. Program her çalıştığında Actions kaydına "Çift başı cebe kalan" satırını yazar.

`psf_goster` neden kapalı: XML'deki `Price` alanı alışın 3 katı ve hiç satmadığın bir fiyat. Bunu "eski fiyat" diye gösterip indirim varmış gibi yapmak indirimli satış kurallarına aykırıdır.

## Sipariş gelince ne yapacaksın?

1. iyzico'dan satış bildirimi gelir. Link adında model ve numara yazar (ör. "CST Loafer ... - 42 Numara"), müşterinin adı ve adresi de oradadır.
2. Bayi panelinden o model ve numarayı müşterinin adresine sipariş et.
3. Kargo takip numarasını müşteriye SMS veya e-posta ile ilet.
4. Faturayı (e-arşiv) kes.

## Bir şey ters giderse

- **Actions sekmesinde kırmızı çarpı:** Tıkla ve hatayı oku. XML indirilemediyse site eski haliyle yayında kalır, boş görünmez.
- **"iyzico ... hata" uyarısı:** Anahtarların doğru girildiğini ve panelde Link ürününün açık olduğunu kontrol et.

## Yayına çıkmadan önce yasal kontrol listesi

- Şahıs şirketi ve vergi levhası (alıp satmak ticari kazançtır, şirket gerekir)
- e-Arşiv fatura
- **ETBİS kaydı** (Ticaret Bakanlığı)
- Sitede **Mesafeli Satış Sözleşmesi**, **Ön Bilgilendirme Formu** ve **KVKK aydınlatma metni**
- Bayilik sözleşmesinin kendi sitende satışa ve fiyat belirlemeye izin verdiğinin teyidi

## Not: GitHub Pages ve ticari kullanım

GitHub Pages kuralları sitenin esas olarak bir e-ticaret işi için kullanılmasına izin vermiyor. Kurmak ve denemek için uygundur. Satışlar başlayınca aynı `site` klasörünü ücretsiz ve ticari kullanıma izin veren **Cloudflare Pages**'e taşımak gerekir.


## Yeni tedarikçi eklemek (saat, kemer vb.)

Site aynı anda 3 tedarikçiye kadar XML okur (`ayarlar.json` > `kaynaklar`).

1. Tedarikçiden XML linkini al.
2. GitHub > **Settings > Secrets and variables > Actions > New repository secret**
   - Name: `XML_URL_2` (üçüncü tedarikçi için `XML_URL_3`)
   - Secret: tedarikçinin XML linki
3. `ayarlar.json` içinde `"Tedarikçi 2"` adını tedarikçinin adıyla değiştirebilirsin.
4. **Actions > Run workflow**. Kayıtta "Tedarikçi 2: ... ürün eklendi" satırını görmelisin. "0 ürün" yazıyorsa XML'in formatı farklıdır, linkin ilk birkaç ürününü Claude'a gönder, etiket ayarını yapsın.

Notlar:
- KDV oranı ürünün XML'inde yazıyorsa (Tax, KDV) her ürün kendi oranıyla hesaplanır. Saat ve kemerde KDV genellikle %20, ayakkabıda %10.
- Numarası olmayan ürünlerde (saat, kemer) sitede numara seçimi çıkmaz, ödeme butonu doğrudan açılır.
- Kâr kuralları: kemer 150 TL, saat 250 TL, tişört 100 TL, diğer her şey 500 TL (`kar_kurallari`).
- Yeni tedarikçinin alış fiyatı KDV dahilse, `kaynaklar` içinde o tedarikçiye `"alis_kdv_dahil": true` ekle.

- **Ücretsiz kargo sınırı:** İstenirse bir tedarikçinin ucuz ürünleri gizlenebilir: `kaynaklar` içinde o tedarikçiye `"en_az_alis_kdv_dahil_tl": 1045` gibi bir değer ekle. Şu an kapalı.

## Kâr ve indirim düzeni (27 Kasım)

- Satış fiyatındaki net kâr: ayakkabı 300 TL, bot 350 TL (kategori "Bot"), tişört 50 TL, kemer 150 TL, saat 250 TL.
- Üstü çizili eski fiyat ve "%X indirim" etiketi otomatik: ürünün son 10 günde sitede uygulanan en düşük fiyatı bugünkünden en az %5 yüksekse gösterilir. Uydurma liste fiyatı kullanılmaz (Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği, 10 gün kuralı).
- Gerçek bir kampanya yapmak için: Fiyatları (ör. ayakkabıda 500 TL kâr) en az 10 gün sitede uygula, sonra kârı düşür. Etiket kendiliğinden çıkar.

## Kampanya planı (9 Aralık 2026)

- 27 Kasım – 8 Aralık: liste fiyatları (net kâr ayakkabı 500, bot 550, tişört 100 TL).
- 9 Aralık'tan itibaren otomatik kampanya: ayakkabı ve botta 200 TL, tişörtte 50 TL indirim (net kâr 300 / 350 / 50 TL).
- İndirim etiketi 9–18 Aralık arasında görünür, sonra fiyat normal fiyat sayılır ve etiket kalkar (10 gün kuralı).
- Ayar: `ayarlar.json` > `kampanya` (baslangic, indirim_tl) ve kâr kurallarındaki `kampanya_indirim_tl`.
- Önemli: Liste döneminde müşterilere de bu liste fiyatlarından satış yapılmalı; aksi halde "eski fiyat" gerçeği yansıtmaz.

## Kapıda ödeme (27 Kasım)

- Satışlar WhatsApp/Instagram üzerinden, satıcının kapıda ödemeli gönderimiyle yapılır; kart ödemesi (iyzico) kapalı.
- Kapıda ödeme ek ücreti 150 TL fiyatlara eklenir (`kapida_odeme_ucreti_tl`); kart komisyonu payı kaldırıldı (`odeme_komisyon_yuzde`: 0).
- Satıcı faturayı müşteri adına keser, kâr her cuma komisyon olarak IBAN'a veya bakiyeye ödenir.


## Instagram otomatik paylaşım (Aralık 2026)

Her gün hazırlanan paket (1 Reels + 1 kaydırmalı gönderi + 3 hikâye) Instagram'a **kendiliğinden** paylaşılır,
yorumlara da otomatik cevap verilir. Ücretsizdir: Instagram'ın resmi API'si ve GitHub Actions kullanılır.

| Saat (İstanbul) | Ne paylaşılır |
|---|---|
| 10:00 | Hikâye 1: günün modeli |
| 12:30 | Gönderi: aynı kategoriden 3-4 model, numaralı |
| 15:30 | Hikâye 2: A mı B mi / renkler / vitrin |
| 20:00 | Reels: günün modeli (fon müzikli) |
| 21:30 | Hikâye 3: kampanya veya bilgi kartı |

Saatler `ayarlar.json` > `instagram_otomatik` > `saatler` içinden değiştirilir. Tamamen durdurmak için `"acik": false`.

**Yorum botu:** "fiyat", "kaç", "link", "numara", "beden", "?" gibi yorumlara DM'den model linki, fiyat ve WhatsApp
gönderir, yoruma da "DM'den gönderdik" yazar. Gönderide "2" yazana 2 numaralı modelin linki gider. Beğeni yorumlarına
teşekkür eder. Şikâyet/olumsuz yorumlara **dokunmaz**, onları sen yanıtlarsın.

### Kurulum (bir kerelik, ~20 dakika, bilgisayardan)

1. **Instagram hesabı İşletme hesabı olsun:** Instagram > Ayarlar > Hesap türü ve araçlar > Profesyonel hesaba geç > İşletme.
2. **Meta geliştirici hesabı:** developers.facebook.com > Facebook hesabınla giriş > geliştirici olarak kaydol (telefon doğrulaması).
3. **Uygulama oluştur:** Uygulamalarım > Uygulama oluştur > kullanım durumu olarak
   **"Instagram'da mesajlaşmayı ve içeriği yönet"** (Manage messaging & content on Instagram) > ad: `NOVER Bot` > Oluştur.
4. Sol menü: **Instagram > Instagram girişi ile API kurulumu** (API setup with Instagram login).
   - İzinlerde şunlar açık olsun: `instagram_business_basic`, `instagram_business_content_publish`,
     `instagram_business_manage_comments`, `instagram_business_manage_messages`.
   - **Erişim belirteçleri oluştur** > **Hesap ekle** > nover.ayakkabi ile giriş yap, izinleri onayla.
   - **Belirteç oluştur** (Generate token) > çıkan uzun yazıyı kopyala.
   - Uygulama "Geliştirme" modunda kalabilir; sadece kendi hesabın için uygulama incelemesi gerekmez.
5. **GitHub > Settings > Secrets and variables > Actions > New repository secret**
   - Name: `IG_TOKEN`, Secret: kopyaladığın belirteç.
6. **(Önerilir) Anahtarın kendini yenilemesi için `GH_PAT`:** github.com/settings/personal-access-tokens >
   **Generate new token** (fine-grained) > Repository access: **Only select repositories > magaza** >
   Permissions: **Secrets: Read and write** > Generate. Çıkan yazıyı `GH_PAT` adıyla secret olarak ekle.
   Bu olmadan da çalışır; Instagram yeni bir anahtar verirse Actions kaydında uyarı çıkar, anahtarı elle yenilersin.
7. **Deneme:** Actions > **Instagram otomatik paylasim** > Run workflow > komut: `kontrol`.
   Kayıtta hesabın adı ve bugünün planı görünmeli. Sonra komut: `hikaye1` ile bir hikâyeyi hemen paylaştırıp Instagram'dan bak.
8. **Fon müziği:** `muzik/BENIOKU.md`'deki gibi 8–10 telifsiz parçayı `muzik` klasörüne yükle.
9. Artık elle paylaşma; aynı içerik iki kez çıkmasın.

### Bilmen gerekenler

- Instagram'ın API ile paylaşma sınırı günde 50-100 gönderidir; burada günde 5 paylaşım yapılır.
- API ile paylaşılan hikâyelere bağlantı, anket veya geri sayım çıkartması eklenemez. Hikâyelerdeki yazılar buna göre
  ("Mesajla yaz", "Link profilde").
- Instagram'ın kendi müzik kütüphanesi API ile eklenemez; müzik videonun içine gömülür (`muzik` klasörü).
- Bir paylaşım 3 kez başarısız olursa o gün atlanır ve Actions kırmızı olur (GitHub e-posta gönderir).
- `deneme_reels: true` yapılırsa Reels önce takip etmeyenlere gösterilir, iyi giderse Instagram kendisi herkese açar.
  Hesap uygun değilse normal Reels paylaşılır.
- GitHub, 60 gün hiç değişiklik olmayan açık depolarda zamanlanmış işleri durdurabilir. E-posta gelirse Actions'ta
  iş adına tıklayıp **Enable workflow** demen yeterli.
- Ne paylaşıldığı ve hangi yoruma cevap verildiği `instagram-kayit` dalındaki `kayit.json`'da durur.
