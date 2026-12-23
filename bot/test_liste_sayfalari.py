"""Rakip boşluğu sayfaları: /kamu-personel-alimi/ (alim_sayfalari), /kpss-puanla/ (puanla_sayfalari), /nitelik-kodu/ (nitelik_sayfalari).
Açık ilanlar hep 2099 tarihli: günlük zaman-kontrol işi testleri ileri tarihlerle de koşar."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alim_sayfalari as al
import ince_sayfa
import kurum_sayfasi as ks
import nitelik_sayfalari as nit
import puan_sayfalari as ps
import puanla_sayfalari as pl
import site_uret
from site_uret import TR

KOK = Path(__file__).resolve().parents[1]
BASE = 'https://kpsstercihi.com/'
SIMDI = datetime.now(TR)


_SON_DEGISIM_YEDEK = {}


def setUpModule():
    _SON_DEGISIM_YEDEK.clear()
    _SON_DEGISIM_YEDEK.update(ks.SON_DEGISIM)


def tearDownModule():
    """yaz() çağrıları ortak site haritası tarihlerini (ks.SON_DEGISIM) doldurur; modül bitince eski hâline dön.
    Yoksa aynı süreçte ikinci koşu (zaman_kontrol +7 sonra +30) kirli başlar ve AlimTest farkı göremez (5 Aralık 2026)."""
    ks.SON_DEGISIM.clear()
    ks.SON_DEGISIM.update(_SON_DEGISIM_YEDEK)


def gorunen(html):
    """Görünür metin (script ve etiketler atılır)."""
    s = re.sub(r'(?s)<(script|style)\b.*?</\1>', ' ', html)
    return ' '.join(re.sub(r'<[^>]+>', ' ', s).split())


def ana_metin(html):
    """Üst/alt bilgi hariç sayfa içeriğinin görünür metni (başlık bloğu + main)."""
    return gorunen(re.search(r'(?s)<section class="kp-hero">.*</main>', html).group(0))


def jsonlar(html):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def baslik(html):
    return re.search(r'<title>(.*?)</title>', html).group(1)


def ilan(key, son='2099-05-01', **ek):
    r = {'key': key, 'manset': f'İlan {key}', 'kurum': 'Deneme Belediyesi', 'kurum_slug': 'deneme', 'il': 'Ankara', 'iller': ['Ankara'],
         'unvanlar': ['memur'], 'ogrenim': ['ortaogretim'], 'son_tarih': son, 'ilan_turu': 'Memur', 'kpss': 'kpss', 'kategori': None,
         'ilk_gorulme': '2098-12-31'}
    r.update(ek)
    return r


# lise: a b c d (4)  | önlisans: e (1) | lisans: f g h (3) | KPSS şartsız: a b c | sözleşmeli: a b | belediye: a c | işçi: d i
ILANLAR = [
    ilan('a', son='2099-04-01', kpss='kpsssiz', ilan_turu='Sözleşmeli Personel İlanları', kategori='belediye'),
    ilan('b', kpss='kpsssiz', ilan_turu='SÖZLEŞMELİ PERSONEL'),
    ilan('c', kpss='kpsssiz', kategori='belediye'),
    ilan('d', ilan_turu='İşçi'),
    ilan('e', ogrenim=['onlisans']),
    ilan('f', ogrenim=['lisans']), ilan('g', ogrenim=['lisans', 'onlisans']), ilan('h', ogrenim=['lisans']),
    ilan('i', ogrenim=['lisans'], kategori='isci', ilan_turu='Kamu Personeli'),
    ilan('gecmis', son='2000-01-01'),
    ilan('gizli', kpss='kpsssiz'),
    ilan('kopya', kopya_of='a'),
]
SAYFALI = {k['key'] for k in ILANLAR}
NOINDEX = {'gizli'}


def satir(unvan, min_, il='ANKARA', kont=1, yer=1, kurum='ABC KURUMU', nit_=()):
    return {'kod': '1', 'kurum': kurum, 'il': il, 'teskilat': 'Taşra', 'unvan': unvan, 'kontenjan': kont, 'yerlesen': yer,
            'min': min_, 'max': min_, 'nit': list(nit_)}


def docs_kur(klasor):
    """Üç düzey; lisansta 4001 ('*'), 4003 (1 satır, tek bölüm), 4004 (12 satır, 3 bölüm), 4005 (satırsız)."""
    docs = Path(klasor)
    (docs / 'puanlar').mkdir(parents=True)
    lisans = {
        '2022-1': [satir('MEMUR', 30.0)],                      # son 4 dönemin dışında: puanla ve nitelik tablolarında sayılmaz
        '2023-1': [satir('DOLGU', 99.0)], '2023-2': [satir('DOLGU', 99.0)],
        '2025-2': [satir('MEMUR', 52.0, nit_=['4001'])] * 3,
        '2026-1': ([satir('MEMUR', m, kont=k, nit_=['4001']) for m, k in ((58.0, 1), (62.0, 2), (66.0, 3), (71.0, 4))]
                   + [satir('MEMUR', None, nit_=['4001'])]
                   + [satir('MÜHENDİS', 80.0 + i, il='VAN', kurum='XYZ KURUMU', nit_=['4004']) for i in range(12)]
                   + [satir('AVUKAT', 90.0, nit_=['4003'])]),
    }
    dolgu = {d: [satir('DOLGU', 99.0)] for d in ('2023-1', '2023-2', '2025-2')}
    onlisans = {**dolgu, '2026-1': [satir('TEKNİKER', 64.0, kont=5, nit_=['3001']), satir('TEKNİKER', 95.0, nit_=['3002'])]}
    orta = {**dolgu, '2026-1': [satir('BEKÇİ', 90.0, nit_=['2001'])]}
    for ad, d in (('lisans', lisans), ('onlisans', onlisans), ('ortaogretim', orta)):
        (docs / 'puanlar' / f'{ad}.json').write_text(json.dumps({'duzey': ad, 'donemler': d}, ensure_ascii=False), encoding='utf-8')
    bolum = {
        'lisans': ({'1': 'ALFA BÖLÜMÜ', '2': 'BETA BÖLÜMÜ', '3': 'GAMA BÖLÜMÜ'}, {'4001': ['*'], '4003': ['1'], '4004': ['1', '2', '3'], '4005': ['2']}),
        'onlisans': ({'11': 'DELTA PROGRAMI'}, {'3001': ['*'], '3002': ['11']}),
        'ortaogretim': ({'21': 'EPSİLON ALANI'}, {'2001': ['*']}),
    }
    donemler = ('2022-1', '2023-1', '2023-2', '2025-2', '2026-1')   # kodların anlamı her dönemde aynı: eski dönem satırları sayılır
    for ad, (b, n) in bolum.items():
        (docs / 'puanlar' / f'{ad}-bolum.json').write_text(json.dumps({'bolumler': b, 'nitelikler': {d: n for d in donemler}}, ensure_ascii=False), encoding='utf-8')
    return docs


def oku(docs, *parcalar):
    return Path(docs).joinpath(*parcalar, 'index.html').read_text(encoding='utf-8')


class AlimTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        cls.docs = docs_kur(cls.gecici.name)
        eski = dict(ks.SON_DEGISIM)
        ks.SON_DEGISIM.clear()   # boş başla: önceki testlerin bıraktığı aynı değer farkı gizlemesin
        cls.urls = al.yaz(cls.docs, BASE, ILANLAR, SAYFALI, NOINDEX, SIMDI)
        cls.degisim = dict(ks.SON_DEGISIM)
        ks.SON_DEGISIM.clear()
        ks.SON_DEGISIM.update(eski)

    @classmethod
    def tearDownClass(cls):
        cls.gecici.cleanup()

    def anahtarlar(self, slug):
        gruplar = al.gruplara_ayir(al.acik_hepsi(ILANLAR, SAYFALI, NOINDEX, SIMDI))
        return [k['key'] for k in gruplar[slug]]

    def test_suzgecler(self):
        self.assertEqual(self.anahtarlar(''), ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i'])   # geçmiş, dizin dışı ve kopya yok; en yakın son tarih önce
        self.assertEqual(self.anahtarlar('lise-mezunu'), ['a', 'b', 'c', 'd'])
        self.assertEqual(self.anahtarlar('onlisans-mezunu'), ['e', 'g'])
        self.assertEqual(self.anahtarlar('lisans-mezunu'), ['f', 'g', 'h', 'i'])
        self.assertEqual(self.anahtarlar('kpss-sartsiz'), ['a', 'b', 'c'])
        self.assertEqual(self.anahtarlar('sozlesmeli-personel'), ['a', 'b'])   # Türkçe büyük/küçük harf: 'SÖZLEŞMELİ' de sayılır
        self.assertEqual(self.anahtarlar('belediye'), ['a', 'c'])
        self.assertEqual(self.anahtarlar('isci'), ['d', 'i'])                  # ilan türü 'İşçi' ya da kategori 'isci'

    def test_dizin_esigi(self):
        self.assertEqual(self.urls, [BASE + 'kamu-personel-alimi/', BASE + 'kamu-personel-alimi/lise-mezunu/', BASE + 'kamu-personel-alimi/lisans-mezunu/',
                                     BASE + 'kamu-personel-alimi/kpss-sartsiz/'])
        for az in ('onlisans-mezunu', 'sozlesmeli-personel', 'belediye', 'isci'):
            s = oku(self.docs, al.KLASOR, az)
            self.assertIn('<meta name="robots" content="noindex,follow">', s, az)
            self.assertNotIn('adsbygoogle', s, az)
        for var in ('', 'lise-mezunu', 'kpss-sartsiz'):
            self.assertNotIn('noindex', oku(self.docs, al.KLASOR, *([var] if var else [])), var)

    def test_hub_bos_olsa_da_dizinde(self):
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            urls = al.yaz(docs, BASE, [], None, None, SIMDI)
            s = oku(docs, al.KLASOR)
        self.assertEqual(urls, [BASE + 'kamu-personel-alimi/'])
        self.assertNotIn('noindex', s)
        self.assertIn('Şu an bu gruba uygun açık ilan yok.', s)
        self.assertNotIn('Başvurusu açık ilanlar', s)

    def test_sayfa_icerigi(self):
        s = oku(self.docs, al.KLASOR, 'lise-mezunu')
        self.assertEqual(baslik(s), f'Lise Mezunu Kamu Personel Alımı {SIMDI.year} | KPSS Tercihi')
        self.assertIn('Şu an başvurusu açık 4 ilan var, 3 tanesi KPSS şartsız; en yakın son başvuru 1 Nisan 2099.', s)
        self.assertIn('<a href="../../ilan/a/">İlan a</a>', s)
        for yok in ('ilan/gecmis/', 'ilan/gizli/', 'ilan/kopya/', 'ilan/e/'):
            self.assertNotIn(yok, s)
        self.assertLess(s.index('ilan/a/'), s.index('ilan/b/'))   # en yakın son başvuru önce
        self.assertEqual(len(re.findall('lise \\(ortaöğretim\\)', ana_metin(s), re.I)), 1)
        self.assertNotIn('kaç ilana başvurabilir', s)   # girişte yazan sayı SSS'de tekrarlanmaz
        self.assertEqual(ana_metin(s).count('3 tanesi KPSS şartsız'), 1)
        self.assertIn('KPSS ile atamada lise (ortaöğretim) taban puanı kaç?', s)
        self.assertIn('href="../../kpss-taban-puanlari/ortaogretim/"', s)
        self.assertIn('href="../../nereye/"', s)
        self.assertIn('Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: ' + site_uret.tarih_yazi(SIMDI.date().isoformat()), s)

    def test_kardes_baglantilari_yalniz_dizindekiler(self):
        s = oku(self.docs, al.KLASOR, 'lise-mezunu')
        self.assertIn('href="../lisans-mezunu/"', s)
        self.assertIn('href="../kpss-sartsiz/"', s)
        self.assertNotIn('href="../onlisans-mezunu/"', s)   # noindex sayfaya bağlanmaz
        self.assertNotIn('href="../isci/"', s)
        hub = oku(self.docs, al.KLASOR)
        self.assertIn('href="lise-mezunu/"', hub)
        self.assertNotIn('href="belediye/"', hub)

    def test_taban_puan_sorusu_veriden(self):
        s = gorunen(oku(self.docs, al.KLASOR, 'lisans-mezunu'))
        # lisans 2026/1 puanlı satırlar: 58, 62, 66, 71, 80..91, 90 -> ortalama 6 sayıdan hesaplanır
        mins = [58.0, 62.0, 66.0, 71.0] + [80.0 + i for i in range(12)] + [90.0]
        self.assertIn(f'2026/1 yerleştirmesinde ortalama taban puan {ps.sayi(sum(mins) / len(mins))}, en düşük 58,00.', s)

    def test_faq_json_ld(self):
        for yol in ([], ['lise-mezunu'], ['lisans-mezunu'], ['kpss-sartsiz']):
            veri = jsonlar(oku(self.docs, al.KLASOR, *yol))
            faq = [v for v in veri if v['@type'] == 'FAQPage']
            self.assertEqual(len(faq), 1, yol)
            self.assertTrue(all(q['acceptedAnswer']['text'] for q in faq[0]['mainEntity']))
            self.assertEqual([v['@type'] for v in veri].count('BreadcrumbList'), 1)
        sartsiz = gorunen(oku(self.docs, al.KLASOR, 'kpss-sartsiz'))
        self.assertIn('Şu an başvurusu açık 3 ilan var; en yakın son başvuru 1 Nisan 2099.', sartsiz)   # KPSS ibaresi bu sayfada yok
        self.assertIn('KPSS şartsız ilanlar hangi ilan türlerinde? Sözleşmeli Personel 2, Memur 1.', sartsiz)   # ' İlanları' atılır, harf farkı birleşir

    def test_tur_sayilari_hepsi(self):
        liste = [ilan(str(i), ilan_turu=t) for i, t in enumerate(
            ['Sözleşmeli Personel İlanları', 'SÖZLEŞMELİ PERSONEL', 'Sözleşmeli Personel', 'İşçi', 'İŞÇİ', 'Memur', 'Uzman', 'Kamu Personeli', 'Askeri Personel İlanları', None])]
        self.assertEqual(al.tur_sayilari(liste), [('Sözleşmeli Personel', 3), ('İşçi', 2), ('Askeri Personel', 1), ('Kamu Personeli', 1),
                                                  ('Memur', 1), ('Uzman', 1)])   # ilk 4 ile kesilmez

    def test_son_degisim_ve_baslik_siniri(self):
        self.assertEqual(self.degisim.get(BASE + 'kamu-personel-alimi/lise-mezunu/'), '2098-12-31')
        for p in (Path(self.docs) / al.KLASOR).rglob('index.html'):
            b = baslik(p.read_text(encoding='utf-8'))
            self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
            self.assertTrue(b.endswith(' | KPSS Tercihi'), b)

    def test_ust_sinir_100(self):
        cok = [ilan(f'k{i:03d}', son='2099-06-01') for i in range(105)]
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            al.yaz(docs, BASE, cok, {k['key'] for k in cok}, set(), SIMDI)
            s = oku(docs, al.KLASOR)
        self.assertEqual(s.count('/ilan/k'), 100)
        self.assertIn('ilk 100 ilan gösteriliyor', s)


class PuanlaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        cls.docs = docs_kur(cls.gecici.name)
        (cls.docs / 'kpss-taban-puanlari' / 'lisans' / 'memur').mkdir(parents=True)
        (cls.docs / 'kpss-taban-puanlari' / 'lisans' / 'memur' / 'index.html').write_text('x', encoding='utf-8')
        cls.urls = pl.yaz(cls.docs, BASE, ILANLAR, SAYFALI, NOINDEX, SIMDI)

    @classmethod
    def tearDownClass(cls):
        cls.gecici.cleanup()

    def test_sayimlar_son_donem_ve_birikimli(self):
        veriler = pl.an._veriler(self.docs)
        son = pl.son_donem_satirlari(veriler)
        self.assertEqual(son['lisans'][0], ['2023-1', '2023-2', '2025-2', '2026-1'])   # 2022-1 pencerenin dışında
        self.assertEqual(son['onlisans'][0], ['2023-1', '2023-2', '2025-2', '2026-1'])
        self.assertEqual(pl.sayim(son, 50)['lisans'], (0, 0))           # 2022-1'deki 30 puan sayılmaz
        self.assertEqual(pl.sayim(son, 55)['lisans'], (3, 3))           # 2025-2'deki üç 52
        self.assertEqual(pl.sayim(son, 60)['lisans'], (4, 4))           # + 58; puansız satır sayılmaz
        self.assertEqual(pl.sayim(son, 65)['lisans'], (5, 6))           # + 62 (kontenjan 2)
        self.assertEqual(pl.sayim(son, 70)['lisans'], (6, 9))
        self.assertEqual(pl.sayim(son, 80)['lisans'], (8, 14))          # + 71 (kontenjan 4) ve 80,0 satırı
        self.assertEqual(pl.sayim(son, 65)['onlisans'], (1, 5))
        self.assertEqual(pl.sayim(son, 80)['ortaogretim'], (0, 0))

    def test_adresler_ve_noindex(self):
        self.assertEqual(self.urls[0], BASE + 'kpss-puanla/')
        self.assertEqual(self.urls[1:], [BASE + f'kpss-puanla/{p}-puan/' for p in (55, 60, 65, 70, 75, 80)])
        s = oku(self.docs, pl.KLASOR, '50-puan')
        self.assertIn('noindex', s)
        self.assertNotIn('noindex', oku(self.docs, pl.KLASOR, '65-puan'))

    def test_sifir_satir_cumlesi_ve_hayir_cevabi(self):
        s = gorunen(oku(self.docs, pl.KLASOR, '50-puan'))
        self.assertIn('Merkezi yerleştirmede olmadı: 2023/1–2026/1 yerleştirmelerinde 50 ve altı puanla yerleşen yok.', s)
        self.assertNotIn('Hayır', s)   # aynı sayfada puan şartı olmayan ilanlar var: kesin 'hayır' yanıltır
        self.assertNotIn('kadrolarında', s)   # hepsi sıfırken düzey bölümleri aynı bilgiyi tekrarlamaz
        s65 = gorunen(oku(self.docs, pl.KLASOR, '65-puan'))
        self.assertIn('Ortaöğretim kadrolarında 65 ve altı puanla yerleşen olmadı.', s65)
        self.assertEqual(s65.count('2023/1–2026/1'), 1)   # dönem aralığı yalnız kısa cevapta

    def test_evet_cevabi_hesaplanir(self):
        s = gorunen(oku(self.docs, pl.KLASOR, '65-puan'))
        self.assertIn('Evet. 2023/1–2026/1 yerleştirmelerinde 65 ve altı puanla toplam 6 kadroya yerleşen oldu.', s)   # düzey dökümü yalnız bölümlerde
        self.assertNotIn('lisans 5, önlisans 1', s)
        self.assertIn('65 ve altı puanla 5 kadroya yerleşildi; toplam kontenjan 6.', s)
        self.assertEqual(baslik(oku(self.docs, pl.KLASOR, '65-puan')), f'KPSS 65 Puanla Nereye Girilir? ({SIMDI.year}) | KPSS Tercihi')

    def test_tek_duzeyde_sayi_tekrarlanmaz(self):
        # 55 puan: yalnız lisansta 3 satır (hepsi MEMUR): toplam ve en çok alınan kadro, lisans bölümündeki cümleyle aynı olurdu
        s = gorunen(oku(self.docs, pl.KLASOR, '55-puan'))
        self.assertIn('Evet. 2023/1–2026/1 yerleştirmelerinde 55 ve altı puanla yerleşen oldu.', s)
        self.assertIn('55 ve altı puanla 3 kadroya yerleşildi; toplam kontenjan 3.', s)
        self.assertNotIn('en çok hangi kadro', s)
        self.assertEqual(s.count('3 kadro'), 1)

    def test_tek_kadro_temkinli_ve_tek_yerde(self):
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            yol = docs / 'puanlar' / 'lisans.json'
            veri = json.loads(yol.read_text(encoding='utf-8'))
            veri['donemler']['2025-2'] = [satir('MEMUR', 52.0, kont=2, nit_=['4001'])]   # 55 ve altında tek satır
            yol.write_text(json.dumps(veri, ensure_ascii=False), encoding='utf-8')
            pl.yaz(docs, BASE, [], None, None, SIMDI)
            s = gorunen(oku(docs, pl.KLASOR, '55-puan'))
        self.assertIn('Merkezi yerleştirmede çok nadir: 2023/1–2026/1 yerleştirmelerinde 55 ve altı puanla yalnız 1 kadroya yerleşen oldu.', s)
        self.assertNotIn('Evet', s)
        self.assertNotIn('kadroya yerleşildi', s)          # düzey bölümü sayıyı tekrarlamaz; satır tabloda
        self.assertIn('52,00', s)
        self.assertNotIn('en çok hangi kadro', s)

    def test_tablo_sirasi_ve_kadro_baglantisi(self):
        s = oku(self.docs, pl.KLASOR, '70-puan')
        sira = [m for m in re.findall(r'>(\d\d,\d\d)</td>', s)]
        self.assertEqual(sira[:3], ['66,00', '62,00', '58,00'])   # puana en yakın önce
        self.assertIn('<a href="../../kpss-taban-puanlari/lisans/memur/">Memur</a>', s)   # sayfası var
        self.assertNotIn('kpss-taban-puanlari/onlisans/tekniker/', s)                    # sayfası yok: düz metin

    def test_kirpma_notu_ve_aralik_baglantilari(self):
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            veri = json.loads((docs / 'puanlar' / 'lisans.json').read_text(encoding='utf-8'))
            veri['donemler']['2026-1'] += [satir('MEMUR', 59.0 + i * 0.01) for i in range(35)]
            (docs / 'puanlar' / 'lisans.json').write_text(json.dumps(veri, ensure_ascii=False), encoding='utf-8')
            for slug in ('55-60-puan',):
                (docs / 'kpss-taban-puanlari' / 'lisans' / slug).mkdir(parents=True)
                (docs / 'kpss-taban-puanlari' / 'lisans' / slug / 'index.html').write_text('x', encoding='utf-8')
            pl.yaz(docs, BASE, [], None, None, SIMDI)
            s = oku(docs, pl.KLASOR, '70-puan')
        self.assertIn(f'70 puana en yakın ilk {pl.KADRO_N} kadro gösteriliyor.', s)
        self.assertIn('2026/1 yerleştirmesinin puan aralıkları: <a href="../../kpss-taban-puanlari/lisans/55-60-puan/">55–60 puan</a>', s)
        self.assertNotIn('50-55-puan', s)   # dosyası yok

    def test_puan_sarti_olmayan_ilanlar(self):
        s = oku(self.docs, pl.KLASOR, '70-puan')
        self.assertIn('Puan şartı olmayan açık ilanlar', s)
        self.assertIn('ilan/a/', s)
        self.assertNotIn('kamu-personel-alimi/kpss-sartsiz/', s)   # 3 ilan: 5'ten az, bağlantı yok
        cok = [ilan(f'k{i}', kpss='kpsssiz') for i in range(7)]
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            pl.yaz(docs, BASE, cok, {k['key'] for k in cok}, set(), SIMDI)
            s = oku(docs, pl.KLASOR, '70-puan')
        self.assertIn('href="../../kamu-personel-alimi/kpss-sartsiz/">7 KPSS şartsız ilanın tamamı', s)
        self.assertEqual(s.count('/ilan/k'), 5)

    def test_hub_ve_faq(self):
        hub = oku(self.docs, pl.KLASOR)
        self.assertNotIn('noindex', hub)
        self.assertIn('<a href="65-puan/">65 puan</a>', hub)
        self.assertNotIn('<a href="50-puan/">', hub)
        satir_ = re.search(r'<tr><td><a href="65-puan/">65 puan</a></td>(.*?)</tr>', hub).group(1)
        self.assertEqual(re.findall(r'>([^<>]+)</td>', satir_), ['5', '1', '0', '0'])   # son sütun: Açık ilan
        for p in (50, 65, 80):
            faq = [v for v in jsonlar(oku(self.docs, pl.KLASOR, f'{p}-puan')) if v['@type'] == 'FAQPage']
            self.assertEqual(len(faq), 1)
            self.assertEqual(faq[0]['mainEntity'][0]['name'], f'KPSS {p} puanla atama olur mu?')
        for q in Path(self.docs, pl.KLASOR).rglob('index.html'):
            b = baslik(q.read_text(encoding='utf-8'))
            self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)


class NitelikTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        cls.docs = docs_kur(cls.gecici.name)
        bolum = cls.docs / 'kpss-taban-puanlari' / 'lisans' / 'bolumler' / 'alfa-bolumu'
        bolum.mkdir(parents=True)
        (bolum / 'index.html').write_text('x', encoding='utf-8')
        (cls.docs / 'kurum' / 'xyz-kurumu').mkdir(parents=True)
        (cls.docs / 'kurum' / 'xyz-kurumu' / 'index.html').write_text('x', encoding='utf-8')
        # deneme sayfaları kısa: kelime eşiği ayrı testte (test_ince_kod_dizine_ve_ana_sayfaya_girmez) sınanır
        with mock.patch.object(ince_sayfa, 'MIN_KELIME', 0):
            cls.urls = nit.yaz(cls.docs, BASE, SIMDI)

    @classmethod
    def tearDownClass(cls):
        cls.gecici.cleanup()

    def test_ince_kod_dizine_ve_ana_sayfaya_girmez(self):
        """Kural sağlansa da ana içeriği ince_sayfa.MIN_KELIME'den kısa kod baştan noindex yazılır; ana sayfa onu listelemez ve saymaz."""
        esik = ince_sayfa.ana_kelime_sayisi(oku(self.docs, nit.KLASOR, '4001'))   # 4001 tam eşikte kalır (>=)
        self.assertLess(ince_sayfa.ana_kelime_sayisi(oku(self.docs, nit.KLASOR, '3001')), esik)
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            with mock.patch.object(ince_sayfa, 'MIN_KELIME', esik):
                urls = nit.yaz(docs, BASE, SIMDI)
            ince = [k for k in ('4004', '3001', '2001') if ince_sayfa.ana_kelime_sayisi(oku(docs, nit.KLASOR, k)) < esik]
            self.assertIn('3001', ince)
            self.assertIn(BASE + 'nitelik-kodu/4001/', urls)
            hub = oku(docs, nit.KLASOR)
            for k in ince:
                self.assertNotIn(BASE + f'nitelik-kodu/{k}/', urls)
                self.assertIn('<meta name="robots" content="noindex,follow">', oku(docs, nit.KLASOR, k))
                self.assertNotIn('adsbygoogle', oku(docs, nit.KLASOR, k))
                self.assertNotIn(f'<a href="{k}/">', hub)
            n_lisans = sum(1 for u in urls[1:] if '/nitelik-kodu/4' in u)
            self.assertEqual(hub.count('<a href="4'), n_lisans)
            self.assertIn(f'lisans {n_lisans}', gorunen(hub))   # sayı yalnız dizindeki kodlar
            self.assertNotIn('Önlisans nitelik kodları', gorunen(hub))   # 3001 tek önlisans dizin kodu: düşünce önlisans bölümü de kalkar

    def test_eski_donem_anlami_farkliysa_satir_sayilmaz(self):
        """Eski dönem satırı yalnız kodun o dönemki bölüm adları bugünküyle aynıysa sayılır (sıra önemsiz); dönemde kaydı yoksa sayılmaz."""
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            yol = docs / 'puanlar' / 'lisans.json'
            veri = json.loads(yol.read_text(encoding='utf-8'))
            veri['donemler']['2025-2'] += [satir('MÜHENDİS', 70.0, nit_=['4004'])] * 2   # anlamı aynı: sayılır
            veri['donemler']['2023-2'] += [satir('MÜHENDİS', 60.0, nit_=['4004'])]       # anlamı farklı: sayılmaz
            yol.write_text(json.dumps(veri, ensure_ascii=False), encoding='utf-8')
            byol = docs / 'puanlar' / 'lisans-bolum.json'
            bv = json.loads(byol.read_text(encoding='utf-8'))
            bv['nitelikler']['2025-2']['4004'] = ['3', '2', '1']
            bv['nitelikler']['2023-2']['4004'] = ['1', '2']
            del bv['nitelikler']['2025-2']['4001']   # 2025/2'de 4001 kaydı yok: o dönemin üç 52 puanlı satırı sayılmaz
            byol.write_text(json.dumps(bv, ensure_ascii=False), encoding='utf-8')
            with mock.patch.object(ince_sayfa, 'MIN_KELIME', 0):
                nit.yaz(docs, BASE, SIMDI)
            s4 = gorunen(oku(docs, nit.KLASOR, '4004'))
            s1 = gorunen(oku(docs, nit.KLASOR, '4001'))
        self.assertIn('2023/1–2026/1 yerleştirmelerinde 4004 kodlu toplam 14 kadroda 14 kontenjan vardı; 14 kişi yerleşti.', s4)
        self.assertIn('en düşük 70,00.', s4)
        self.assertIn('2025/2 2 2 70,00 70,00', s4)    # dönem dönem tablosu
        self.assertNotIn('60,00', s4)
        self.assertNotIn('2023/2', s4)
        self.assertNotIn('52,00', s1)
        self.assertNotIn('2025/2', s1)

    def test_bolum_sayfasi_slugu_puan_sayfalariyla_ayni(self):
        veriler = nit.an._veriler(self.docs)
        ctx = nit.duzey_baglami(self.docs, 'lisans', veriler['lisans'][1])
        self.assertEqual(ctx['slug'], {'alfa bölümü': 'alfa-bolumu', 'beta bölümü': 'beta-bolumu', 'gama bölümü': 'beta-bolumu'})   # gama ile beta aynı kadroları kabul ediyor: tek sayfa

    def test_adresler_ve_dizin_esigi(self):
        self.assertEqual(self.urls[0], BASE + 'nitelik-kodu/')
        # 4001 ('*'), 4004 (12 satır) ve '*' olan 3001, 2001 dizinde; 4003 (1 satır), 4005 (satırsız), 3002 (1 satır) değil
        self.assertEqual(sorted(self.urls[1:]), sorted(BASE + f'nitelik-kodu/{k}/' for k in ('4001', '4004', '3001', '2001')))
        for kod in ('4003', '4005', '3002'):
            s = oku(self.docs, nit.KLASOR, kod)
            self.assertIn('<meta name="robots" content="noindex,follow">', s, kod)
            self.assertNotIn('adsbygoogle', s, kod)
        self.assertNotIn('noindex', oku(self.docs, nit.KLASOR, '4004'))

    def test_yildizli_kod(self):
        s = gorunen(oku(self.docs, nit.KLASOR, '4001'))
        self.assertIn('4001, lisans programlarının herhangi birinden mezun olanların başvurabildiği nitelik kodudur.', s)
        self.assertNotIn('Başvurabilen bölümler', s)
        self.assertIn('4001 nitelik kodu ile alım yapan kurumlar', s)
        self.assertIn('4001 nitelik kodu nedir? Herhangi bir lisans mezunu başvurabilir. 2026/1 en düşük taban puanı 58,00.',   # kısa cevaplarla aynı aralık
                      re.search(r'name="description" content="(.*?)"', oku(self.docs, nit.KLASOR, '4001')).group(1))

    def test_tam_bolum_listesi(self):
        html = oku(self.docs, nit.KLASOR, '4004')
        s = ana_metin(html)
        self.assertIn('4004 nitelik kodlu kadrolara şu 3 bölümden mezun olanlar başvurabilir.', s)
        for ad in ('Alfa Bölümü', 'Beta Bölümü', 'Gama Bölümü'):
            self.assertIn(ad, s)
        self.assertNotIn('vb.', s)
        self.assertNotIn('…', s)
        self.assertLess(s.index('Alfa'), s.index('Beta'))
        tek = gorunen(oku(self.docs, nit.KLASOR, '4003'))
        self.assertIn('4003 nitelik kodlu kadrolara şu bölümden mezun olanlar başvurabilir.', tek)

    def test_baglanti_yalniz_hedef_varsa(self):
        s = oku(self.docs, nit.KLASOR, '4004')
        self.assertIn('<a href="../../kpss-taban-puanlari/lisans/bolumler/alfa-bolumu/">Alfa Bölümü</a>', s)
        self.assertNotIn('bolumler/beta-bolumu/', s)
        self.assertIn('<li>Beta Bölümü</li>', s)
        self.assertIn('<a href="../../kurum/xyz-kurumu/">Xyz Kurumu</a>', s)
        self.assertNotIn('kurum/abc-kurumu/', oku(self.docs, nit.KLASOR, '4001'))
        self.assertIn('Abc Kurumu', oku(self.docs, nit.KLASOR, '4001'))

    def test_kadro_tablosu_sirasi_ve_siniri(self):
        s = oku(self.docs, nit.KLASOR, '4004')
        self.assertEqual(re.findall(r'>(8\d,\d\d)</td>', s)[:3], ['80,00', '81,00', '82,00'])
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            with mock.patch.object(nit, 'SATIR_N', 2):
                nit.yaz(docs, BASE, SIMDI)
            s = oku(docs, nit.KLASOR, '4004')
        self.assertIn('En yeni dönemden başlayarak ilk 2 kadro gösteriliyor.', s)
        self.assertIn('>81,00</td>', s)
        self.assertNotIn('82,00', s)

    def test_donem_donem_ve_kisa_cevaplar(self):
        s = gorunen(oku(self.docs, nit.KLASOR, '4001'))
        # 4001: 2026/1'de 5 satır (4'ü puanlı: 58, 62, 66, 71 + puansız), 2025/2'de 3 satır (40,00)
        self.assertRegex(s, r'2026/1 5 11 64,25 58,00 2025/2 3 3 52,00 52,00')
        # kısa cevaplar 4 dönemin toplamını verir (8 kadro, 14 kontenjan); dönem dönem tablosundaki tek dönem sayıları tekrarlanmaz
        self.assertIn('2023/1–2026/1 yerleştirmelerinde 4001 kodlu toplam 8 kadroda 14 kontenjan vardı; 8 kişi yerleşti.', s)
        self.assertIn('2023/1–2026/1 yerleştirmelerinde ortalama taban puan 59,00, en düşük 52,00.', s)
        self.assertIn('4001 nitelik kodu ile alım yapan kurumlar', s)
        self.assertEqual(s.count('2023/1–2026/1'), 2)   # yalnız iki kısa cevapta; başlıkta ve girişte tekrar yok
        faq = [v for v in jsonlar(oku(self.docs, nit.KLASOR, '4001')) if v['@type'] == 'FAQPage']
        self.assertEqual([q['name'] for q in faq[0]['mainEntity']],
                         ['4001 nitelik kodu nedir?', '4001 nitelik kodu ile kaç kadro alındı?', '4001 nitelik kodunun taban puanı kaç?'])
        tek = [v for v in jsonlar(oku(self.docs, nit.KLASOR, '4004')) if v['@type'] == 'FAQPage']
        self.assertEqual(len(tek[0]['mainEntity']), 1)   # 4004 yalnız 2026/1'de: sayılar dönem dönem tablosunda, kısa cevapta tekrarlanmaz
        bos = [v for v in jsonlar(oku(self.docs, nit.KLASOR, '4005')) if v['@type'] == 'FAQPage']
        self.assertEqual(len(bos[0]['mainEntity']), 1)   # veri yok: kadro ve puan soruları atlanır
        self.assertIn('2023/1–2026/1 yerleştirmelerinde 4005 kodlu kadro yok.', gorunen(oku(self.docs, nit.KLASOR, '4005')))

    def test_kaynak_ve_kirinti(self):
        s = oku(self.docs, nit.KLASOR, '4001')
        self.assertIn('Kaynak: ÖSYM KPSS tercih kılavuzu nitelik kodları ve yerleştirme sayısal bilgileri (2026/1). Yeni kılavuzda kodlar değişebilir.', s)
        self.assertIn('Güncelleme: ' + site_uret.tarih_yazi(SIMDI.date().isoformat()), s)
        self.assertIn('<a href="../">Nitelik kodları</a>', s)
        kirinti = [v for v in jsonlar(s) if v['@type'] == 'BreadcrumbList'][0]
        self.assertEqual([o['name'] for o in kirinti['itemListElement']], ['Ana sayfa', 'Nitelik kodları', '4001'])

    def test_hub(self):
        hub = oku(self.docs, nit.KLASOR)
        s = gorunen(hub)
        self.assertEqual(baslik(hub), 'KPSS Nitelik Kodları ve Alım Yapan Kurumlar | KPSS Tercihi')
        self.assertIn('Lisans nitelik kodları (4xxx)', s)
        self.assertIn('Önlisans nitelik kodları (3xxx)', s)
        self.assertIn('Ortaöğretim nitelik kodları (2xxx)', s)
        self.assertIn('<a href="4001/">4001</a>', hub)
        self.assertIn('<a href="4004/">4004</a>', hub)
        self.assertNotIn('<a href="4003/">', hub)   # noindex kodlar listelenmez
        self.assertIn('4001 Tüm lisans bölümleri 5', s)
        self.assertIn('4004 3 bölüm 12', s)
        self.assertIn('href="../rehber/kpss-nitelik-kodu-nasil-okunur/"', hub)

    def test_basliklar_sinira_sigar(self):
        for p in Path(self.docs, nit.KLASOR).rglob('index.html'):
            b = baslik(p.read_text(encoding='utf-8'))
            self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
            if b.startswith('KPSS'):
                self.assertTrue(b.endswith(' | KPSS Tercihi'), b)   # uzun cevap sığsın diye kod sayfasında site adı düşebilir

    def test_baslik_ve_aciklama_cevabi_yazar(self):
        s = oku(self.docs, nit.KLASOR, '4004')
        self.assertEqual(baslik(s), '4004 Nitelik Kodu: Alfa Bölümü +2 Bölüm, Taban Puanı 80,00')
        self.assertIn('4004 nitelik kodu nedir? Alfa Bölümü, Beta Bölümü veya Gama Bölümü mezunları başvurabilir. 2026/1 en düşük taban puanı', s)
        ctx = {'gorunen': {1: 'Metal Teknolojisi', 2: 'Metal Teknolojisi — Kaynakçılık', 3: 'Tarım — Seracılık', 4: 'Kimya / Kimya Bölümü'}}
        self.assertEqual(nit.bolum_ozeti({'adlar': [1, 2, 3, 4], 'anlam': 'Kimya, Metal Teknolojisi Alanı ve Dalları'}, ctx),
                         ['Kimya', 'Metal Teknolojisi', 'Seracılık'])
        self.assertEqual(nit._sigan(['Kimya', 'Çok Uzun Bölüm Adı'], 16, ' +{} Bölüm', 2), 'Kimya +1 Bölüm')
        self.assertEqual(nit._ara_buyuk('Mütercim-tercümanlık (ingilizce)'), 'Mütercim-Tercümanlık (İngilizce)')


