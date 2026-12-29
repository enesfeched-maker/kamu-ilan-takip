"""Günde iki sosyal medya paylaşımı (sabah/akşam) için konu seçer, kareleri ve videoyu üretir.

Konu adayları (puanı yüksek olan seçilir; aynı konu yakın zamanda paylaşıldıysa atlanır):
  haber     config.json sosyal.haberler: elle girilen büyük açıklamalar (38 bin sağlık personeli gibi)
  son_gun   bugün/yarın son başvurusu olan ilanlar (sabah öne çıkar)
  buyuk     son 3 günde görülen tek bir büyük alım (toplam >= 50 kişi)
  yeni      son 24 saatin yeni ilanları (akşam öne çıkar)
  kategori  şu an açık: lise mezunu / önlisans / KPSS'siz ilanlar
  rehber    ÖSYM taban puanlarından: en düşük puanla atanılan kadrolar, en çok kadro verilen meslekler
  haftalik  pazar akşamı veri dizisi (haftalik.py): kurum sıralaması, öğrenim düzeyleri, en düşük taban puanlar
Google Trends Türkiye'de günün aramalarından biri adayın konusuyla eşleşirse aday öne çıkar.

Kullanım: python bot/sosyal_motor.py --vakit sabah --cikti sosyal-cikti [--video]"""
import argparse
import hashlib
import json
import re
import statistics
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

import sosyal_kalite
import sosyal_tasarim as st
from kart_tasarimlari import veri as kart_verisi
from siniflandir import akademik_ilan, kucuk, kurum_ici
from site_uret import TR, _bitis

ROOT = Path(__file__).resolve().parent.parent
GECMIS_YOLU = ROOT / 'sosyal' / 'gecmis.json'
TRENDS_RSS = 'https://trends.google.com/trending/rss?geo=TR'
EN_COK_ILAN = 8
GECMIS_EN_COK = 700   # kanca.TEKRAR_GUN en çok 120 gün geriye bakar; günde ~5 kayıt yazılır
TEKRAR_GUN = {'kategori': 5, 'rehber': 12, 'buyuk': 30, 'haber': 3650}
ETIKET_TABAN = ['#kpss', '#kamuilanları', '#memuralımı', '#personelalımı']
TREND_KELIMELERI = ('kpss', 'memur', 'alım', 'alımı', 'atama', 'personel', 'işçi', 'öğretmen', 'polis', 'sağlık',
                    'ösym', 'kadro', 'ilan', 'bakanlığı', 'jandarma', 'asker', 'msb', 'emniyet', 'belediye', 'işkur')
DUZEY_ADI = {'lisans': 'Lisans', 'onlisans': 'Önlisans', 'ortaogretim': 'Ortaöğretim'}


# ---------------------------------------------------------------- veri
def ilanlari_yukle(docs=ROOT / 'docs'):
    """Sitedeki gibi: elle kurallar uygulanır, kaynaklar arası kopyalar birleştirilir, yalnız esas kayıt kalır."""
    import kopya
    from site_uret import elle_uygula
    data = json.loads((docs / 'ilanlar.json').read_text(encoding='utf-8'))
    ilanlar = elle_uygula(data.get('ilanlar', []))
    try:
        kopyalar = kopya.kopya_bul(ilanlar)
        uyeler = kopyalar.get('uyeler') or {}
        ilanlar = [_kimlik_ekle(i, uyeler.get(i.get('id'))) for i in kopya.birlestir(ilanlar, kopyalar) if i.get('id') not in kopyalar['kopya_of']]
    except Exception as hata:  # kopya birleştirme yalnız güzelleştirir; hata paylaşımı durdurmaz
        print(f'Uyarı: kopya birleştirme yapılamadı: {hata}')
    return ilanlar


def kimlikler(ilan):
    """İlanın bütün kaynak kimlikleri. Esas kayıt SBB'den Kariyer Kapısı'na geçince id değişir; eskisi burada kalır
    (25–26 Aralık 2026: DHMİ ARFF ilanı bu yüzden iki gün üst üste paylaşıldı)."""
    return {ilan.get('id'), *(ilan.get('kaynak_kimlikleri') or [])} - {None, ''}


