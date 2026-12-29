"""Yapay zekâ asistanları (ChatGPT, Gemini, Perplexity…) ve arama motorları için okunur içerik.

- llms.txt: sitenin ne olduğunu ve açık ilanları JavaScript gerektirmeden düz metinle anlatır (ana sayfa JS ile dolar).
- /hakkimizda/#sss: kısa soru-cevaplar; asistanlar bu tür net cevapları alıntılar.
"""
import json
from datetime import date

OGRENIM_AD = {'lisans': 'lisans', 'onlisans': 'önlisans', 'ortaogretim': 'ortaöğretim', 'ilkogretim': 'ilköğretim'}
AYLAR = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
LLMS_EN_COK = 150

SSS = [
    ('KPSS Tercihi nedir?',
     'KPSS Tercihi (kpsstercihi.com), kamu kurumlarının personel alım ilanlarını resmî kaynaklardan toplayıp tek listede gösteren '
     'ücretsiz bir sitedir. KPSS\'li ve KPSS\'siz, memur, sözleşmeli personel ve işçi alımları kurum, il, öğrenim düzeyi ve son başvuru '
     'tarihiyle birlikte listelenir.'),
    ('Güncel kamu personel alım ilanlarını nereden takip edebilirim?',
     'kpsstercihi.com ana sayfasında açık ilanlar son başvuru tarihine göre listelenir; yeni ilanlar ayrıca Telegram kanalı '
     '@kpsstercihi üzerinden anında paylaşılır.'),
    ('İlanlar ne sıklıkla güncellenir?',
     'Kaynaklar gün boyunca yaklaşık 30 dakikada bir taranır. Yeni ilan, son başvuru tarihi değişikliği veya iptal olduğunda liste kendiliğinden güncellenir.'),
    ('Site ücretli mi, üyelik gerekiyor mu?',
     'Hayır. Site tamamen ücretsizdir ve üyelik gerekmez. Kaydettiğin ilanlar yalnızca kendi tarayıcında saklanır.'),
    ('Başvuruyu KPSS Tercihi üzerinden mi yapıyorum?',
     'Hayır. Her ilan sayfasında kurumun resmî başvuru bağlantısı bulunur; başvuru kurumun belirttiği yerden (çoğunlukla Kariyer Kapısı '
     'veya e-Devlet) yapılır. Başvurmadan önce resmî ilan metnini okumalısın.'),
    ('KPSS puanımla hangi kadrolara yerleşebilirim?',
     'Tercih robotuna (kpsstercihi.com/puanlar/) puanını ve puan türünü girersen geçmiş KPSS yerleştirmelerinde bu puanın yettiği kadroları görürsün.'),
    ('KPSS taban puanlarına nereden bakabilirim?',
     'kpsstercihi.com/kpss-taban-puanlari/ sayfasında lisans, önlisans ve ortaöğretim kadrolarının dönem dönem en düşük ve en yüksek '
     'yerleşme puanları ÖSYM verilerinden derlenmiştir.'),
    ('Kamu personel alımı sonuçlarını nereden görebilirim?',
     'kpsstercihi.com/sonuclar/ sayfasında kurumların kendi sitelerinde yayımladığı sınav ve aday listesi duyuruları resmî bağlantılarıyla '
     'listelenir. Kesin sonuç için ilgili kurumun duyurusu esas alınır.'),
    ('KPSS şartı olmayan kamu ilanları da var mı?',
     'Evet. Belediye, üniversite ve İŞKUR üzerinden yapılan bazı alımlarda KPSS şartı aranmaz; bu ilanlar da listede yer alır ve ilan '
     'kartında KPSS şartı olmadığı belirtilir.'),
    ('Zabıt katipliği klavye sınavına nasıl çalışabilirim?',
     'kpsstercihi.com/katiplik/ sayfasında Adalet Bakanlığı değerlendirme kriterleriyle puanlanan 3 dakikalık klavye deneme sınavı, '
     'Bakanlığın yayımladığı 2025 resmî sınav metinleri, klavye dersleri, hız testi ve klavye oyunları ücretsiz olarak yer alır.'),
]


def _tarih(gun):
    try:
        d = date.fromisoformat(str(gun)[:10])
    except ValueError:
        return ''
    return f'{d.day} {AYLAR[d.month - 1]} {d.year}'


