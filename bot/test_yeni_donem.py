"""ÖSYM yeni dönem aracı (bot/yeni_donem.py): duyuru seçimi, belge eşleme, özet tablosu ve doğrulama kuralları. Ağ kullanmaz."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nitelik_ayikla
import yeni_donem as yd

LISTE = """
<a href="/a-kilavuz">3 Temmuz 2026 KPSS-2026/1: Bazı Kamu Kurumlarına Yerleştirme Yapmak İçin Tercih Kılavuzu ve Tablolar</a>
<a href="/a-sonuc">24 Temmuz 2026 KPSS-2026/1: Yerleştirme Sonuçları Açıklandı</a>
<a href="/a-sayisal">24 Temmuz 2026 KPSS-2026/1: Yerleştirme Sonuçlarına İlişkin Sayısal Bilgiler</a>
<a href="https://baska.ornek/a">1 Ocak 2026 KPSS-2026/2: Yerleştirme Sonuçları Açıklandı</a>"""
OZET = 'LİSANS\n10\n5\n4\n1\nÖN LİSANS\n1.000\n3\n3\n0\nORTAÖĞRETİM\n20\n2\n2\n0\nTOPLAM\n1.030\n10\n9\n1\n'


class YeniDonem(unittest.TestCase):
    def test_duyurular_yalniz_istenen_donem_ve_osym(self):
        self.assertEqual(yd.duyurular(LISTE, '2026-1'), {'kilavuz': 'https://www.osym.gov.tr/a-kilavuz', 'sonuc': '2026-07-24',
                                                        'sayisal': 'https://www.osym.gov.tr/a-sayisal'})
        self.assertEqual(yd.duyurular(LISTE, '2026-2'), {})

    def test_belge_adlari_nitelik_ayikla_ile_ayni(self):
        adlar = {ad for _, ad in yd.KILAVUZ}
        self.assertTrue({a for ikili in nitelik_ayikla.BELGELER.values() for a in ikili} <= adlar)
        with self.assertRaises(yd.Hata):
            yd.kilavuz_belgeleri('<a href="https://dokuman.osym.gov.tr/g.pdf">Genel Bilgiler</a>')

    def test_sayisal_belgeler(self):
        a = lambda ad, m: f'<a href="https://dokuman.osym.gov.tr/{ad}.pdf">KPSS-2026/1 {m}</a>'
        s = a('o', 'Sayısal Bilgiler') + ''.join(a(d, f'En Küçük ve En Büyük Puanlar ({ad})') for d, ad in yd.OZET_ADI.items())
        self.assertEqual({k: v.rsplit('/', 1)[1] for k, v in yd.sayisal_belgeler(s).items()},
                         {'ozet': 'o.pdf', 'lisans': 'lisans.pdf', 'onlisans': 'onlisans.pdf', 'ortaogretim': 'ortaogretim.pdf'})

    def test_ozet_toplami_tutmali(self):
        self.assertEqual(yd.ozet_tablosu(OZET)['toplam'], (1030, 10, 9, 1))
        with self.assertRaises(yd.Hata):
            yd.ozet_tablosu(OZET.replace('1.030', '1.031'))

    def test_dogrulama(self):
        ozet = {'lisans': (10, 5, 4, 1)}
        k = {'kod': '1', 'kontenjan': 5, 'yerlesen': 4, 'nit': ['4001']}
        eski = {'donemler': {'2025-2': [{'kod': '9'}]}}
        yeni = {'donemler': {'2025-2': [{'kod': '9'}], '2026-1': [k]}}
        yd.dogrula('lisans', '2026-1', eski, yeni, ozet)
        for bozuk in ({'2025-2': [], '2026-1': [k]}, {'2025-2': [{'kod': '9'}], '2026-1': [{**k, 'yerlesen': 5}]},
                      {'2025-2': [{'kod': '9'}], '2026-1': [{a: b for a, b in k.items() if a != 'nit'}]}):
            with self.assertRaises(yd.Hata):
                yd.dogrula('lisans', '2026-1', eski, {'donemler': bozuk}, ozet)


if __name__ == '__main__':
    unittest.main()
