import json
import unittest
from pathlib import Path

import reels
import saglik_alimi as sa
import saglik_video as sv

KOK = Path(__file__).resolve().parent.parent


class SaglikVideoTesti(unittest.TestCase):
    def setUp(self):
        self.addCleanup(reels.palet_sec, reels.R.ad)

    def test_her_konu_cizilir(self):
        veri = sa.oku(KOK / 'docs', sv.DONEM)
        self.assertEqual(len(sv.hemsiresiz_iller(veri)), 21)
        for konu, palet in sv.PALET.items():
            reels.palet_sec(palet)
            s = sv.sahneler(konu, veri)
            self.assertTrue(s[-1].son)
            self.assertTrue(8 <= reels.video_suresi(s) <= 40, konu)
            for o in s[0].ogeler:
                self.assertLessEqual(o.x + o.katman.width, reels.VW, konu)

    def test_paylasim_tanimlari(self):
        sira = {o['tanim'] for o in json.loads((KOK / 'sosyal/ozel/sira.json').read_text(encoding='utf-8'))}
        for konu in sv.PALET:
            yol = f'sosyal/ozel/ozel-saglik-{sv.DONEM}-{konu}.json'
            self.assertIn(yol, sira)
            d = json.loads((KOK / yol).read_text(encoding='utf-8'))
            self.assertTrue((KOK / d['video']).is_file(), yol)
            self.assertLessEqual(len(d['baslik']), 100)
            self.assertLessEqual(len(d['etiketler']), 5)


if __name__ == '__main__':
    unittest.main()