class YeniKilavuzNitelikTest(unittest.TestCase):
    """acilan-<dönem>.json varken nitelik kodu sayfası: resmî anlam, bu dönemin kadroları, kapsamı değişen kod."""
    UZUN = 'Alfa Bölümü, Beta Bölümü ' + 'veya bunlara denk programlar, ' * 8 + 'lisans programlarının birinden mezun olmak.'

    @staticmethod
    def kadro(o, n=1, ku='ABC KURUMU', il='ANKARA', **ek):
        return {'k': '1', 'ku': ku, 'is': 'MEMUR', 'u': 'MEMUR', 'il': il, 'ic': 'MERKEZ', 't': 'TAŞRA', 'n': n, 'o': o, 's': [], **ek}

    def uret(self, donem='2026-2', simdi=datetime(2026, 12, 22, 12, tzinfo=TR), hazirla=None):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        docs = docs_kur(g.name)
        veri = {'donem': donem, 'sart': {'11': 'Arazide çalışmaya uygun olmak.'},
                'kadrolar': {'lisans': [self.kadro(['4001'], 5, tb=['2026-1', 71.5], s=['11']), self.kadro(['4001'], 2, 'XYZ KURUMU', 'VAN'),
                                        self.kadro(['4003']), self.kadro(['4003'], il='VAN'), self.kadro(['4004'])],
                             'onlisans': [], 'ortaogretim': []},
                'nit': {'lisans': {'4001': {'m': 'Herhangi bir lisans programından mezun olmak.', 'b': ['*']},
                                   '4003': {'m': 'Alfa Bölümü veya Beta Bölümü lisans programından mezun olmak.', 'b': ['1', '2']},
                                   '4004': {'m': self.UZUN, 'b': ['3', '2', '1']}}, 'onlisans': {}, 'ortaogretim': {}},
                'bolum': {'lisans': {'1': 'ALFA BÖLÜMÜ', '2': 'BETA BÖLÜMÜ', '3': 'GAMA BÖLÜMÜ'}, 'onlisans': {}, 'ortaogretim': {}}}
        (docs / 'puanlar' / f'acilan-{donem}.json').write_text(json.dumps(veri, ensure_ascii=False), encoding='utf-8')
        if hazirla:
            hazirla(docs)
        with mock.patch.object(ince_sayfa, 'MIN_KELIME', 0):
            urls = nit.yaz(docs, BASE, simdi)
        return docs, urls

    def test_giris_anlami_ve_kadroyu_soyler(self):
        docs, _ = self.uret()
        html = oku(docs, nit.KLASOR, '4001')
        s = ana_metin(html)
        self.assertEqual(baslik(html), '4001 Nitelik Kodu: Herhangi Bir Lisans Mezunu, 7 Kontenjan')
        self.assertIn('4001 nitelik kodunun anlamı: Herhangi bir lisans programından mezun olmak. KPSS 2026/2’de bu kodla 7 kişilik kadro açıldı. '
                      'Tercihlerin son günü 24 Aralık 2026.', s)
        self.assertEqual(s.count('Herhangi bir lisans programından mezun olmak'), 1)   # girişteki anlam kısa cevapta tekrarlanmaz
        self.assertIn('KPSS 2026/2: 4001 nitelik koduyla açılan kadrolar', s)
        self.assertIn('Memur Abc Kurumu Ankara 5 Arazide çalışmaya uygun olmak 71,50 (2026/1)', s)
        self.assertIn('KPSS 2026/2 kılavuzunda bu kodla en çok kişi alan kurum: Abc Kurumu (5 kişi).', s)
        self.assertIn('KPSS 2026/2’de 7 kişilik kadro açıldı', re.search(r'name="description" content="(.*?)"', html).group(1))
        self.assertNotIn('merkezi-atama', html)   # hedef sayfa üretilmemişse bağlantı verilmez

    def test_tercih_bitince_son_gun_yazilmaz(self):
        docs, _ = self.uret(simdi=datetime(2026, 12, 25, 12, tzinfo=TR))
        s = gorunen(oku(docs, nit.KLASOR, '4001'))
        self.assertIn('7 kişilik kadro açıldı.', s)
        self.assertNotIn('son günü', s)

    def test_uzun_anlam_kisa_cevapta(self):
        docs, _ = self.uret()
        s = ana_metin(oku(docs, nit.KLASOR, '4004'))
        self.assertIn('4004 nitelik kodlu kadrolara 3 bölümden mezun olanlar başvurabilir; bölümlerin listesi aşağıda.', s)
        self.assertIn('ÖSYM kılavuzunda 4004 kodunun karşılığı: ' + self.UZUN, s)
        self.assertNotIn('kapsamı değişti', s)   # aynı bölümler başka sırada yazılmış: değişiklik değil

    def test_kapsami_degisen_kod(self):
        docs, urls = self.uret()
        s = ana_metin(oku(docs, nit.KLASOR, '4003'))
        self.assertIn('Beta Bölümü', s.split('Başvurabilen bölümler')[1].split('KPSS 2026/2:')[0])   # güncel liste
        self.assertIn('KPSS 2026/2 kılavuzunda bu kodun kapsamı değişti. Aşağıdaki kadrolar önceki kapsama göre açıldı.', s)
        self.assertIn(BASE + 'nitelik-kodu/4003/', urls)   # 1 eski + 2 yeni satır: eşik 3

    def test_acilmayan_kod_ve_hub(self):
        docs, _ = self.uret()
        self.assertIn('KPSS 2026/2’de bu kodla kadro açılmadı.', gorunen(oku(docs, nit.KLASOR, '4005')))
        hub = gorunen(oku(docs, nit.KLASOR))
        self.assertIn('2026/2 kişi sayısı', hub)
        self.assertIn('4001 Tüm lisans bölümleri 5 7', hub)

    def test_uzun_bolum_listesi_kadrolardan_sonra(self):
        with mock.patch.object(nit, 'BOLUM_ONCE', 2):
            docs, _ = self.uret()
        s = ana_metin(oku(docs, nit.KLASOR, '4004'))
        self.assertLess(s.index('KPSS 2026/2: 4004'), s.index('Başvurabilen bölümler'))

    def test_puan_aciklaninca_kadro_kalkar_anlam_kalir(self):
        def puan_ekle(docs):
            yol = docs / 'puanlar' / 'lisans.json'
            v = json.loads(yol.read_text(encoding='utf-8'))
            v['donemler']['2026-2'] = [satir('MEMUR', 75.0, nit_=['4001'])]
            yol.write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
            yol = docs / 'puanlar' / 'lisans-bolum.json'
            v = json.loads(yol.read_text(encoding='utf-8'))
            v['nitelikler']['2026-2'] = {'4001': ['*'], '4003': ['1'], '4004': ['1', '2', '3']}
            yol.write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
        docs, _ = self.uret(hazirla=puan_ekle)
        s = ana_metin(oku(docs, nit.KLASOR, '4001'))
        self.assertIn('4001 nitelik kodunun anlamı: Herhangi bir lisans programından mezun olmak.', s)
        self.assertNotIn('nitelik koduyla açılan kadrolar', s)
        self.assertNotIn('Beta', ana_metin(oku(docs, nit.KLASOR, '4003')))   # anlam ile bölüm listesi uyuşmuyorsa anlam yazılmaz


