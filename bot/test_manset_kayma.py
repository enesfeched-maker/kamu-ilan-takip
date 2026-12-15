"""Ana sayfa vitrini sayfayı kaydırmamalı (PageSpeed CLS, 15 Aralık 2026)."""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / 'docs' / 'ana.css').read_text(encoding='utf-8')


class MansetKaymasi(unittest.TestCase):
    def test_gizli_slayt_yer_tutar(self):
        self.assertRegex(CSS, r'\.slayt\[hidden\]\{display:flex!important;visibility:hidden\}')

    def test_bos_vitrin_dolu_vitrin_kadar_yer_ayirir(self):
        boylar = [int(x) for x in re.findall(r'\.manset-ic\{[^}]*min-height:(\d+)px', CSS)]
        self.assertEqual(boylar, [456, 344, 354, 406])

    def test_yan_menu_yer_ayirir(self):
        self.assertIn('.yan-panel{min-height:585px}', CSS)


if __name__ == '__main__':
    unittest.main()