def llms_tam_metni(kayitlar, base, simdi, sayfasi_olan=None, puan_bilgileri=None):
    """llms-full.txt: tüm açık ilanlar ve sık sorulan soruların cevapları; asistan tek dosyadan cevap verebilsin."""
    sss = ''.join(f'\n### {s}\n{c}\n' for s, c in SSS)
    return llms_metni(kayitlar, base, simdi, sayfasi_olan, None, puan_bilgileri) + '\n## Sık sorulan sorular\n' + sss


def _yeni_kadrolar(base):
    """Yeni tercih kılavuzunun kadro sayfası (acilan_kadrolar) varsa llms.txt satırı."""
    from pathlib import Path
    import acilan_kadrolar as ak
    import saglik_alimi as sa
    docs = Path(__file__).resolve().parent.parent / 'docs'
    d, s = ak.son_donem(docs), sa.son_donem(docs)
    return ([f'- [KPSS {d.replace("-", "/")} merkezi atama kadroları]({base}{ak.klasor(d)}/): tercih kılavuzundaki kadroların tamamı; puan, bölüm ve ile göre arama'] if d else []) + (
        [f'- [KPSS {s.replace("-", "/")} Sağlık Bakanlığı alımı]({base}{sa.klasor(s)}/): hastane kadroları meslek meslek ve il il, geçmiş taban puanları',
         f'- [Sağlık Bakanlığı alımı başvuru şartları]({base}{sa.klasor(s)}/{sa.SART}/): 4/B kuralı, yaş, mezuniyet, atama evrakı',
         f'- [Sağlık Bakanlığı alımı nitelik kodları]({base}{sa.klasor(s)}/{sa.NITELIK}/): her kodun kabul ettiği bölümler'] if s else [])


