"""Kadro kartları: çok kadroda kapalı satır, az kadroda açık kart (23 Aralık 2026)."""
import unittest

import site_uret as su


def kart(ad='Hemşire', duzey=('lisans',), govde='<ul><li>Şart</li></ul>'):
    return ad, 3, list(duzey), govde, [('KPSS', 'P3')]


class KadroKartlari(unittest.TestCase):
    def test_az_kadro_acik_kalir(self):
        h = su._kk_kartlari([kart(), kart('Ebe')])
        self.assertNotIn('<details', h)
        self.assertIn('<em>Mezuniyet</em> Lisans', h)

    def test_cok_kadro_kapali_satir(self):
        h = su._kk_kartlari([kart(), kart('Ebe', ('onlisans', 'ortaogretim')), kart('Şoför', ())])
        self.assertEqual(h.count('<details class="kk"'), 3)
        self.assertIn('data-og="onlisans ortaogretim"', h)
        self.assertIn('<span class="kk-og">Önlisans / Ortaöğretim</span><span class="kk-adet">3 kişi</span></summary>', h)
        self.assertNotIn('<em>Mezuniyet</em>', h)   # satırda yazıyor, içeride tekrarlanmaz
        self.assertEqual(h.count('<li>Şart</li>'), 3)   # şartların hepsi sayfada durur

    def test_ayrintisi_olmayan_kadro_acilir_gorunmez(self):
        h = su._kk_kartlari([kart(), kart(), ('Memur', 1, [], '', [])])
        self.assertEqual(h.count('<details'), 2)

    def test_duzey_puan_turunden_yoksa_metinden(self):
        self.assertEqual(su._kart_duzeyi(['Lisans mezunu olmak'], ['P94', 'P93']), ['onlisans', 'ortaogretim'])
        self.assertEqual(su._kart_duzeyi(['Önlisans mezunu olmak']), ['onlisans'])
        self.assertEqual(su._kart_duzeyi(['35 yaşını doldurmamış olmak']), [])


if __name__ == '__main__':
    unittest.main()