class PuanSartiSayfaTest(unittest.TestCase):
    """Açık ilanlarda yazan asgari KPSS puanı: /kpss-puanla/ açık ilan bölümü ve /kamu-personel-alimi/kpss-p* sayfaları."""
    P3 = 'KPSS P3 puan türünden en az {} puan almış olmak'
    LISTE = [
        ilan('a1', son='2099-03-01', ogrenim=['lisans'], ozet=P3.format(70)),
        ilan('a2', son='2099-03-02', ogrenim=['lisans'], ozet=P3.format(60)),
        ilan('a3', son='2099-03-03', ogrenim=['lisans'], sartlar=[{'metin': P3.format(60)}]),
        ilan('a4', son='2099-03-04', ogrenim=['onlisans'], ozet='KPSSP93 puan türünden en az 65 puan'),
        ilan('a5', son='2099-03-05', ogrenim=['lisans'], puan_turleri=['P3']),          # tür belli, asgari puan yazmıyor
        ilan('a6', son='2099-03-06', ogrenim=['lisans'], ozet='KPSS P48 puan türünden en az 50 puan'),   # P3/P93/P94 dışı: puana göre listede yok
    ]
    SAYFALI = {k['key'] for k in LISTE}

    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        cls.docs = docs_kur(cls.gecici.name)
        eski = dict(ks.SON_DEGISIM)
        cls.alim_urls = al.yaz(cls.docs, BASE, cls.LISTE, cls.SAYFALI, set(), SIMDI)   # site_uret sırası: önce alım, sonra puanla
        cls.urls = pl.yaz(cls.docs, BASE, cls.LISTE, cls.SAYFALI, set(), SIMDI)
        ks.SON_DEGISIM.clear()
        ks.SON_DEGISIM.update(eski)

    @classmethod
    def tearDownClass(cls):
        cls.gecici.cleanup()

    def test_puan_sarti_alanlari(self):
        self.assertEqual(pl.puan_sarti.sartlar(self.LISTE[0]), {'P3': 70})
        self.assertEqual(al.sart_metni(self.LISTE[3]), 'En az 65 (P93)')
        self.assertEqual(al.sart_metni(self.LISTE[4]), '')

    def test_puan_sayfasi_filtre_ve_sira(self):
        s = oku(self.docs, pl.KLASOR, '65-puan')
        bolum = re.search(r'(?s)KPSS 65 puanla başvurulabilecek açık ilanlar</h2>.*?</section>', s).group(0)
        anahtarlar = re.findall(r'ilan/(\w+)/', bolum)
        self.assertEqual(anahtarlar, ['a2', 'a3', 'a4'])   # asgari puanı 65 ya da altı, en yakın son tarih önce; a1 (70), a5 (puansız), a6 (P48) yok
        self.assertIn('En az 60 (P3)', bolum)
        self.assertIn('En az 65 (P93)', bolum)
        self.assertLess(s.index('başvurulabilecek açık ilanlar'), s.index('Lisans (P3)'))   # tarihsel bölümlerden önce
        s70 = oku(self.docs, pl.KLASOR, '70-puan')
        self.assertIn('ilan/a1/', s70)
        self.assertIn('En az 70 (P3)', s70)
        for p in (50, 55):
            self.assertNotIn('başvurulabilecek açık ilanlar', oku(self.docs, pl.KLASOR, f'{p}-puan'))

    def test_giris_ve_aciklama_sayiyi_bir_kez_yazar(self):
        s = oku(self.docs, pl.KLASOR, '65-puan')
        ana = ana_metin(s)
        self.assertIn('Şu an 3 açık ilana 65 puanla başvurulabiliyor; aşağıda ayrıca 65 ve altı taban puanla yerleşilen kadrolar (ÖSYM merkezi yerleştirme).', ana)
        self.assertEqual(ana.count('3 açık ilan'), 1)
        self.assertIn('content="KPSS 65 puanla 3 açık ilana başvurulabiliyor.', s)
        # açık ilan yoksa eski giriş
        self.assertIn('55 ve altı taban puanla yerleşilen kadrolar: ÖSYM merkezi yerleştirme.', ana_metin(oku(self.docs, pl.KLASOR, '55-puan')))

    def test_dizin_kurali(self):
        self.assertNotIn('noindex', oku(self.docs, pl.KLASOR, '65-puan'))
        liste = [ilan(f'b{i}', ozet='KPSS P3 puan türünden en az 50 puan') for i in range(3)]
        for kac, dizinde in ((3, True), (2, False)):
            with tempfile.TemporaryDirectory() as g:
                docs = docs_kur(g)
                urls = pl.yaz(docs, BASE, liste[:kac], {k['key'] for k in liste}, set(), SIMDI)
                s = oku(docs, pl.KLASOR, '50-puan')
            self.assertEqual(BASE + 'kpss-puanla/50-puan/' in urls, dizinde, kac)   # 50 puanda yerleşilen kadro yok: yalnız açık ilan sayısı belirler
            self.assertEqual('noindex' in s, not dizinde, kac)

    def test_hub_sutunu(self):
        hub = oku(self.docs, pl.KLASOR)
        self.assertIn('<th scope="col">Açık ilan</th>', hub)
        for p, beklenen in ((60, '2'), (65, '3'), (70, '4'), (80, '4')):
            satir_ = re.search(rf'<tr><td>(?:<a href="{p}-puan/">)?{p} puan(?:</a>)?</td>(.*?)</tr>', hub).group(1)
            self.assertEqual(re.findall(r'>([^<>]+)</td>', satir_)[-1], beklenen, p)
        self.assertIn('şu an başvurulabilen açık ilan sayısı', hub)

    def test_ilanlar_bos_veya_none(self):
        for ilanlar in (None, []):
            with tempfile.TemporaryDirectory() as g:
                docs = docs_kur(g)
                urls = pl.yaz(docs, BASE, ilanlar, None, None, SIMDI)
                s = oku(docs, pl.KLASOR, '65-puan')
                hub = oku(docs, pl.KLASOR)
            self.assertEqual(urls[0], BASE + 'kpss-puanla/')
            self.assertNotIn('başvurulabilecek açık ilanlar', s)
            self.assertIn('65 ve altı taban puanla yerleşilen kadrolar: ÖSYM merkezi yerleştirme.', ana_metin(s))
            self.assertIn('Açık ilan', hub)

    def test_kirpma_notu(self):
        cok = [ilan(f'c{i:03d}', ozet='KPSS P3 puan türünden en az 60 puan') for i in range(pl.ACIK_N + 5)]
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            pl.yaz(docs, BASE, cok, {k['key'] for k in cok}, set(), SIMDI)
            s = oku(docs, pl.KLASOR, '60-puan')
        self.assertEqual(s.count('/ilan/c'), pl.ACIK_N)
        self.assertIn(f'En yakın son başvurulu ilk {pl.ACIK_N} ilan gösteriliyor.', s)

    def test_p3_grup_sayfasi(self):
        self.assertIn(BASE + 'kamu-personel-alimi/kpss-p3/', self.alim_urls)   # 4 ilan: dizinde
        self.assertNotIn(BASE + 'kamu-personel-alimi/kpss-p93/', self.alim_urls)   # tek ilan: noindex
        s = oku(self.docs, al.KLASOR, 'kpss-p3')
        self.assertEqual(baslik(s), f'KPSS P3 ile Alım Yapan Kurumlar {SIMDI.year} | KPSS Tercihi')
        self.assertEqual(sorted(set(re.findall(r'ilan/(\w+)/', s))), ['a1', 'a2', 'a3', 'a5'])   # yalnız P3 anılan ilanlar
        self.assertIn('En az 70 (P3)', s)
        self.assertNotIn('(P93)', re.search(r'(?s)Başvurusu açık ilanlar</h2>.*?</section>', s).group(0))
        self.assertIn('KPSS P3 ile başvuruda en az kaç puan isteniyor? 60 puan: 2 ilan, 70 puan: 1 ilan. 1 ilan için en az puanı ilan metninde kontrol edin.',
                      gorunen(s))
        faq = [v for v in jsonlar(s) if v['@type'] == 'FAQPage'][0]
        self.assertEqual(faq['mainEntity'][0]['name'], 'KPSS P3 ile başvuruda en az kaç puan isteniyor?')
        self.assertLessEqual(len(faq['mainEntity']), 3)
        self.assertNotIn('noindex', s)
        p93 = oku(self.docs, al.KLASOR, 'kpss-p93')
        self.assertIn('noindex', p93)
        self.assertIn('KPSS P93 ile başvuruda en az kaç puan isteniyor? 65 puan: 1 ilan.', gorunen(p93))
        self.assertNotIn('ilan metninde kontrol edin', p93)

    def test_p94_puansiz_ilan_icin_soru_yok(self):
        liste = [ilan('x', ogrenim=['ortaogretim'], puan_turleri=['P94'])]
        self.assertEqual([q for q, _ in al.sorular('kpss-p94', liste, {}, None) if 'en az kaç puan' in q], [])   # okunan değer yok: soru yazılmaz
        self.assertEqual(al.puan_yaz(70.5), '70,5')
        self.assertEqual(al.puan_yaz(60.0), '60')

    def test_capraz_baglanti(self):
        s = oku(self.docs, pl.KLASOR, '65-puan')
        self.assertIn('<a href="../../kamu-personel-alimi/kpss-p3/">KPSS P3 ile alım yapan kurumlar</a>', s)
        self.assertNotIn('kpss-p93/', s)   # noindex grup sayfasına bağlanmaz
        with tempfile.TemporaryDirectory() as g:
            docs = docs_kur(g)
            pl.yaz(docs, BASE, self.LISTE, self.SAYFALI, set(), SIMDI)   # alım sayfaları yazılmadı: dosya yok
            self.assertNotIn('kpss-p3/', oku(docs, pl.KLASOR, '65-puan'))