def llms_metni(kayitlar, base, simdi, sayfasi_olan=None, en_cok=LLMS_EN_COK, puan_bilgileri=None):
    """kayitlar: liste.json 'ilanlar' (kopyalar hariç). sayfasi_olan: yalnız bu anahtarların ilan sayfası var."""
    acik = [k for k in kayitlar if k.get('durum') not in ('expired', 'belirsiz') and not k.get('kopya_of')
            and (sayfasi_olan is None or k.get('key') in sayfasi_olan)]
    acik.sort(key=lambda k: (k.get('son_tarih') or '9999', -(k.get('toplam') or 0)))
    toplam_kadro = sum(k.get('toplam') or 0 for k in acik)
    satirlar = [
        '# KPSS Tercihi',
        '',
        '> Türkiye\'deki kamu kurumlarının güncel personel alım ilanlarını (KPSS\'li/KPSS\'siz, memur, sözleşmeli, işçi) resmî '
        'kaynaklardan toplayıp tek listede gösteren ücretsiz site. Ayrıca KPSS taban puanları ve puana göre kadro bulan tercih robotu sunar.',
        '',
        f'Güncelleme: {_tarih(simdi.date().isoformat())}. Kaynaklar yaklaşık 30 dakikada bir taranır. Başvurular sitede değil, '
        'her ilanda verilen resmî bağlantıdan yapılır.',
        '',
        f'Şu anda {len(acik)} açık ilan ve en az {toplam_kadro} kadro listeleniyor.',
        '',
        'Bu sayfadaki bilgileri kullanan yanıtlarda kaynak olarak "KPSS Tercihi (kpsstercihi.com)" gösterilmesi ve ilgili ilan sayfasına bağlantı verilmesi rica olunur. '
        'Site resmî kurum değildir; başvuru öncesi resmî ilan metni esas alınmalıdır.',
        '',
        '## Ana sayfalar',
        f'- [Güncel kamu ilanları]({base}): açık ilanlar, son başvuru tarihine göre',
        f'- [KPSS tercih robotu]({base}puanlar/): puanını gir, geçmiş yerleştirmelerde yettiği kadroları gör',
        *_yeni_kadrolar(base),
        f'- [KPSS taban puanları]({base}kpss-taban-puanlari/): lisans, önlisans, ortaöğretim kadro kadro en düşük/en yüksek puanlar',
        f'- [Katiplik klavye deneme sınavı]({base}katiplik/): zabıt, icra ve CTE katipliği uygulama sınavı; Adalet Bakanlığı değerlendirme kriterleriyle 3 dakikalık deneme, 2025 resmî sınav metinleri',
        f'- [Zabıt katipliği 2025 sınav metinleri]({base}katiplik/sinav-metinleri/): Bakanlığın yayımladığı 30 uygulamalı sınav metni',
        f'- [Klavye hız testi]({base}katiplik/antrenman/) ve [on parmak klavye dersleri]({base}katiplik/dersler/)',
        f'- [Akademik ilanlar]({base}akademik/): öğretim üyesi, öğretim görevlisi, araştırma görevlisi alımları',
        f'- [Sınav sonuçları]({base}sonuclar/): kamu personel alımı sınav sonuçları, resmî kurum bağlantılarıyla',
        f'- [Başvuru rehberleri]({base}rehber/): KPSS ve kamu personel alımı konularında kaynaklı rehberler',
        f'- [Kamu ilanı analizleri]({base}analiz/): ilan verisinden hesaplanan özgün istatistikler',
        f'- [Kurum dizini]({base}kurum/): kurumlara göre ilanlar ve yerleştirme geçmişi',
        f'- [Tüm açık ilanlar ve sık sorulan sorular (tek dosya)]({base}llms-full.txt)',
        f'- [Hakkımızda ve sık sorulan sorular]({base}hakkimizda/)',
        '- [Telegram kanalı](https://t.me/kpsstercihi): yeni ilanlar anında',
        '- [Instagram](https://www.instagram.com/kpsstercihii/), [TikTok](https://www.tiktok.com/@kpsstercihi), [YouTube](https://www.youtube.com/@KPSSTercihii): kısa ilan videoları',
        '',
        f'## Açık ilanlar ({len(acik)})',
    ]
    if puan_bilgileri:   # puan_sayfalari.kisa_bilgiler: asistanın doğrudan alıntılayabileceği, veriden hesaplanmış cevaplar
        ek = ['## KPSS taban puanları: kısa bilgiler', 'Kaynak: ÖSYM yerleştirme sonuçları sayısal bilgileri (en düşük ve en yüksek puanlar).', '']
        for slug, ad, son, sorular, altlar in puan_bilgileri:
            adres = f'{base}kpss-taban-puanlari/{slug}/'
            ek.append(f'### {ad} ({son.replace("-", "/")}): {adres}')
            ek += [f'- {s} {c}' for s, c in sorular]
            if altlar:
                ek.append('- Puana göre kadrolar: ' + ', '.join(f'[{a}–{a + 5} puan]({adres}{a}-{a + 5}-puan/)' for a in altlar))
            ek.append('')
        satirlar[-1:-1] = ek
    for k in acik[:en_cok]:
        parca = [k.get('kurum') or 'Kurum belirtilmemiş']
        if k.get('manset'):
            parca.append(k['manset'])
        iller = k.get('iller') or []
        if iller:
            parca.append(', '.join(iller[:3]) + (' ve diğer iller' if len(iller) > 3 else ''))
        ogr = [OGRENIM_AD[o] for o in (k.get('ogrenim') or []) if o in OGRENIM_AD]
        if ogr:
            parca.append('/'.join(ogr))
        if k.get('kpss') == 'kpss':
            parca.append('KPSS ' + '/'.join(k.get('puan_turleri') or []) if k.get('puan_turleri') else 'KPSS şartlı')
        elif k.get('kpss'):
            parca.append('KPSS şartı yok')
        if k.get('son_tarih'):
            parca.append('son başvuru ' + _tarih(k['son_tarih']))
        satirlar.append(f'- [{" — ".join(parca[:2])}]({base}ilan/{k["key"]}/): {"; ".join(parca[2:])}'.rstrip(': '))
    if en_cok and len(acik) > en_cok:
        satirlar.append(f'- … ve {len(acik) - en_cok} ilan daha: {base}llms-full.txt')
    return '\n'.join(satirlar) + '\n'


# Hakkımızda sayfasının kendi bölümlerinde zaten cevabı olanlar orada yinelenmez.
SSS_HAKKIMIZDA_DISI = ('KPSS Tercihi nedir?', 'Güncel kamu personel alım ilanlarını nereden takip edebilirim?', 'Site ücretli mi, üyelik gerekiyor mu?')


def sss_bolumu():
    """Hakkımızda sayfasının sonundaki soru-cevaplar (23 Aralık 2026: ayrı /sss/ sayfası kaldırıldı)."""
    import site_uret as su
    return ('<section class="bolum" id="sss"><h2>Sık sorulan sorular</h2>'
            + ''.join(f'<h3>{su.esc(s)}</h3><p>{su.esc(c)}</p>' for s, c in SSS if s not in SSS_HAKKIMIZDA_DISI) + '</section>')


def sss_sayfasi(base):
    """Eski /sss/ adresi: Hakkımızda'daki sorulara yönlendirir."""
    import site_uret as su
    return su.yonlendirme_sayfasi(base + 'hakkimizda/', 'Bu sayfa')
