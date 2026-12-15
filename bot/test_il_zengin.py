"""İl sayfalarının o ile özgü bölümleri (15 Aralık 2026)."""
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ince_sayfa
import il_sayfalari as ils
import il_zengin as iz
from site_uret import TR
from test_il_sayfalari import BASE, KOK, SIMDI, satir


class Birim(unittest.TestCase):
    def test_bolgeler_81_ili_bir_kez_kapsar(self):
        import kurum_sayfasi as ks
        hepsi = [i for iller in iz.BOLGELER.values() for i in iller.split()]
        self.assertEqual(sorted(hepsi), sorted(ks.IL_ADI.values()))
        self.assertEqual(iz.bolge('Van'), 'Doğu Anadolu')
        self.assertIsNone(iz.bolge('Atlantis'))

    def test_basamaklar_birikimli(self):
        veriler = {'lisans': ('Lisans', {})}
        dz = {'lisans': {'2026-1': [satir('A', 59.0), satir('B', 64.0), satir('C', 81.0), satir('D', None)]}}
        h = iz.basamak_tablosu('Ankara', dz, veriler)
        self.assertEqual(re.findall(r'<b>(\d+)</b> puan</td><td data-et="Lisans">([^<]+)<', h),
                         [('60', '1 / 3'), ('65', '2 / 3'), ('70', '2 / 3'), ('75', '2 / 3'), ('80', '2 / 3'), ('85', '3 / 3'), ('90', '3 / 3')])
        self.assertEqual(iz.basamak_tablosu('Ankara', {'lisans': {'2026-1': [satir('D', None)]}}, veriler), '')

    def test_sira_cumleleri(self):
        iller = {'Ankara': {'lisans': {'2026-1': [satir('A', 80.0, kont=3) for _ in range(6)]}}, 'Van': {'lisans': {'2026-1': [satir('A', 70.0) for _ in range(6)]}},
                 'Muş': {'lisans': {'2026-1': [satir('A', 60.0)]}}}
        ortak = iz.hazirla(iller, {}, ['2026-1'], '.')
        c = iz.konum_cumleleri('Ankara', ortak)
        self.assertIn('18 kontenjanla Ankara, 3 il arasında 1. sırada', c[0])
        self.assertIn('ortalaması en yüksek 1. il (ortalama taban puan 80,00', c[1])
        self.assertEqual(len(iz.konum_cumleleri('Muş', ortak)), 1)   # eşik altında: puan sırası yazılmaz


class GercekVeri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory()
        docs = Path(cls.t.name)
        shutil.copytree(KOK / 'docs' / 'puanlar', docs / 'puanlar', ignore=shutil.ignore_patterns('*.js', '*.css', '*.html'))
        gun = (SIMDI - timedelta(days=9)).date().isoformat()
        ham = [{'id': 'x1', 'link': 'https://ornek.gov.tr/x1', 'kurum': 'Muş Belediyesi', 'il': 'Muş', 'son_tarih': gun, 'baslik': '2 Zabıta Memuru alımı'}]
        cls.urls = ils.yaz(docs, BASE, [], None, None, SIMDI, ham)
        cls.sayfalar = {p.parent.name: p.read_text(encoding='utf-8') for p in (docs / 'il').glob('*/index.html')}

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def test_dizinlenen_iller_dolu_ve_farkli(self):
        metinler = {}
        for slug, s in self.sayfalar.items():
            if f'{BASE}il/{slug}/' not in self.urls:
                continue
            self.assertGreaterEqual(ince_sayfa.ana_kelime_sayisi(s), 600, slug)
            for b in ('Kısa cevaplar', 'il arasında', 'bölgesindeki diğer iller', 'Hangi bölümlere kadro açıldı?'):
                self.assertIn(b, s, slug)
            metinler[slug] = re.search(r'Öne çıkanlar</h2></div><ul>(.*?)</ul>', s, re.S).group(1)
        self.assertEqual(len(set(metinler.values())), len(metinler))   # hiçbir ilin özeti ötekiyle aynı değil

    def test_bolge_baglantilari_karsilikli(self):
        self.assertIn('<a href="../van/">Van</a>', self.sayfalar['mus'])
        self.assertIn('<a href="../mus/">Muş</a>', self.sayfalar['van'])
        self.assertNotIn('<a href="../mus/">', self.sayfalar['izmir'])


if __name__ == '__main__':
    unittest.main()
