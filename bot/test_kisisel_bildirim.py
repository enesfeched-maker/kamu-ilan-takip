import unittest

import kisisel_bildirim as kb

KK = 'https://kariyerkapisi.gov.tr/IlanDetay?i=23e7a18e-d4dc-4da0-b402-5048c419dd4f'
ILAN = {'id': KK, 'link': KK, 'kurum': 'HSK', 'baslik': 'VHKİ alımı', 'son_tarih': '2026-12-18'}


class Isle(unittest.TestCase):
    def test_gecersiz_ve_degil_atlanir(self):
        s = kb.isle([{'id': 'a', 'karar': 'degil'}, {'id': '', 'karar': 'uygun'}, 'x', {'id': 'b', 'karar': 'uygun'}], {})
        self.assertEqual(list(s), ['b'])

    def test_var_olan_kayit_degismez(self):
        mevcut = {'a': {'karar': 'belki', 'neden': '', 'kadrolar': [], 'gonderildi': 'z'}}
        s = kb.isle([{'id': 'a', 'karar': 'uygun', 'neden': 'yeni'}], mevcut)
        self.assertEqual(s['a']['gonderildi'], 'z')
        self.assertEqual(s['a']['karar'], 'belki')

    def test_birlestir_gonderildi_korunur(self):
        ana = {'a': {'karar': 'uygun', 'gonderildi': 'z'}}
        dal = {'a': {'karar': 'uygun'}, 'b': {'karar': 'belki', 'gonderildi': 'sahte'}, 'c': {'karar': 'kotu'}}
        s = kb.birlestir(ana, dal)
        self.assertEqual(s['a']['gonderildi'], 'z')
        self.assertNotIn('gonderildi', s['b'])
        self.assertNotIn('c', s)


class Gonder(unittest.TestCase):
    def test_bir_kez_gider_kapanan_gitmez(self):
        kayitlar = {KK: {'karar': 'uygun', 'neden': 'Bölüm şartı yok.', 'kadrolar': ['VHKİ']},
                    'kapandi': {'karar': 'uygun'}}
        giden = []
        self.assertEqual(kb.gonder(kayitlar, [ILAN], lambda m: giden.append(m) or True, simdi='t'), 1)
        self.assertEqual(kb.gonder(kayitlar, [ILAN], lambda m: giden.append(m) or True), 0)
        self.assertEqual(len(giden), 1)
        self.assertEqual(giden[0]['click'], 'https://kpsstercihi.com/ilan/23e7a18e-d4dc-4da0-b402-5048c419dd4f/')
        self.assertIn('Son başvuru: 18.12.2026', giden[0]['message'])
        self.assertTrue(giden[0]['title'].startswith('✅'))
        self.assertNotIn('gonderildi', kayitlar['kapandi'])

    def test_hata_isaretlemez(self):
        kayitlar = {KK: {'karar': 'belki'}}

        def patla(_):
            raise OSError('ag')
        self.assertEqual(kb.gonder(kayitlar, [ILAN], patla), 0)
        self.assertNotIn('gonderildi', kayitlar[KK])

    def test_ikinci_kisi_ayri_kayit_ve_baslik(self):
        kayitlar = kb.isle([{'id': KK, 'karar': 'uygun'}, {'id': KK, 'karar': 'belki', 'kisi': 'Abin'}], {})
        self.assertEqual(sorted(kayitlar), sorted([KK, 'Abin|' + KK]))
        kayitlar = kb.birlestir({}, kayitlar)
        giden = []
        self.assertEqual(kb.gonder(kayitlar, [ILAN], lambda m: giden.append(m) or True), 2)
        self.assertEqual(sum(m['title'].startswith('Abin için · ⚠️') for m in giden), 1)


class Sifre(unittest.TestCase):
    def test_sifreli_dosya_acilir_iceriği_gorunmez_yanlis_anahtar_hata_verir(self):
        import json, os, tempfile
        from pathlib import Path
        from unittest import mock
        from cryptography.hazmat.primitives import serialization as s
        from cryptography.hazmat.primitives.asymmetric import rsa

        def cift():
            g = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            return (g.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()).decode(),
                    g.public_key().public_bytes(s.Encoding.PEM, s.PublicFormat.SubjectPublicKeyInfo))
        gizli, acik = cift()
        veri = {'Abin|' + KK: {'karar': 'belki', 'neden': 'şart', 'kisi': 'Abin', 'gonderildi': 't'}}
        with tempfile.TemporaryDirectory() as k:
            yol = Path(k) / 'kisisel.enc'
            yol.write_text(json.dumps(kb.sifrele(veri, acik)), encoding='utf-8')
            self.assertNotIn('Abin', yol.read_text(encoding='utf-8'))
            with mock.patch.dict(os.environ, KISISEL_ANAHTAR=gizli):
                self.assertEqual(kb.durum_oku(yol), veri)
            self.assertEqual(kb.durum_oku(Path(k) / 'yok'), {})
            with mock.patch.dict(os.environ, KISISEL_ANAHTAR=cift()[0]), self.assertRaises(Exception):
                kb.durum_oku(yol)
            with mock.patch.dict(os.environ, KISISEL_ANAHTAR=''), self.assertRaises(SystemExit):
                kb.durum_oku(yol)

    def test_depoda_sifresiz_karar_dosyasi_yok(self):
        self.assertFalse((kb.ROOT / 'denetim' / 'kisisel.json').exists())


class KanalAdi(unittest.TestCase):
    def test_gorunmez_karakter_ve_adres_atilir(self):
        import kisisel_bildirim as kb
        for ham in ('gizli-Kanal_1', '\ufeffgizli-Kanal_1\r\n', ' "gizli-Kanal_1" ', 'https://ntfy.sh/gizli-Kanal_1', 'ntfy.sh/gizli-Kanal_1/'):
            self.assertEqual(kb.kanal_adi(ham), 'gizli-Kanal_1', ham)

    def test_duzeltilemeyen_ad_gecersizdir(self):
        import kisisel_bildirim as kb
        for ham in (None, '', 'ilan/kanalı', 'çok-özel', 'x' * 65):
            self.assertIsNone(kb.kanal_adi(ham), ham)


if __name__ == '__main__':
    unittest.main()
