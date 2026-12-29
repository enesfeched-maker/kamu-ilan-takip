import json
import re
import unittest
from datetime import datetime

import indexnow
import yz_gorunurluk as yz

BASE = 'https://kpsstercihi.com/'


class LlmsTest(unittest.TestCase):
    def test_tam_metin_tum_ilanlar_ve_sss(self):
        kayitlar = [{'key': str(n), 'kurum': f'K{n}', 'son_tarih': '2026-11-20'} for n in range(yz.LLMS_EN_COK + 5)]
        puanli = yz.llms_metni(kayitlar, BASE, datetime(2026, 10, 12, 9),
                               puan_bilgileri=[('lisans', 'Lisans', '2026-1', [('Soru?', 'Cevap.')], [70, 75])])
        self.assertIn('## KPSS taban puanları: kısa bilgiler', puanli)
        self.assertIn('- Soru? Cevap.', puanli)
        self.assertIn(f'[70–75 puan]({BASE}kpss-taban-puanlari/lisans/70-75-puan/)', puanli)
        self.assertLess(puanli.index('kısa bilgiler'), puanli.index('## Açık ilanlar'))
        kisa = yz.llms_metni(kayitlar, BASE, datetime(2026, 10, 12, 9))
        self.assertNotIn('kısa bilgiler', kisa)
        tam = yz.llms_tam_metni(kayitlar, BASE, datetime(2026, 10, 12, 9))
        self.assertIn('ilan daha', kisa)
        self.assertNotIn('ilan daha', tam)
        self.assertIn(f'ilan/{yz.LLMS_EN_COK + 4}/', tam)
        self.assertIn('## Sık sorulan sorular', tam)

    def test_acik_ilanlar_tarih_sirasiyla_listelenir_bitmis_ve_kopya_atlanir(self):
        kayitlar = [
            {'key': 'b', 'kurum': 'B Bakanlığı', 'manset': '5 Memur', 'son_tarih': '2026-11-02', 'durum': 'ok', 'iller': ['Ankara'],
             'ogrenim': ['lisans'], 'kpss': 'kpss', 'puan_turleri': ['P3']},
            {'key': 'a', 'kurum': 'A Belediyesi', 'manset': '3 İşçi', 'son_tarih': '2026-10-20', 'durum': 'soon', 'kpss': 'kpsssiz'},
            {'key': 'x', 'kurum': 'Bitmiş', 'son_tarih': '2026-10-01', 'durum': 'expired'},
            {'key': 'k', 'kurum': 'Kopya', 'son_tarih': '2026-10-21', 'durum': 'ok', 'kopya_of': 'a'},
            {'key': 's', 'kurum': 'Sayfasız', 'son_tarih': '2026-10-22', 'durum': 'ok'},
        ]
        metin = yz.llms_metni(kayitlar, BASE, datetime(2026, 10, 12, 9), {'a', 'b', 'x', 'k'})
        self.assertTrue(metin.startswith('# KPSS Tercihi\n'))
        self.assertIn('## Açık ilanlar (2)', metin)
        self.assertLess(metin.index('ilan/a/'), metin.index('ilan/b/'))
        self.assertIn('- [B Bakanlığı — 5 Memur](https://kpsstercihi.com/ilan/b/): Ankara; lisans; KPSS P3; son başvuru 2 Kasım 2026', metin)
        self.assertIn('KPSS şartı yok', metin)
        self.assertNotIn('Bitmiş', metin)
        self.assertNotIn('Kopya', metin)
        self.assertNotIn('Sayfasız', metin)

    def test_sss_hakkimizda_sayfasinda(self):
        import bilgi_sayfalari
        self.assertIn(f'url={BASE}hakkimizda/"', yz.sss_sayfasi(BASE))
        html = bilgi_sayfalari.sayfa('hakkimizda', BASE)[1]
        self.assertEqual(html.count('id="sss"'), 1)
        self.assertNotIn('id="sss"', bilgi_sayfalari.sayfa('gizlilik', BASE)[1])
        for s, _ in yz.SSS:
            (self.assertNotIn if s in yz.SSS_HAKKIMIZDA_DISI else self.assertIn)(f'<h3>{s}</h3>', html)
        self.assertLessEqual(set(yz.SSS_HAKKIMIZDA_DISI), {s for s, _ in yz.SSS})


class IndexNowTest(unittest.TestCase):
    def harita(self, *yollar):
        return '<urlset>' + ''.join(f'<url><loc>{BASE}{y}</loc></url>' for y in yollar) + '</urlset>'

    def test_yalniz_yeni_adresler_bildirilir(self):
        liste = indexnow.bildirilecek(self.harita('', 'ilan/a/', 'ilan/b/'), self.harita('', 'ilan/a/'))
        self.assertEqual(liste, [BASE, BASE + 'llms.txt', BASE + 'ilan/b/'])
        self.assertEqual(indexnow.bildirilecek(self.harita('', 'ilan/a/'), self.harita('', 'ilan/a/')), [])

    def test_degisen_ve_kalkan_adresler_de_bildirilir(self):
        def harita(**gunler):
            return '<urlset>' + ''.join(f'<url><loc>{BASE}{y}/</loc>' + (f'<lastmod>{g}</lastmod>' if g else '') + '</url>'
                                        for y, g in gunler.items()) + '</urlset>'
        eski = harita(ayni='2026-12-01', degisen='2026-12-01', tarihsiz=None, tarihikalkan='2026-12-01')
        yeni = harita(ayni='2026-12-01', degisen='2026-12-29', tarihsiz=None, tarihikalkan=None)
        self.assertEqual(indexnow.bildirilecek(yeni, eski), [BASE + 'degisen/'])
        self.assertEqual(indexnow.bildirilecek(harita(ayni='2026-12-01'), harita(ayni='2026-12-01', giden='2026-12-01')),
                         [BASE, BASE + 'llms.txt', BASE + 'giden/'])

    def test_gonderim_anahtar_ve_host_tasir(self):
        gelen = {}

        class Yanit:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def ac(istek, timeout):
            gelen.update(json.loads(istek.data))
            return Yanit()

        self.assertEqual(indexnow.gonder([BASE], ac), 200)
        self.assertEqual(gelen['host'], 'kpsstercihi.com')
        self.assertEqual(gelen['keyLocation'], f'{BASE}{indexnow.ANAHTAR}.txt')
        self.assertEqual(gelen['urlList'], [BASE])


if __name__ == '__main__':
    unittest.main()

class BilgiSayfalariTest(unittest.TestCase):
    def test_gizlilik_ve_hakkimizda_statik(self):
        import bilgi_sayfalari
        adres, html = bilgi_sayfalari.sayfa('gizlilik', 'https://kpsstercihi.com/')
        self.assertEqual(adres, 'https://kpsstercihi.com/gizlilik/')
        self.assertIn('Google AdSense', html)
        self.assertIn('rel="canonical" href="https://kpsstercihi.com/gizlilik/"', html)
        self.assertIn('href="../gizlilik/"', html)   # alt bilgi bağlantısı
        self.assertIn('Telegram', bilgi_sayfalari.sayfa('hakkimizda', 'https://kpsstercihi.com/')[1])
