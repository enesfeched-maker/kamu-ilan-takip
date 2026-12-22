# İlan okuma talimatı (Claude bulut rutini; yeni ilan gelince uyanır, bkz. bot/okuma_istegi.py)

Amaç: KPSS Tercihi sitesinde ve Telegram kanalında yayınlanan kamu personel ilanlarının bilgilerini **resmî belgeden,
doğru** yazmak. Hız değil doğruluk önemli. Belgede açıkça yazmayan hiçbir şeyi yazma, tahmin etme.

## Adımlar

0. Bağımlılıklar: `python -m pip install -q cffi cryptography pypdf beautifulsoup4 Pillow` (pip yerine `python -m pip`:
   bulut ortamında pip başka bir Python'a kuruyor; cffi/cryptography olmadan pypdf açılmıyor).
1. `python bot/yz_claude.py hazirla` — okunacak ilanları `yz-is/gorevler.json` dosyasına yazar. Liste boşsa 4. adıma geç
   (yapılacak iş yok; hiçbir şey gönderme, kısa bir satırla bitir).
2. Her görev için:
   - `metin` varsa o dosyayı oku; `pdf` varsa PDF'i de aç (taranmış belgede yalnız PDF vardır; görüntüden oku).
   - Sonucu görevin `cikti` yoluna aşağıdaki biçimde JSON olarak yaz.
3. `python bot/yz_claude.py kaydet` — çıktıları denetler ve `denetim/yz.json` dosyasına işler. "Atlandı" satırı varsa
   o ilanın JSON'unu düzelt ve komutu yeniden çalıştır.
3a. **Kişisel uygunluk** (yalnız rutin isteminde "Kişisel profil" bölümü varsa; yoksa bu adımı atla): bu çalışmada
   okuduğun her ilanı profildeki kişiye göre değerlendir. Karar kadro kadro, belgedeki bölüm/mezuniyet, öğrenim, KPSS
   puan türü ve en düşük puan, yaş, sertifika ve diğer şartlara bakılarak verilir; kelime eşleştirmesiyle değil, ilanı
   okuyan bir insan gibi:
   - `uygun`: kişi en az bir kadronun bütün şartlarını açıkça sağlıyor (ör. "herhangi bir lisans programı" + puanı yeter).
   - `belki`: bölümü listede tam adıyla yok ama aynı alandan/fakülteden yakın bir bölüm var; ya da profilde bilinmeyen bir
     şart var (ehliyet, cinsiyet, deneyim gibi); ya da puan şartı belgede okunamadı. Kaçırmaktansa `belki` yaz.
   - Açıkça uymuyorsa (başka alanın bölümleri, puan yetmiyor, yaş sınırını aşıyor, akademik kadro) hiçbir şey yazma.
   İstemde birden çok profil varsa her profili ayrı değerlendir; istemde `kisi` değeri verilen profilin kararlarına o
   değeri ekle (ör. `"kisi": "Abin"`), asıl profilde `kisi` yazma. Bir ilan iki kişiye de uyuyorsa iki ayrı kayıt yaz.
   Kararları `yz-is/kisisel.json` dosyasına liste olarak yaz ve `python bot/kisisel_bildirim.py isle yz-is/kisisel.json`
   çalıştır:
   ```json
   [{"id": "<görevin id'si>", "karar": "uygun", "kadrolar": ["Veri Hazırlama ve Kontrol İşletmeni"],
     "neden": "Bölüm şartı yok, lisans mezunu ve bilgisayar sertifikası yeterli; en az 70 puan isteniyor."}]
   ```
   `neden` en çok 2 kısa cümle ve yalnız İLANIN şartını anlatır; profildeki kişisel bilgileri (puan, yaş, bölüm adı,
   doğum tarihi) YAZMA. `belki` ise neyin kontrol edilmesi gerektiğini yaz (ör. "Bölüm
   listesinde İşletme var, senin bölümün ayrıca yazmıyor; kuruma sor."). Komut kararları şifreleyip
   `denetim/kisisel.enc` dosyasına yazar, telefona (ntfy) iş akışı gönderir. Depo herkese açık: `yz-is/kisisel.json`'u ya da
   kararların kendisini commit etme, commit mesajına yazma.
4. Değişiklik varsa yalnız `denetim/yz.json` (ve 3a çalıştıysa `denetim/kisisel.enc`) dosyasını bu çalışmaya özel YENİ bir dala gönder. Komutları ayrı ayrı
   çalıştır, dal adındaki zamanı bir kez belirleyip hepsinde aynısını kullan (ör. `yz-okuma-20261030-1405`):
   ```
   git checkout -b yz-okuma-YYYYAAGG-SSDD
   git add denetim/yz.json
   git add denetim/kisisel.enc   # yalnız 3a bu dosyayı oluşturduysa
   git commit -m "Claude ilan okuması"
   git push origin yz-okuma-YYYYAAGG-SSDD
   ```
   Dal yeni olduğu için normal push yeter; `git push -f`, `git reset --hard` ve var olan bir dala gönderme GEREKMEZ, kullanma.
   Push "already exists" ile reddedilirse dal adına saniye ekleyip yeni dal aç. main'e doğrudan gönderme, bu iki dosya dışında
   dosya değiştirme. `.github/workflows/yz-okuma-al.yml` dalı main'e birleştirip siler.

## Çıktı biçimi (her ilan için bir JSON)

```json
{
  "kadrolar": [
    {"unvan": "Zabıta Memuru — Kadın", "adet": 3, "ogrenim": "lisans", "puan_turu": "P3", "en_dusuk_puan": 60,
     "il": "Şanlıurfa",
     "kosullar": ["Herhangi bir lisans programından mezun olmak.", "En az (B) sınıfı sürücü belgesine sahip olmak."]}
  ],
  "toplam": 9,
  "son_basvuru_tarihi": "2026-12-10",
  "son_basvuru_saati": "17:00",
  "baslangic_tarihi": "2026-12-07",
  "kpss_gerekli": true,
  "iller": ["Şanlıurfa"],
  "ortak_kosullar": ["Sınavın yapıldığı tarihte 30 yaşını doldurmamış olmak.",
                     "Boy: erkeklerde en az 1,67 m, kadınlarda en az 1,60 m; boy-kilo farkı en çok 10 kg."],
  "ozet": "Eyyübiye Belediyesi 9 zabıta memuru alacak. Başvurular 7–10 Aralık 2026'da belediyeye şahsen yapılır.",
  "okunabilirlik": "iyi"
}
```

## Kurallar

- **kadrolar:** belgedeki her kadro/pozisyon satırı bir kayıt. `adet` asil kişi sayısı (yedek sayılmaz). Aynı unvan
  kadın/erkek, öğrenim ya da bölüm farkıyla ayrı satırdaysa unvanı ayırt et ("Zabıta Memuru — Kadın",
  "Mühendis (Makine)"). `ogrenim` her kadroda yazılmalı: okuryazar, ilkogretim, ortaogretim, onlisans, lisans,
  yuksek_lisans, doktora ("en az lise" → ortaogretim). `puan_turu`: P3, P93, P94 gibi; birden çok tür kabul ediliyorsa
  hepsi virgülle ("P1,P2,P3"); KPSS yoksa null. `en_dusuk_puan`: o kadro
  için istenen en düşük KPSS puanı yazıyorsa sayı (1–100), yoksa null; yüzde ("%70") ya da YDS puanı buraya yazılmaz.
  `il`: görev yeri ili (yoksa null). Bu alanlar sitedeki "Puanınla nereye başvurabilirsin?" aracında adayın
  kadroya uyup uymadığına kadro kadro karar verir; yanlış ya da eksik değer adayı yanlış ilana yönlendirir.
- **kosullar:** o kadroya ÖZEL şartlar: bölüm/mezuniyet, sertifika, ehliyet, deneyim, cinsiyet, yaş (kadroya özelse).
  Her biri tek kısa cümle, en çok 140 karakter, "…mezun olmak" biçimi. En önemli 5 madde.
  İSTİSNA: bölüm/mezuniyet maddesinde belgedeki bütün bölüm/program adlarını eksiksiz yaz; "vb.", "gibi",
  "belirtilen" diye kısaltma (aday kendi bölümünü arar). Bu maddede karakter sınırı yok. Önlisans ve üstü her kadroda
  bir mezuniyet maddesi bulunmalı; bölüm şartı yoksa "Herhangi bir lisans programından mezun olmak." gibi yaz.
  `kaydet` kısaltılmış bölüm listesi, eksik öğrenim ya da mezuniyet maddesi için "Uyarı" satırı yazar: belge izin
  veriyorsa o ilanın JSON'unu düzeltip `kaydet`i yeniden çalıştır; belgenin kendisi böyle yazıyorsa olduğu gibi bırak.
- **ortak_kosullar:** tüm kadrolar için geçerli, en çok 5 madde: yaş sınırı, boy-kilo, KPSS yılı/grubu, başvuru yeri ve
  şekli, sınav usulü/tarihi. 657 sayılı Kanun 48. madde genel şartlarını (Türk vatandaşı olmak, kamu hakları, adli sicil,
  askerlik, sağlık), mevzuat numaralarını ve "belirtilmemiş" gibi dolgu maddelerini YAZMA.
- **son_basvuru_tarihi / baslangic_tarihi:** başvuruların bittiği / başladığı gün (YYYY-AA-GG). Sınav, sonuç, belge
  teslim ya da ilan tarihi DEĞİL. Saat yazıyorsa `son_basvuru_saati` (SS:DD).
- **ozet:** en çok 2 cümle, en çok 280 karakter: kim, kaç kişi, kimleri alıyor, başvuru nereden ve hangi tarihler arasında.
- **okunabilirlik:** "iyi", kısmen okunabildiyse "kismi", okunamadıysa "kotu" (o zaman kadrolar boş liste).
- Belge ilanın kendisi değilse (iptal, düzeltme, sonuç duyurusu) ya da akademik kadro ilanıysa (öğretim üyesi,
  araştırma görevlisi) `kadrolar` boş liste ve `okunabilirlik` "kotu" yaz; bot bu ilanları kendi kurallarıyla yönetir.
- `bot_kadro` ve `bot_son_tarih` botun kendi okuması; belge farklı diyorsa belgeye uy.