class EntegrasyonTest(unittest.TestCase):
    def test_alt_bilgi_baglantilari(self):
        alt = site_uret.alt_html('../')
        self.assertIn('<a href="../kamu-personel-alimi/">Kamu personel alımı</a>', alt)
        self.assertIn('<a href="../nitelik-kodu/">Nitelik kodları</a>', alt)
        self.assertLess(alt.index('KPSS tercih</a>'), alt.index('Kamu personel alımı</a>'))
        self.assertLess(alt.index('Kamu personel alımı</a>'), alt.index('Nitelik kodları</a>'))
        self.assertLess(alt.index('Nitelik kodları</a>'), alt.index('Rehberler</a>'))

    def test_ince_sayfa_klasorleri(self):
        import ince_sayfa
        for k in ('kamu-personel-alimi', 'kpss-puanla', 'nitelik-kodu'):
            self.assertIn(k, ince_sayfa.SABLON_KLASORLERI)

    def test_gercek_veriyle_uc_aile(self):
        with tempfile.TemporaryDirectory() as g:
            docs = Path(g)
            shutil.copytree(KOK / 'docs' / 'puanlar', docs / 'puanlar')
            urls = (al.yaz(docs, BASE, [], None, None, SIMDI) + pl.yaz(docs, BASE, [], None, None, SIMDI)
                    + nit.yaz(docs, BASE, SIMDI, kodlar={'4001', '4419', '3001', '2001'}))   # tüm kodlar yerine küçük bir alt küme: test hızlı kalır
            for yol in ('nitelik-kodu/4001', 'nitelik-kodu', 'kpss-puanla/60-puan', 'kpss-puanla', 'kamu-personel-alimi'):
                dosya = docs / yol / 'index.html'
                self.assertTrue(dosya.is_file(), yol)
                self.assertGreater(len(dosya.read_text(encoding='utf-8')), 3000, yol)
            self.assertIn(BASE + 'nitelik-kodu/4001/', urls)
            self.assertIn(BASE + 'kpss-puanla/', urls)
            self.assertIn('Tüm lisans bölümleri', gorunen(oku(docs, 'nitelik-kodu')))
            for klasor in ('kamu-personel-alimi', 'kpss-puanla', 'nitelik-kodu'):
                for p in (docs / klasor).rglob('index.html'):
                    b = baslik(p.read_text(encoding='utf-8'))
                    self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
                    self.assertTrue(b.endswith(' | KPSS Tercihi') or len(b + ' | KPSS Tercihi') > site_uret.TITLE_SINIRI, b)   # site adı yalnız sığmayınca düşer
                    for v in jsonlar(p.read_text(encoding='utf-8')):
                        self.assertIn(v['@type'], ('FAQPage', 'BreadcrumbList'))


if __name__ == '__main__':
    unittest.main()
