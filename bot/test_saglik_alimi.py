import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import rehberler
import saglik_alimi as sa
import site_uret as su
import statik_icerik as si
import tercih_haftasi

KOK = Path(__file__).resolve().parent.parent
TR = timezone(timedelta(hours=3))
BASE = 'https://kpsstercihi.com/'
SURERKEN, SONRA = datetime(2026, 12, 31, 12, tzinfo=TR), datetime(2027, 1, 9, tzinfo=TR)


class SaglikAlimiTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.veri = sa.oku(KOK / 'docs', '2026-3')
        cls.t = tempfile.TemporaryDirectory()
        cls.docs = Path(cls.t.name)
        (cls.docs / 'puanlar').mkdir()
        (cls.docs / 'puanlar' / 'saglik-2026-3.json').write_text(json.dumps(cls.veri), encoding='utf-8')
        cls.urls = sa.yaz(cls.docs, BASE, SURERKEN)
        cls.sayfa = {u[len(BASE):]: (cls.docs / u[len(BASE):] / 'index.html').read_text(encoding='utf-8') for u in cls.urls}

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def test_toplamlar(self):
        """ÖSYM: 2026/3 kılavuzu 16.857 + 9.582 + 2.622 = 29.061; 2025/5 sayısal bilgileri 7.611 + 6.339 + 1.297."""
        self.assertEqual([sa.toplam(self.veri, d) for d, _, _ in sa.DUZEYLER], [16857, 9582, 2622])
        self.assertEqual([sa.taban_ozeti(sa.taban_kayitlari(self.veri, d))['n'] for d, _, _ in sa.DUZEYLER], [7611, 6339, 1297])

    def test_veri_butun(self):
        kodlar = [k['k'] for l in self.veri['kadrolar'].values() for k in l]
        self.assertEqual(len(kodlar), len(set(kodlar)))
        for duzey, l in self.veri['kadrolar'].items():
            for k in l:
                for o in k['o']:
                    self.assertTrue(self.veri['nit'][duzey][o]['m'], o)
                if 'a' in k:
                    self.assertLess(k['a'], len(self.veri['not']))
            for v in self.veri['nit'][duzey].values():
                for b in v['b']:
                    self.assertTrue(b.endswith('-*') or b in self.veri['bolum'][duzey], b)

    def test_her_sayfa(self):
        self.assertEqual(len(self.urls), len(set(self.urls)))
        basliklar = []
        for yol, h in self.sayfa.items():
            self.assertEqual(h.count('<h1>'), 1, yol)
            self.assertNotIn('noindex', h, yol)
            self.assertNotIn('None', re.sub(r'<script.*?</script>', '', h, flags=re.S), yol)
            baslik = re.search(r'<title>(.*?)</title>', h).group(1)
            self.assertLessEqual(len(baslik), su.TITLE_SINIRI, yol)
            self.assertNotIn('…', re.search(r'name="description" content="(.*?)"', h).group(1), yol)
            basliklar.append(baslik)
        self.assertEqual(len(basliklar), len(set(basliklar)))

    def test_ic_baglantilar_var(self):
        """Sayfaların kendi aralarındaki bağlantılar üretilen bir sayfaya gider."""
        kok = self.docs / sa.klasor('2026-3')
        for yol in self.sayfa:
            for h in re.findall(r'<a [^>]*href="([^"#?]*)', self.sayfa[yol]):
                if ':' in h:
                    continue
                hedef = (self.docs / yol / h).resolve()
                if kok.resolve() in (hedef, *hedef.parents):
                    self.assertTrue((hedef / 'index.html').is_file(), f'{yol} -> {h}')

    def test_her_kod_ve_unvan_yaziyor(self):
        h = self.sayfa[f'{sa.klasor("2026-3")}/{sa.NITELIK}/']
        for l in self.veri['nit'].values():
            for kod in l:
                self.assertIn(f'id="kod-{kod}"', h)
        ana = self.sayfa[sa.klasor('2026-3') + '/']
        for l in self.veri['kadrolar'].values():
            for u in {k['u'] for k in l}:
                self.assertIn(sa.esc(sa._ad(u)), ana)

    def test_tercih_bitince_metin_degisir(self):
        with tempfile.TemporaryDirectory() as t:
            docs = Path(t)
            (docs / 'puanlar').mkdir()
            (docs / 'puanlar' / 'saglik-2026-3.json').write_text(json.dumps(self.veri), encoding='utf-8')
            sa.yaz(docs, BASE, SONRA)
            h = (docs / 'kpss-2026-3-saglik-bakanligi' / 'hemsire' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('Tercihler 7 Ocak 2027 günü bitti.', h)
        self.assertNotIn('Tercihlerin son günü', h)
        self.assertIn('Tercihlerin son günü 7 Ocak 2027, saat 23.59.', self.sayfa['kpss-2026-3-saglik-bakanligi/hemsire/'])

    def test_donem_takvimde(self):
        d = next(x for x in rehberler.TERCIH_DONEMLERI if x[0] == 'KPSS-2026/3')
        self.assertEqual(d[2:], ('2026-12-30', '2027-01-07'))
        self.assertEqual(rehberler.TERCIH_UCRETI['KPSS-2026/3'], sa.BILGI['2026-3']['ucret'])

    def test_ana_sayfa_kutusu_ve_reklam(self):
        self.assertEqual(si.kadro_bagi(SURERKEN, self.docs)[0], 'kpss-2026-3-saglik-bakanligi/')
        yollar = [p.relative_to(self.docs).as_posix() for desen in tercih_haftasi.KADRO_DESENI for p in self.docs.glob(desen)]
        self.assertIn('kpss-2026-3-saglik-bakanligi/hemsire', yollar)

    def test_nitelik_eki(self):
        html, kisi = sa.nitelik_eki(self.docs, 'lisans', '4605', '../../')
        self.assertEqual(kisi, 11263)
        self.assertIn('kpss-2026-3-saglik-bakanligi/hemsire/', html)
        self.assertEqual(sa.nitelik_eki(self.docs, 'lisans', '4001', '../../'), ('', 0))


if __name__ == '__main__':
    unittest.main()