def paylasilanlar(acik, yapilan, simdi):
    """Videosu ya da görseli yapılmış ilanların şimdiki id'leri: kimliği eşleşenler ve birleşmemiş kopyaları
    (aynı kurum, aynı son gün, aynı kadro sayısı; iki kaynaktan ayrı kayıt olarak gelebiliyor). Başlıklarındaki sayılar
    farklıysa ayrı ilandır ('10 İl Planlama…' ile '20 İl Planlama…')."""
    import kart_tasarimlari as ik
    from sosyal_tasarim import kisa_kurum

    def iz(i):
        bitis, toplam = ik._bitis(i)[0], ik.veri(i, None, simdi)['toplam']
        kurum = ik._norm(kisa_kurum(i.get('kurum') or ''))
        return (kurum, bitis.date(), toplam) if kurum and bitis and toplam else None
    ayni = [i for i in acik if kimlikler(i) & yapilan]
    sayi = lambda i: set(re.findall(r'\d+', i.get('baslik') or ''))
    izler = [(iz(i), sayi(i)) for i in ayni if iz(i)]
    kopya_mi = lambda i: any(iz(i) == z and (not s or not sayi(i) or s & sayi(i)) for z, s in izler)
    return {i.get('id') for i in ayni} | {i.get('id') for i in acik if izler and kopya_mi(i)}


def _kimlik_ekle(ilan, uyeler):
    """Kopya grubundaki kayıtların kimlikleri esas kayda işlenir; paylaşılmış ilan hangi kimlikle gelirse gelsin tanınsın."""
    return {**ilan, 'kaynak_kimlikleri': sorted(set().union(kimlikler(ilan), *map(kimlikler, uyeler)))} if uyeler else ilan


def _zaman(iso):
    try:
        z = datetime.fromisoformat(iso or '')
    except ValueError:
        return None
    return z if z.tzinfo else z.replace(tzinfo=TR)


def acik_ilanlar(ilanlar, simdi):
    sonuc = []
    for i in ilanlar:
        if i.get('duyuru_turu') or i.get('iptal_edildi') or akademik_ilan(i) or kurum_ici(i):   # kurum içi ilan paylaşılmaz
            continue
        bitis = _bitis(i)
        if not bitis or bitis <= simdi or not kart_verisi(i, None, simdi)['kadrolar']:
            continue
        sonuc.append(i)
    return sorted(sonuc, key=lambda i: (_bitis(i), i.get('id') or ''))


def gecmis_oku(yol=GECMIS_YOLU):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []


