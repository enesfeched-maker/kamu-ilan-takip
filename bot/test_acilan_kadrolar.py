import json
import re
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

import acilan_kadrolar as ak
import statik_icerik as si

KOK = Path(__file__).resolve().parent.parent
TR = timezone(timedelta(hours=3))
BASE = 'https://kpsstercihi.com/'


class AcilanKadrolarTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.donem = ak.son_donem(KOK / 'docs')
        cls.veri = json.loads((KOK / 'docs' / 'puanlar' / f'acilan-{cls.donem}.json').read_text(encoding='utf-8'))

    def html(self, simdi):
        return ak.sayfa(BASE, self.veri, KOK / 'docs', simdi)[1]

    def test_veri_butun(self):
        """Her kadronun kodu tekil; öğrenim ve şart kodlarının hepsi tanımlı; kişi sayısı en az 1."""
        kodlar = []
        for duzey, satirlar in self.veri['kadrolar'].items():
            for k in satirlar:
                kodlar.append(k['k'])
                self.assertGreaterEqual(k['n'], 1)
                for o in k['o']:
                    self.assertTrue(self.veri['nit'][duzey][o]['m'], o)
                for s in k['s']:
                    self.assertIn(s, self.veri['sart'])
                if k.get('tb'):
                    self.assertTrue(0 < k['tb'][1] <= 100 and k['tb'][0] < self.donem)
        self.assertEqual(len(kodlar), len(set(kodlar)))

    def test_2026_2_toplamlari(self):
        """ÖSYM kılavuzu: 2.180 lisans + 1.030 önlisans + 568 ortaöğretim = 3.778 kişi."""
        v = json.loads((KOK / 'docs' / 'puanlar' / 'acilan-2026-2.json').read_text(encoding='utf-8'))
        self.assertEqual([ak.kisi(v['kadrolar'][d]) for d, _, _ in ak.DUZEYLER], [2180, 1030, 568])
        self.assertEqual(ak.kisi(ak.herkese_acik(v, 'lisans')), 27)

    def test_unvan_tablosu(self):
        tablo = ak.unvan_tablosu(self.veri)
        self.assertEqual(len(tablo), ak.UNVAN_N)
        self.assertEqual([x[1] for x in tablo], sorted((x[1] for x in tablo), reverse=True))
        for u, n, g in tablo:
            self.assertEqual(n, sum(g.values()), u)
        # Birden çok 'Bakınız' şartı olan kadroda aynı söz yinelenmez
        self.assertNotIn('Kılavuzdaki özel şartlar; Kılavuzdaki özel şartlar', self.html(datetime(2026, 12, 18, 12, tzinfo=TR)))

    def test_bolum_tablosu(self):
        for duzey in ak.BOLUMLER:
            tablo = ak.bolum_tablosu(self.veri, duzey)
            self.assertGreater(len(tablo), 15)
            self.assertEqual([x[1] for x in tablo], sorted((x[1] for x in tablo), reverse=True))

    def test_sayfa(self):
        h = self.html(datetime(2026, 12, 18, 12, tzinfo=TR))
        self.assertEqual(h.count('<h1>'), 1)
        self.assertIn('"@type":"FAQPage"', h)
        self.assertNotIn('None', re.sub(r'<script.*?</script>', '', h, flags=re.S))
        self.assertIn('data-veri="../puanlar/acilan-', h)
        self.assertLessEqual(len(re.search(r'<title>(.*?)</title>', h).group(1)), 62)

    def test_donem_bitince_metin_degisir(self):
        surerken, sonra = self.html(datetime(2026, 12, 24, 12, tzinfo=TR)), self.html(datetime(2027, 1, 5, tzinfo=TR))
        self.assertIn('saat 23.59', surerken)
        self.assertNotIn('günü bitti', surerken)
        self.assertIn('günü bitti', sonra)

    def test_onceki_donemler(self):
        g = ak.onceki_donemler(KOK / 'docs', '2026-2')
        self.assertEqual(list(g), ['2026-1', '2025-2'])
        self.assertEqual(g['2026-1'], {'lisans': 977, 'onlisans': 828, 'ortaogretim': 278})

    def test_yaz_ve_kutu(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / 'puanlar').mkdir()
            self.assertEqual(ak.yaz(t, BASE), [])
            (t / 'puanlar' / 'acilan-2026-2.json').write_text(json.dumps(self.veri), encoding='utf-8')
            self.assertEqual(ak.yaz(t, BASE, datetime(2026, 12, 18, tzinfo=TR)), [BASE + 'kpss-2026-2-merkezi-atama/'])
            self.assertTrue((t / 'kpss-2026-2-merkezi-atama' / 'index.html').is_file())
            self.assertEqual(si.kadro_bagi(datetime(2026, 12, 18, tzinfo=TR), t)[0], 'kpss-2026-2-merkezi-atama/')
        self.assertIsNone(si.kadro_bagi(datetime(2026, 12, 18, tzinfo=TR)))


if __name__ == '__main__':
    unittest.main()
