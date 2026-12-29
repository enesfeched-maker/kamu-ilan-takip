"""Tercih haftası reklam düzeni, sonuç dönemi kutusu ve sonuç sayfası (15 Aralık 2026). Donmuş tarihlerle."""
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import puan_turleri
import rehberler
import statik_icerik as si
import tercih_haftasi as th
import yerlestirme_sonuclari as ys
from site_uret import REKLAM_BETIGI, TR

KOK = Path(__file__).resolve().parents[1]
an = lambda ay, gun: datetime(2099, ay, gun, 12, 0, tzinfo=TR)


class Donem(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, rehberler, 'TERCIH_DONEMLERI', rehberler.TERCIH_DONEMLERI)
        self.addCleanup(setattr, ys, 'gecmis', ys.gecmis)
        rehberler.TERCIH_DONEMLERI = [('KPSS-2098/1', 'Örnek yerleştirme', '2099-03-10', '2099-03-17')]


class ReklamDuzeni(Donem):
    def test_aktif_gunler(self):
        self.assertEqual([th.aktif(an(3, g)) for g in (6, 7, 10, 17, 18)], [False, True, True, True, False])

    def test_ana_sayfa_donemde_reklamsiz_sonra_geri_gelir(self):
        sayfa = f'<head><!--reklam-->{REKLAM_BETIGI}<!--/reklam--></head>'
        kapali = th.ana_sayfa(sayfa, True)
        self.assertNotIn('adsbygoogle', kapali)
        self.assertEqual(th.ana_sayfa(kapali, True), kapali)
        self.assertEqual(th.ana_sayfa(kapali, False), sayfa)

    def test_sabit_reklam_yalniz_altta(self):
        acik = th.sabit_reklam_alta(REKLAM_BETIGI, True)
        self.assertIn('crossorigin="anonymous" data-overlays="collapsed-bottom"></script>', acik)
        self.assertEqual(th.sabit_reklam_alta(acik, True), acik)
        self.assertEqual(th.sabit_reklam_alta(acik, False), REKLAM_BETIGI)
        import ince_sayfa
        self.assertEqual(ince_sayfa.reklami_cikar(acik), '')   # ince sayfa kalkanı niteliği olan betiği de tanır

    def test_uygula_yalniz_ana_sayfa_ve_tercih_yolu(self):
        with tempfile.TemporaryDirectory() as t:
            docs = Path(t)
            for yol, icerik in (('', f'<!--reklam-->{REKLAM_BETIGI}<!--/reklam-->'), ('puanlar', REKLAM_BETIGI), ('rehber/kpss-tercih', REKLAM_BETIGI), ('il', REKLAM_BETIGI)):
                (docs / yol).mkdir(parents=True, exist_ok=True)
                (docs / yol / 'index.html').write_text(icerik, encoding='utf-8')
            self.assertEqual(th.uygula(docs, an(3, 12)), 3)
            self.assertEqual((docs / 'il' / 'index.html').read_text(encoding='utf-8'), REKLAM_BETIGI)
            self.assertEqual(th.uygula(docs, an(3, 12)), 0)
            self.assertEqual(th.uygula(docs, an(3, 18)), 3)   # dönem bitti: hepsi eski hâline
            self.assertEqual((docs / 'puanlar' / 'index.html').read_text(encoding='utf-8'), REKLAM_BETIGI)

    def test_ana_sayfada_isaretler(self):
        metin = (KOK / 'docs' / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(len(th.REKLAM_ISARET.findall(metin)), 1)
        self.assertLess(metin.index('<!--tercih-->'), metin.index('id="manset"'))   # tercih kutusu manşetin üstünde


class SonucDonemi(Donem):
    sayfa = '<meta name="description" content="eski"><!--tercih--><!--/tercih--><p>son</p>'

    def test_bekleniyor_aciklandi_puanlar_ve_bitis(self):
        ys.gecmis = lambda: []
        self.assertIsNone(ys.durum(an(3, 17))[0])
        self.assertEqual(ys.durum(an(3, 18))[0], 'bekleniyor')
        self.assertIn('<!--tercih--><!--/tercih-->', si.tercih_yaz(self.sayfa, an(3, 18)))   # beklerken kutu yok
        self.assertIsNone(ys.durum(an(5, 2))[0])   # 45 gün sonra kutu kalkar
        self.assertIn('<!--tercih--><!--/tercih-->', si.tercih_yaz(self.sayfa, an(5, 2)))
        ys.gecmis = lambda: [{'donem': 'KPSS-2098/1', 'bas': '2099-03-10', 'son': '2099-03-17', 'sonuc': '2099-03-27', 'tercih': 10, 'kontenjan': 5, 'yerlesen': 5}]
        self.assertIn('<!--tercih--><!--/tercih-->', si.tercih_yaz(self.sayfa, an(3, 28)))
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'puanlar').mkdir()
            (Path(t) / 'puanlar' / 'lisans.json').write_text('{"donemler":{"2098-1":[]}}', encoding='utf-8')
            kutu = si.tercih_yaz(self.sayfa, an(3, 29), t)
            self.assertIn('KPSS 2098/1 taban puanları eklendi</h2>', kutu)
            self.assertIn('<a class="ana" href="kpss-taban-puanlari/"', kutu)
            self.assertEqual(si.tercih_yaz(kutu, an(3, 29), t), kutu)

    def test_tarih_tahmin_edilmez(self):
        ys.gecmis = lambda: [{'donem': 'KPSS-2097/2', 'bas': '2098-12-01', 'son': '2098-12-08', 'sonuc': '2098-12-18', 'tercih': 10, 'kontenjan': 5, 'yerlesen': 5}]
        soru, cevap = ys.cevaplar(an(3, 12))[0]
        self.assertEqual(soru, 'KPSS 2098/1 tercih sonuçları ne zaman açıklanacak?')
        self.assertIn('henüz duyurmadı', cevap)
        self.assertIn('10 gün sonra, 18 Aralık 2098', cevap)   # yalnız geçmiş dönemin gerçek tarihi
        r = next(r for r in rehberler.REHBERLER if r[0] == ys.SLUG)
        self.assertEqual(rehberler._baslik(r, an(3, 12)), 'KPSS 2098/1 tercih sonuçları ne zaman açıklanacak?')
        _, html = rehberler.sayfa(r, 'https://kpsstercihi.com/', None, an(3, 12))
        self.assertIn('<h1>KPSS 2098/1 tercih sonuçları ne zaman açıklanacak?</h1>', html)
        self.assertIn('"datePublished": "2026-12-15"', html)
        self.assertNotIn('{donem}', html + rehberler.hub('https://kpsstercihi.com/')[1])

    def test_aciklaninca_baslik_ve_aciklama(self):
        ys.gecmis = lambda: [{'donem': 'KPSS-2098/1', 'bas': '2099-03-10', 'son': '2099-03-17', 'sonuc': '2099-03-27', 'tercih': 10, 'kontenjan': 5, 'yerlesen': 5}]
        r = next(r for r in rehberler.REHBERLER if r[0] == ys.SLUG)
        _, html = rehberler.sayfa(r, 'https://kpsstercihi.com/', None, an(3, 28))
        self.assertIn('<h1>KPSS 2098/1 yerleştirme sonuçları açıklandı: taban puanları</h1>', html)
        self.assertIn('5 kontenjana 5 aday yerleşti', html)

    def test_sonuc_dosyasi_tutarli(self):
        v = json.loads(ys.TARIH_DOSYASI.read_text(encoding='utf-8'))
        for d in v:
            self.assertRegex(d['donem'], r'^KPSS-20\d\d/[12]$')
            self.assertTrue(d['bas'] < d['son'] < d['sonuc'])
            self.assertLessEqual(d['yerlesen'], d['kontenjan'])
            self.assertTrue(d['kaynak'].startswith('https://dokuman.osym.gov.tr/'))
            toplam = 0   # ÖSYM özetindeki kontenjan, sitedeki kadro kadro veriyle birebir aynı
            for duzey in ('lisans', 'onlisans', 'ortaogretim'):
                veri = json.loads((KOK / 'docs' / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))['donemler']
                toplam += sum(r['kontenjan'] for r in veri[ys._kod(d['donem'])])
            self.assertEqual(toplam, d['kontenjan'], d['donem'])


class PuanTurleri(unittest.TestCase):
    def test_agirlik_toplamlari(self):
        for satir in puan_turleri.GENEL + puan_turleri.ALAN + puan_turleri.DHBT:
            self.assertEqual(sum(v for _, v in puan_turleri.agirlik(satir[-1])), 100, satir[0])
        self.assertEqual(len(puan_turleri.ALAN), 44)   # P4–P48, P10 yok
        self.assertNotIn('P10', [p for p, _ in puan_turleri.ALAN])
        self.assertEqual(dict(puan_turleri.agirlik(dict(puan_turleri.ALAN)['P48'])),
                         {'Genel yetenek': 10, 'Genel kültür': 10, 'Hukuk': 20, 'İktisat': 20, 'Maliye': 20, 'Muhasebe': 20})

    def test_rehberde_tablo(self):
        r = next(r for r in rehberler.REHBERLER if r[0] == 'kpss-puan-turleri')
        _, html = rehberler.sayfa(r, 'https://kpsstercihi.com/')
        self.assertIn('<b>KPSSP48</b>', html)
        self.assertEqual(re.search(r'<h2>([^<]+)</h2>', html).group(1), 'Kısa cevaplar')


if __name__ == '__main__':
    unittest.main()
