import json
import unittest
from pathlib import Path

import acilan_kadrolar as ak
import reels
import tercih_video as tv

KOK = Path(__file__).resolve().parent.parent


class TercihVideoTesti(unittest.TestCase):
    def setUp(self):
        self.addCleanup(reels.palet_sec, reels.R.ad)

    def test_her_konu_cizilir(self):
        donem = '2026-2'
        veri = json.loads((KOK / 'docs' / 'puanlar' / f'acilan-{donem}.json').read_text(encoding='utf-8'))
        for konu, palet in tv.PALET.items():
            reels.palet_sec(palet)
            s = tv.sahneler(konu, veri)
            self.assertGreaterEqual(len(s), 3, konu)
            self.assertTrue(s[-1].son)
            self.assertTrue(8 <= reels.video_suresi(s) <= 40, konu)
            for o in s[0].ogeler:   # kapak öğeleri yatay güvenli alanda
                self.assertLessEqual(o.x + o.katman.width, reels.VW, konu)

    def test_paylasim_tanimlari(self):
        sira = json.loads((KOK / 'sosyal' / 'ozel' / 'sira.json').read_text(encoding='utf-8'))
        tanimlar = [o['tanim'] for o in sira if 'ozel-tercih-' in o['tanim']]
        self.assertTrue(tanimlar)
        for yol in tanimlar:
            d = json.loads((KOK / yol).read_text(encoding='utf-8'))
            self.assertTrue((KOK / d['video']).is_file(), yol)
            self.assertLessEqual(len(d['baslik']), 100)
            self.assertLessEqual(len(d['etiketler']), 5)


if __name__ == '__main__':
    unittest.main()
