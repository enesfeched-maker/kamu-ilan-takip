"""Taban puanı arşivinin indirilebilir tablosu: satır sayısı, sayı biçimi ve sayfadaki bağlantı."""
import csv
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import puan_sayfalari as ps

KOK = Path(__file__).resolve().parent.parent


class AcikVeriTest(unittest.TestCase):
    def test_tablo_ornek_veriyle(self):
        satir = {'kod': '1', 'kurum': 'A; B', 'il': 'VAN', 'teskilat': 'Taşra', 'unvan': 'ANBAR MEMURU', 'kontenjan': 2, 'yerlesen': 0, 'min': None, 'max': 80.5, 'nit': ['3001', '6225']}
        metin, n = ps.csv_metni({'onlisans': ('Önlisans', {'donemler': {'2024-1': [satir], '2025-2': [dict(satir, kod='2')]}})})
        satirlar = list(csv.reader(io.StringIO(metin), delimiter=';'))
        self.assertEqual((n, len(satirlar)), (2, 3))
        self.assertEqual(satirlar[0], list(ps.CSV_SUTUNLARI))
        self.assertEqual([s[2] for s in satirlar[1:]], ['2', '1'])   # yeni dönem üstte
        self.assertEqual(satirlar[2], ['2024/1', 'Önlisans', '1', 'A; B', 'VAN', 'Taşra', 'ANBAR MEMURU', '2', '0', '', '80,5', '3001 6225'])

    def test_sayfada_baglanti_ve_dosya(self):
        with tempfile.TemporaryDirectory() as g:
            docs = Path(g)
            (docs / 'puanlar').mkdir()
            shutil.copy(KOK / 'docs' / 'puanlar' / 'ortaogretim.json', docs / 'puanlar')
            veri = json.loads((docs / 'puanlar' / 'ortaogretim.json').read_text(encoding='utf-8'))
            ps.puan_sayfalarini_uret(docs, 'https://kpsstercihi.com/')
            ham = (docs / ps.KLASOR / ps.CSV_ADI).read_bytes()
            self.assertTrue(ham.startswith(b'\xef\xbb\xbf'))   # Excel Türkçe harfleri doğru açsın
            beklenen = sum(len(v) for v in veri['donemler'].values())
            self.assertEqual(len(list(csv.reader(io.StringIO(ham.decode('utf-8-sig')), delimiter=';'))) - 1, beklenen)
            html = (docs / ps.KLASOR / 'index.html').read_text(encoding='utf-8')
            self.assertIn(f'href="{ps.CSV_ADI}" download', html)
            self.assertIn(f'{ps.tam(beklenen)} kadro', html)
            ld = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html)]
            self.assertEqual([d['distribution'][0]['contentUrl'] for d in ld if d.get('@type') == 'Dataset'], [f'https://kpsstercihi.com/{ps.KLASOR}/{ps.CSV_ADI}'])


if __name__ == '__main__':
    unittest.main()
