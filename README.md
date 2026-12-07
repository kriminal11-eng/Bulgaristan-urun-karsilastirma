# Bulgaristan Ürün Fiyat Karşılaştırma

Bir ürünü (ör. `chivas regal 12 yo 1 lt`) aynı anda şu sitelerde arar ve fiyatları
ucuzdan pahalıya sıralar:

| Mağaza | Kaynak | Kart / çoklu alım |
|---|---|---|
| VM Club (vmclub.bg) | Online mağaza araması | **VM Club kartı fiyatı** |
| Metro (shop.metro.bg) | Online mağaza (KDV dahil fiyat) | **2 adet / 3 adet kademeli fiyatlar** |
| Lidl (lidl.bg) | Lidl arama API'si | **Lidl Plus fiyatı** |
| Kaufland (kaufland.bg) | Haftalık kampanyalar | **Kaufland Card fiyatı**, "1+1 / 2+1 bedava" |
| Billa (billa.bg) | Haftalık broşür + kataloglar (metin sürümü) | **Billa Card / Billa App fiyatı** |
| DrinkLink (drinklink.bg) | Deneniyor | Site Cloudflare korumasıyla otomatik erişimi engelliyor; engel kalkarsa kendiliğinden çalışır |

- En ucuz satır **yeşil**, en pahalı satır **kırmızı** gösterilir.
- Satıra tıklayınca ürünün sayfası açılır.
- **En iyi fiyat** sütunu kart fiyatlarını ve çoklu alım indirimlerini hesaba katar. Bunlar üstteki kutularla açılıp kapatılabilir.
- **€ / litre** sütunu farklı boyları karşılaştırmanızı sağlar.
- Kaufland ve Billa'nın online mağazası yoktur. Bu yüzden sadece o hafta kampanyada olan ürünler görünür.

## Kurulum ve çalıştırma

1. [Python 3.10+](https://www.python.org/downloads/) kurun (Windows'ta kurulumda **"Add python.exe to PATH"** kutusunu işaretleyin).
2. Bu klasörü indirin (GitHub → **Code → Download ZIP**) ve bir yere çıkarın.
3. **Windows:** `baslat.bat` dosyasına çift tıklayın.
   **macOS / Linux:** terminalde `./baslat.sh`
4. Tarayıcıda `http://127.0.0.1:8000` kendiliğinden açılır. İlk çalıştırmada kurulum bir dakika kadar sürer.

Program tamamen kendi bilgisayarınızda çalışır. Hiçbir yapay zekâ servisi kullanmaz ve ücretsizdir.

## Hız: önbellek ve kütüphane

- Her arama `data/fiyatlar.db` dosyasına kaydedilir. Aynı arama birkaç saat içinde tekrar yapılırsa siteler yeniden sorgulanmaz ve sonuç anında gelir.
- **Yenile** düğmesi önbelleği atlayıp güncel fiyatları çeker.
- **Kütüphanede ara** düğmesi internete çıkmadan şimdiye kadar görülen tüm ürünlerde arar.
- 📈 düğmesi o ürünün kayıtlı günlük fiyat geçmişini gösterir.

## Arama ipuçları

- Latin ya da Kiril harfleriyle yazabilirsiniz: `chivas`, `Чивас`.
- Hacim `1 lt`, `0.7`, `700 ml`, `70cl`, `1л` şeklinde yazılabilir.
- Yaş `12 yo`, `12 years`, `12 yıllık` şeklinde yazılabilir.
- `viski`, `votka`, `cin`, `bira`, `şarap` gibi Türkçe kategori kelimeleri anlaşılır.
- Siteler en iyi Bulgarca veya marka adıyla sonuç verir (`мляко`, `Coca Cola`).

## Yeni site eklemek

**WooCommerce veya Shopify tabanlı siteler için kod gerekmez.** `sites.json` dosyasına ekleyin:

```json
{
  "disabled": [],
  "sites": [
    {"id": "ornek", "name": "Örnek Shop", "type": "woocommerce", "base_url": "https://ornek.bg", "color": "#7b2"},
    {"id": "baska", "name": "Başka Shop", "type": "shopify", "base_url": "https://baska.bg"}
  ]
}
```

Bir mağazayı kapatmak için `id` değerini `disabled` listesine yazın (ör. `"disabled": ["drinklink"]`).

Diğer siteler için `app/scrapers/` klasörüne yeni bir adaptör eklenir (`vmclub.py` örnek alınabilir). Ardından `app/scrapers/__init__.py` içindeki `BUILTIN` listesine eklenir.

## Ayarlar

- Metro fiyatları mağazaya göre değişebilir. Varsayılan mağaza `00010`'dur. Değiştirmek için `METRO_STORE_ID` ortam değişkenini ayarlayın. Geçerli değerler: `00010`–`00016`, `00020`–`00022`, `00025`, `00042`.
- Sitelerin yapısı değişirse ilgili adaptör güncellenmelidir. Bu durumda arayüzde o mağaza "erişilemedi" veya "0 sonuç" olarak görünür.

## Proje yapısı

```
run.py                 başlatıcı (web sunucusu)
app/main.py            web API'si
app/engine.py          tüm mağazaları paralel arama + filtreleme
app/matching.py        sorgu ayrıştırma (hacim, yaş, Kiril-Latin)
app/storage.py         SQLite önbellek, kütüphane, fiyat geçmişi
app/scrapers/*.py      mağaza adaptörleri
app/static/            arayüz (HTML/CSS/JS)
```