def istatistik_oku(yol):
    """sosyal_istatistik.py'nin yazdığı Instagram ağırlıkları; yoksa boş (ağırlıksız seçim)."""
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def gecmis_yaz(gecmis, kayit, yol=GECMIS_YOLU):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecmis = (gecmis + [kayit])[-GECMIS_EN_COK:]
    yol.write_text(json.dumps(gecmis, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def trendler(zaman_asimi=10):
    """Google Trends Türkiye günlük aramaları (başlıklar); erişilemezse boş liste."""
    try:
        req = urllib.request.Request(TRENDS_RSS, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=zaman_asimi) as r:
            kok = ElementTree.fromstring(r.read())
        return [(e.text or '').strip() for e in kok.iter('title')][1:]
    except Exception as hata:
        print(f'Trendler alınamadı: {hata}')
        return []


def ilgili_trendler(basliklar):
    return [b for b in basliklar if any(t.startswith(w) for t in kucuk(b).split() for w in TREND_KELIMELERI)]


# ---------------------------------------------------------------- metin yardımcıları
def _sec(secenekler, tohum):
    return secenekler[int(hashlib.sha1(tohum.encode()).hexdigest(), 16) % len(secenekler)]


def _kadro_sayisi(ilanlar, simdi):
    return sum(kart_verisi(i, None, simdi)['toplam'] or 0 for i in ilanlar)


def _etiketler(ozel, trend=None):
    """Instagram 5 etiketten fazlasını kısıtlıyor; en çok 5."""
    sonuc = []
    if trend:
        sonuc.append('#' + re.sub(r'[^\wçğıöşüÇĞİÖŞÜ]', '', trend.replace('İ', 'i').replace('I', 'ı').lower()))
    for e in list(ozel) + ETIKET_TABAN:
        if e not in sonuc:
            sonuc.append(e)
    return sonuc[:5]


def _ilan_satiri(i, simdi):
    v = kart_verisi(i, None, simdi)
    ne = f'{v["toplam"]} kişi' if v['toplam'] else (v['kadrolar'][0]['ad'] if v['kadrolar'] else 'alım')
    return f'• {st.kisa_kurum(i.get("kurum") or "")}: {ne} (son gün {st.tarih_yaz(_bitis(i))})'


# ---------------------------------------------------------------- adaylar
def _ilan_konusu(tur, anahtar, puan, ilanlar, simdi, kapak_satir, vurgu, rozet, giris, ozel_etiket, baslik,
                 kelimeler=()):
    ilanlar = ilanlar[:EN_COK_ILAN]
    return {
        'tur': tur, 'anahtar': anahtar, 'puan': puan, 'ilanlar': [i['id'] for i in ilanlar],
        'kelimeler': set(kelimeler) | {w for i in ilanlar for w in kucuk(i.get('kurum') or '').split() if len(w) > 3},
        'baslik': baslik, 'giris': giris, 'satirlar': [_ilan_satiri(i, simdi) for i in ilanlar],
        'etiketler': ozel_etiket,
        'kareler': lambda logo: [st.kapak(kapak_satir, vurgu, rozet,
                                          liste=[st.kisa_kurum(i.get('kurum') or '') for i in ilanlar],
                                          logolar=[logo(i) for i in ilanlar])]
        + [st.ilan_karesi(i, logo(i), n, len(ilanlar), simdi) for n, i in enumerate(ilanlar, 1)] + [st.kapanis()],
    }


def haber_adaylari(cfg, simdi):
    sonuc = []
    for h in (cfg.get('sosyal') or {}).get('haberler') or []:
        try:
            gun = datetime.fromisoformat(h['tarih']).date()
        except (KeyError, ValueError):
            continue
        if not 0 <= (simdi.date() - gun).days <= int(h.get('gun') or 1):   # 'gun': haberin kaç gün güncel sayılacağı
            continue
        sonuc.append({
            'tur': 'haber', 'anahtar': f'haber:{h.get("id") or h["tarih"]}', 'puan': 100, 'ilanlar': [],
            'kelimeler': {w for w in kucuk(' '.join(h.get('manset') or [])).split() if len(w) > 3},
            'baslik': h.get('baslik') or ' '.join(h.get('manset') or []).title(), 'giris': h.get('metin') or '',
            'satirlar': [], 'etiketler': h.get('etiketler') or ['#sondakika'],
            'kareler': lambda logo, h=h: [st.haber_karesi(h.get('etiket') or 'SON DAKİKA', h.get('manset') or [],
                                                          h.get('alinti') or '', h.get('kaynak') or '',
                                                          foto_no=h.get('foto_no')), st.kapanis()],
        })
    return sonuc


def son_gun_adaylari(acik, simdi, vakit):
    sonuc = []
    for fark, ad, puan in ((0, 'BUGÜN', 85), (1, 'YARIN', 75)):
        gun = simdi.date() + timedelta(days=fark)
        bitenler = [i for i in acik if _bitis(i).date() == gun]
        if not bitenler or (fark == 0 and vakit == 'aksam' and all(_bitis(i).hour < 22 for i in bitenler)):
            continue
        n = len(bitenler)
        sonuc.append(_ilan_konusu(
            'son_gun', f'son_gun:{gun}:{vakit}', puan + (10 if vakit == 'sabah' else 0), bitenler, simdi,
            [f'{ad} SON GÜN', f'{n} KAMU İLANI' if n > 1 else '1 KAMU İLANI'], (1,),
            f'Son başvuru {st.tarih_yaz(gun)}',
            _sec([f'⏰ {ad.title()} son gün! Başvurusu kapanmak üzere olan {n} kamu ilanı:',
                  f'⏰ Kaçırmak üzere olabilirsin: {ad.lower()} son başvuru günü olan {n} ilan var.'], f'{gun}{vakit}'),
            ['#songün', '#başvuru'], f'{ad.title()} Son Gün: {n} Kamu İlanı', ['son', 'gün']))
        break
    return sonuc


def yeni_adaylari(acik, simdi, vakit, son_paylasilan):
    yeniler = [i for i in acik if (_zaman(i.get('ilk_gorulme')) or simdi - timedelta(days=9)) >= simdi - timedelta(hours=24)
               and i['id'] not in son_paylasilan]
    if len(yeniler) < 2:
        return []
    n, kadro = len(yeniler), _kadro_sayisi(yeniler, simdi)
    return [_ilan_konusu(
        'yeni', f'yeni:{simdi.date()}:{vakit}', 70 + (10 if vakit == 'aksam' else 0), yeniler, simdi,
        ['SON 24 SAATTE', f'{n} YENİ KAMU İLANI', f'{kadro} KİŞİLİK ALIM' if kadro >= 20 else 'GÖZÜNDEN KAÇMASIN'], (1,),
        f'{st.tarih_yaz(simdi)} · son başvuru tarihleriyle',
        _sec([f'📢 Son 24 saatte {n} yeni kamu ilanı yayımlandı. Gözünden kaçan olmasın diye hepsini bir araya topladım:',
              f'📢 Son 24 saatte yayımlanan {n} kamu ilanı, son başvuru tarihleriyle:'], f'{simdi.date()}{vakit}'),
        ['#yeniilan', '#işilanı'], f'Son 24 Saatte {n} Yeni Kamu İlanı')]


def buyuk_adaylari(acik, simdi):
    sonuc = []
    for i in acik:
        z = _zaman(i.get('ilk_gorulme'))
        toplam = kart_verisi(i, None, simdi)['toplam'] or 0
        if toplam < 50 or not z or z < simdi - timedelta(days=3):
            continue
        kurum = st.kisa_kurum(i.get('kurum') or '')
        sonuc.append(_ilan_konusu(
            'buyuk', f'buyuk:{i["id"]}', 72 + min(toplam // 100, 10), [i], simdi,
            [st.k.tr_buyuk(kurum), f'{toplam} PERSONEL', 'ALACAK'], (1,), f'Son başvuru {st.tarih_yaz(_bitis(i))}',
            f'🚨 {kurum} {toplam} personel alacak. Kadrolar ve son başvuru tarihi görselde:',
            ['#alımvar', '#işilanı'], f'{kurum} {toplam} Personel Alacak'))
    return sorted(sonuc, key=lambda a: -a['puan'])[:1]


KATEGORILER = (
    ('lise', lambda i: 'ortaogretim' in (i.get('ogrenim') or []), ['LİSE MEZUNLARININ', 'BAŞVURABİLECEĞİ'],
     'Lise mezunlarının başvurabileceği', ['#lisemezunu', '#ortaöğretim']),
    ('onlisans', lambda i: 'onlisans' in (i.get('ogrenim') or []), ['ÖNLİSANS MEZUNLARININ', 'BAŞVURABİLECEĞİ'],
     'Önlisans mezunlarının başvurabileceği', ['#önlisans', '#kpssönlisans']),
    ('kpsssiz', lambda i: i.get('kpss') == 'kpsssiz', ['KPSS ŞARTI OLMADAN', 'BAŞVURULABİLECEK'],
     'KPSS şartı olmadan başvurulabilecek', ['#kpsssiz', '#kpsssizalım']),
)


def kategori_adaylari(acik, simdi):
    sonuc = []
    for ad, kosul, satirlar, cumle, etiket in KATEGORILER:
        uyan = [i for i in acik if kosul(i)]
        if len(uyan) < 3:
            continue
        n = min(len(uyan), EN_COK_ILAN)
        sonuc.append(_ilan_konusu(
            'kategori', f'kategori:{ad}', 50 + min(len(uyan), 10), uyan, simdi, satirlar + [f'{n} KAMU İLANI'], (2,),
            f'Şu an başvurusu açık · {st.tarih_yaz(simdi)}',
            f'📌 {cumle} {n} kamu ilanı şu an açık. Hepsini son başvuru tarihleriyle derledim:',
            etiket, f'{cumle.capitalize()} {n} Kamu İlanı'))
    return sonuc


def _puan_verisi(docs, duzey):
    try:
        d = json.loads((docs / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, []
    donemler = sorted(d.get('donemler') or {})
    if not donemler:
        return None, []
    son = donemler[-1]
    return son, [r for r in d['donemler'][son] if (r.get('min') or 0) > 0 and r.get('unvan')]


def rehber_adaylari(docs=ROOT / 'docs'):
    from puan_sayfalari import baslik_hali, sayi, tam, donem_yaz
    sonuc = []
    for duzey, ad in DUZEY_ADI.items():
        donem, kayitlar = _puan_verisi(docs, duzey)
        if len(kayitlar) < 12:
            continue
        dy = donem_yaz(donem)
        dusuk, gorulen = [], set()
        for r in sorted(kayitlar, key=lambda r: r['min']):
            if r['unvan'] not in gorulen and len(dusuk) < 12:
                gorulen.add(r['unvan'])
                dusuk.append(r)
        satir_dusuk = [(baslik_hali(r['unvan']), f'{st.kisa_kurum(r.get("kurum") or "")} · {baslik_hali(r.get("il") or "")}',
                        sayi(r['min'])) for r in dusuk]
        sonuc.append({
            'tur': 'rehber', 'anahtar': f'rehber:dusuk:{duzey}:{donem}', 'puan': 40, 'ilanlar': [],
            'kelimeler': {'kpss', 'atama', 'puan', kucuk(ad)},
            'baslik': f'{ad} En Düşük Puanla Atanılan Kadrolar ({dy})',
            'giris': f'📊 KPSS {ad} {dy} yerleştirmesinde en düşük puanla atanılan kadrolar. '
                     f'Puanım düşük diye umudunu kesme; tercih yaparken işine yarayabilir:',
            'satirlar': [f'• {a}, {b}: {c}' for a, b, c in satir_dusuk[:6]],
            'etiketler': ['#kpsstercih', '#tabanpuan', f'#kpss{duzey}'],
            'kareler': lambda logo, ad=ad, dy=dy, s=satir_dusuk: [
                st.kapak([f'KPSS {st.k.tr_buyuk(ad)}', 'EN DÜŞÜK PUANLA', 'ATANILAN KADROLAR'], (1,),
                         f'{dy} yerleştirme sonuçları', ileri='Kaydırınca puanları göreceksin'),
                st.tablo_karesi(f'En düşük puanla atanılanlar ({ad})', s[:6], 1, 2, 'Kaynak: ÖSYM sayısal bilgiler'),
                st.tablo_karesi(f'En düşük puanla atanılanlar ({ad})', s[6:12], 2, 2, 'Kaynak: ÖSYM sayısal bilgiler'),
                st.kapanis()],
        })
        gruplar = {}
        for r in kayitlar:
            g = gruplar.setdefault(r['unvan'], {'kont': 0, 'min': []})
            g['kont'] += r.get('kontenjan') or 0
            g['min'].append(r['min'])
        cok = sorted(gruplar.items(), key=lambda x: -x[1]['kont'])[:12]
        satir_cok = [(baslik_hali(u), f'en düşük {sayi(min(g["min"]))} · ortanca {sayi(statistics.median(g["min"]))}',
                      tam(g['kont'])) for u, g in cok]
        sonuc.append({
            'tur': 'rehber', 'anahtar': f'rehber:cok:{duzey}:{donem}', 'puan': 40, 'ilanlar': [],
            'kelimeler': {'kpss', 'atama', 'kadro', kucuk(ad)},
            'baslik': f'{ad} En Çok Kadro Verilen Meslekler ({dy})',
            'giris': f'📊 KPSS {ad} {dy} yerleştirmesinde en çok kadro verilen meslekler ve atanılan puanlar:',
            'satirlar': [f'• {a}: {c} kadro ({b})' for a, b, c in satir_cok[:6]],
            'etiketler': ['#kpsstercih', '#kpssatama', f'#kpss{duzey}'],
            'kareler': lambda logo, ad=ad, dy=dy, s=satir_cok: [
                st.kapak([f'KPSS {st.k.tr_buyuk(ad)}', 'EN ÇOK KADRO', 'VERİLEN MESLEKLER'], (1,),
                         f'{dy} yerleştirme sonuçları', ileri='Kaydırınca listeyi göreceksin'),
                st.tablo_karesi(f'En çok kadro verilenler ({ad})', s[:6], 1, 2, 'Sağdaki sayı: toplam kadro'),
                st.tablo_karesi(f'En çok kadro verilenler ({ad})', s[6:12], 2, 2, 'Sağdaki sayı: toplam kadro'),
                st.kapanis()],
        })
    return sonuc


# ---------------------------------------------------------------- seçim
def konu_sec(adaylar, gecmis, simdi, trend_basliklari=(), agirlik=None):
    """agirlik: sosyal/istatistik.json 'tur' ağırlıkları (Instagram'da daha çok izlenen türler öne çıkar)."""
    agirlik = agirlik or {}
    yakin = {}
    for g in gecmis:
        z = _zaman(g.get('zaman'))
        if z:
            yakin[g.get('anahtar')] = max(z, yakin.get(g.get('anahtar'), z))
    son_tur = gecmis[-1].get('tur') if gecmis else None
    trend_kelime = {w for b in trend_basliklari for w in kucuk(b).split() if len(w) > 3}
    uygun = []
    for a in adaylar:
        z = yakin.get(a['anahtar'])
        if z and z > simdi - timedelta(days=TEKRAR_GUN.get(a['tur'], 3650)):
            continue
        puan = a['puan'] - (15 if a['tur'] == son_tur else 0) + agirlik.get(a['tur'], 0)
        eslesen = [b for b in trend_basliklari if a['kelimeler'] & set(kucuk(b).split())]
        if eslesen or (a['kelimeler'] & trend_kelime):
            puan += 30
            a = dict(a, trend=(eslesen or [None])[0])
        uygun.append((puan, a))
    if not uygun:
        return None
    return max(uygun, key=lambda x: x[0])[1]


SORULAR = {
    'genel': ['Sen hangisine başvurmayı düşünüyorsun? 👇', 'Bu ilanlardan sana uygun olan var mı? 👇'],
    'rehber': ['Senin puanın kaç, hangi kadroyu düşünüyorsun? 👇', 'Listede seni şaşırtan bir kadro oldu mu? 👇'],
    'haber': ['Sen bu alımı bekleyenlerden misin? 👇', 'Hangi branşta kaç kadro açılmasını bekliyorsun? 👇'],
    'son_gun': ['Başvurunu yaptın mı, yoksa son güne mi bıraktın? 👇', 'Sen hangisine başvurdun? 👇'],
    'ilan': ['Başvurmayı düşünüyor musun? 👇', 'Bu kadrolardan sana uygun olan var mı? 👇'],
    'kimler': ['Sen başvurabiliyor musun? 👇', 'Şartların hangisi sana uymuyor? 👇'],
    'meslek': ['Hangi şehirdesin? 👇', 'Bu meslekte çalışan tanıdığın var mı? 👇'],
    'duzey': ['Hangisine başvuracaksın? 👇', 'Mezuniyet bölümün ne? 👇'],
}
MUZIK_KLASORU = ROOT / 'sosyal' / 'muzik'


def muzik_sec(gecmis, tohum, klasor=MUZIK_KLASORU, agirlik=None):
    """Telifsiz parçalardan biri; son 3 paylaşımda çalınanlar mümkünse tekrarlanmaz. Klasör boşsa None (sessiz video).
    agirlik (istatistik 'muzik'): ölçülüp zayıf kalan parçalar (< -5) seçilmez; henüz ölçülmeyenler denenmeye devam eder."""
    parcalar = sorted(p for p in Path(klasor).glob('*') if p.suffix.lower() in ('.mp3', '.m4a', '.wav', '.aac'))
    if not parcalar:
        return None
    son = {g.get('muzik') for g in gecmis[-3:]}
    taze = [p for p in parcalar if p.name not in son] or parcalar
    agirlik = agirlik or {}
    taze = [p for p in taze if agirlik.get(p.name, 0) >= -5] or taze
    return _sec(taze, tohum)


SORU_ZAYIF = -5      # ölçülüp bu ağırlığın altında kalan soru cümlesi seçilmez (müzikteki kuralla aynı)
SORU_DENEME = 3      # her SORU_DENEME paylaşımdan biri en iyiyi değil sıradaki adayı dener (öğrenmeye devam etmek için)


def soru_sec(adaylar, agirlik, tohum):
    """Öğrenen soru seçimi (istatistik 'soru' ağırlıkları): henüz ölçülmemiş cümle önce denenir; ölçülenlerden zayıf
    kalanlar (< SORU_ZAYIF) elenir; kalanların en iyisi seçilir, ama her SORU_DENEME paylaşımdan biri sıradakini dener.
    Ağırlık yoksa eskisi gibi tohuma göre seçer."""
    adaylar = list(dict.fromkeys(adaylar))
    agirlik = agirlik or {}
    if not agirlik:
        return _sec(adaylar, tohum)
    olculmemis = [s for s in adaylar if s not in agirlik]
    if olculmemis:
        return _sec(olculmemis, tohum)
    kalan = [s for s in adaylar if agirlik[s] >= SORU_ZAYIF] or adaylar
    sirali = sorted(kalan, key=lambda s: -agirlik[s])
    if len(sirali) > 1 and int(hashlib.sha1((tohum + 'd').encode()).hexdigest(), 16) % SORU_DENEME == 0:
        return _sec(sirali[1:], tohum)
    return sirali[0]


def metin_olustur(konu, vakit, simdi, agirlik=None):
    etiketler = _etiketler(konu['etiketler'], konu.get('trend'))
    govde = [konu['giris']] + konu['satirlar'][:6]
    if len(konu['satirlar']) > 6:
        govde.append(f'…ve {len(konu["satirlar"]) - 6} ilan daha')
    kapanis = _sec(['Tüm ilanlar ve son başvuru tarihleri kpsstercihi.com\'da 💛',
                    'Bütün kamu ilanlarını tek yerde görmek için: kpsstercihi.com 💛'], f'{simdi.date()}{vakit}k')
    # Yorum ve paylaşım (DM) algoritmanın en güçlü sinyalleri: emir kipi yerine soru ve sıcak bir öneri.
    import sosyal_ajan   # ajan o tür için soru yazdıysa onlar, yoksa sabit liste
    soru = soru_sec(konu.get('sorular') or sosyal_ajan.sorular(konu.get('tur')) or SORULAR.get(konu.get('tur'), SORULAR['genel']),
                    (agirlik or {}).get('soru'), f'{simdi.date()}{vakit}s')
    takip = 'Başvuracak bir arkadaşın varsa ona da gönderebilirsin; takipte kalırsan yeni ilanlar ilk senin önüne düşer.'
    if konu.get('kapanis'):   # haftalık dizi: tek kapanış satırı (Telegram + profildeki bağlantı)
        kapanis, takip = konu['kapanis'], ''
    aciklama = '\n'.join(govde) + f'\n\n{soru}\n\n{kapanis}' + (f'\n{takip}' if takip else '') + '\n\n' + ' '.join(etiketler)
    baslik = konu['baslik']
    baslik = (baslik if len(baslik) <= 90 else baslik[:89].rstrip() + '…') + ' #shorts'
    return {'baslik': sosyal_kalite.temizle(baslik), 'aciklama': sosyal_kalite.aciklama_duzelt(aciklama)[:2150], 'etiketler': etiketler,
            'soru': soru}


def sablon_uret(konu, vakit, cikti, simdi, gecmis, gecmis_yolu, video=True, agirlik=None, palet=None):
    """Sabit video biçimini (reels.py) yazar: reel.mp4, sahne kareleri, paylasim.json ve geçmiş kaydı."""
    import reels
    cikti = Path(cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    sahneler = konu['sahneler']
    for n, im in enumerate(reels.sahne_kareleri(sahneler), 1):
        im.save(cikti / f'{n:02d}.png', optimize=True)
    muzik, bas = reels.muzik_yolu(konu['muzik'])
    if muzik is None:   # Mixkit'e ulaşılamadı: eski parçalardan biri, baştan
        muzik, bas = muzik_sec(gecmis, f'{simdi.date()}{vakit}m', agirlik=(agirlik or {}).get('muzik')), 0.0
    if video:
        reels.video_yaz(sahneler, cikti / 'reel.mp4', muzik, muzik_bas=bas)
    metin = metin_olustur(konu, vakit, simdi, agirlik)
    sure = round(reels.video_suresi(sahneler), 1)
    ozet = {'tur': konu['tur'], 'anahtar': konu['anahtar'], 'vakit': vakit, 'zaman': simdi.isoformat(timespec='seconds'),
            'kare': len(sahneler), 'sablon': True, 'palet': palet, 'trend': None, 'ilgili_trendler': [],
            'muzik': muzik.name if muzik else None, 'sure': sure, **metin}
    (cikti / 'paylasim.json').write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding='utf-8')
    # Öğrenen döngü için: hangi soru cümlesi, video süresi ve (haftalıkta) hangi dizi kullanıldı
    kayit = {'zaman': ozet['zaman'], 'vakit': vakit, 'tur': konu['tur'], 'anahtar': konu['anahtar'],
             'ilanlar': konu['ilanlar'], 'muzik': ozet['muzik'], 'palet': palet, 'soru': metin['soru'], 'sure': sure}
    if konu.get('seri'):
        kayit['seri'] = konu['seri']
    if konu.get('fark'):   # kapaktaki karşılaştırma (kanca.puan_farki): yakında yeniden kapak olmasın
        kayit['fark'] = konu['fark']
    if konu.get('bicim'):   # 'hikaye': liste videolarıyla karşılaştırmak için
        kayit['bicim'] = konu['bicim']
    gecmis_yaz(gecmis, kayit, gecmis_yolu)
    print(f'Konu: {konu["anahtar"]} ({len(sahneler)} sahne, {reels.video_suresi(sahneler):.1f} sn)')
    return ozet


def uret(vakit, cikti, simdi=None, cfg=None, docs=ROOT / 'docs', gecmis_yolu=GECMIS_YOLU, video=True, trend=True,
         istatistik_yolu=None, sablon=True, kanca_acik=True):
    """vakit: 'sabah' | 'aksam' | 'ilan' | 'haftalik'. Sabit video biçimi (reels.py) üretilir; sabah/akşam için o gün
    içerik yoksa eski konu seçimine düşülür; 'ilan' ve 'haftalik' için içerik yoksa hiçbir şey üretilmez (None)."""
    simdi = (simdi or datetime.now(TR)).astimezone(TR)
    agirlik = istatistik_oku(istatistik_yolu or Path(gecmis_yolu).parent / 'istatistik.json')
    cfg = cfg if cfg is not None else json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    ilanlar = ilanlari_yukle(docs)
    acik = acik_ilanlar(ilanlar, simdi)
    gecmis = gecmis_oku(gecmis_yolu)
    if sablon:
        konu = None
        try:
            import reels
            from kurum_gorseli import kurum_logosu
            palet = reels.bicim_paleti(vakit, simdi) or reels.siradaki_palet(gecmis)
            reels.palet_sec(palet)   # sahne katmanları konu kurulurken çizilir; palet ondan önce seçilmeli
            if vakit == 'haftalik':   # pazar akşamı veri dizisi (haftalik.py)
                import haftalik
                konu = haftalik.haftalik_konu(acik, simdi, gecmis, docs, kurum_logosu)
            elif vakit in ('sabah', 'aksam') and kanca_acik:
                # 27 Kasım 2026: öğle ve akşamın ana videosu puan kancalı (kanca.py); verisi yoksa eski biçim
                import kanca
                konu = kanca.konu(vakit, acik, simdi, gecmis, docs)
                if konu:
                    return sablon_uret(konu, vakit, cikti, simdi, gecmis, gecmis_yolu, video, agirlik, konu['palet'])
                reels.palet_sec(palet)
                konu = reels.gunluk(vakit, acik, simdi, kurum_logosu, gecmis)
            else:
                konu = reels.gunluk(vakit, acik, simdi, kurum_logosu, gecmis)
            if konu:   # yeni biçim kurulamayıp eskisine düşüldüyse gunluk gerçek paleti konuda bildirir
                return sablon_uret(konu, vakit, cikti, simdi, gecmis, gecmis_yolu, video, agirlik, konu.get('palet') or palet)
        except Exception as hata:   # şablon hatası paylaşımı durdurmaz: sabah/akşam eski biçime düşer
            print(f'::warning::Video şablonu üretilemedi ({vakit}): {hata}')
    if vakit in ('ilan', 'haftalik'):
        print('Videosu yapılacak yeni ilan yok.' if vakit == 'ilan' else 'Bu hafta haftalık video yok.')
        return None
    son_paylasilan = {i for g in gecmis if (_zaman(g.get('zaman')) or simdi) > simdi - timedelta(days=3)
                      for i in g.get('ilanlar') or []}
    adaylar = (haber_adaylari(cfg, simdi) + son_gun_adaylari(acik, simdi, vakit) + buyuk_adaylari(acik, simdi)
               + yeni_adaylari(acik, simdi, vakit, son_paylasilan) + kategori_adaylari(acik, simdi) + rehber_adaylari(docs))
    tb = ilgili_trendler(trendler()) if trend else []
    konu = konu_sec(adaylar, gecmis, simdi, tb, agirlik.get('tur'))
    if not konu:
        print('Paylaşılacak konu bulunamadı.')
        return None
    from kurum_gorseli import kurum_logosu
    cikti = Path(cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    kareler = konu['kareler'](kurum_logosu)
    for n, im in enumerate(kareler, 1):
        im.save(cikti / f'{n:02d}.png', optimize=True)
    muzik = muzik_sec(gecmis, f'{simdi.date()}{vakit}m', agirlik=agirlik.get('muzik'))
    if video:
        st.video_yaz(kareler, cikti / 'reel.mp4', muzik=muzik)
    metin = metin_olustur(konu, vakit, simdi, agirlik)
    ozet = {'tur': konu['tur'], 'anahtar': konu['anahtar'], 'vakit': vakit, 'zaman': simdi.isoformat(timespec='seconds'),
            'kare': len(kareler), 'trend': konu.get('trend'), 'ilgili_trendler': tb[:10],
            'muzik': muzik.name if muzik else None, **metin}
    (cikti / 'paylasim.json').write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding='utf-8')
    gecmis_yaz(gecmis, {'zaman': ozet['zaman'], 'vakit': vakit, 'tur': konu['tur'], 'anahtar': konu['anahtar'],
                        'ilanlar': konu['ilanlar'], 'muzik': ozet['muzik'], 'soru': metin['soru']}, gecmis_yolu)
    print(f'Konu: {konu["anahtar"]} ({len(kareler)} kare)')
    return ozet


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--vakit', choices=('sabah', 'aksam', 'ilan', 'haftalik'), required=True)
    p.add_argument('--cikti', default='sosyal-cikti')
    p.add_argument('--videosuz', action='store_true')
    a = p.parse_args()
    uret(a.vakit, a.cikti, video=not a.videosuz)
