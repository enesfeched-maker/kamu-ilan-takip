# Trend ajanı

Durum: kullanıcı planı 16 Aralık 2026'da onayladı (sunucu olarak 3. aday seçildi). Bu PR yalnız 1. adımı getirir.

## Amaç

İnsanların o gün aradığı konuyu bulmak, elimizdeki resmî veriyle aynı gün sayfa ve video üretmek, siteye ziyaret getirmek.

## Nasıl seçer

Tarama 08:30 ve 15:30'da çalışır, ücretsizdir, yapay zekâ kullanmaz. Üç soruya da evet çıkmayan konu üretilmez:

1. Aranması artıyor mu? (Google Trends, iki rakip birden, öneri listesinde yükselme, ÖSYM tercih takvimi)
2. Resmî verimiz var mı? (açık ilan, ÖSYM kılavuzu, taban puanları)
3. Son 7 günde işlemedik mi?

Öneri listesindeki sıra arama sayısı değildir. Yalnız gün gün kendisiyle karşılaştırılır, ilk üç gün "yükseldi" denmez.

## Yaklaşımlar

| Yol | Neden seçildi / seçilmedi |
|---|---|
| Ücretsiz kod tarar, konu çıkınca Claude yazar | Seçildi: konu yoksa kota harcanmaz |
| Claude günde iki kez kendisi tarar | Boş günlerde de kota harcar |
| Hazır araç (Postiz, ücretli trend servisi) | Aylık ücret ister, resmî veriyi bilmez |

## Kurallar

- Günde en çok bir konu: bir sayfa ve bir video. Benzer sayfa varsa yenisi açılmaz, o güncellenir.
- Başlık insanların arattığı sözle yazılır; sayılar yalnız resmî veriden gelir.
- İlk üç günün taslaklarını kullanıcı onaylar.
- Video 18:00 sırasına girer; konu yoksa oradaki düzen sürer.
- Sunucu gerçek bir kişi değildir, konuşmaz, kısa tepki sahnelerinde görünür; yapay zekâ etiketi açık kalır.

## Sıra

1. Tarama ve eleme (bu PR)
2. Seçilen konuyu Claude rutinine bağlama, sayfa taslağı
3. Biçim arşivi (alanda çok izlenen videoların kalıbı)
4. Sunucu sahneleri ve 18:00 videosu
5. Panelde takvim, "gerçekten yayınlandı mı" kontrolü, haftalık ölçüm
