"""Sohbet videosu: eşya balonu, başa dönen son ve metindeki bilgilerin kılavuz kaydıyla uyumu."""
import unittest

import reels as r
import reels_sohbet as rs
import saglik_alimi as sa


class KancaDuzeni(unittest.TestCase):
    def test_kapanissiz_senaryo_son_mesajda_biter(self):
        sn = rs.SENARYOLAR['tercih-ucreti']
        sahneler = rs.sahneler_kur(sn, None, None)
        self.assertEqual(len(sahneler), 5)
        self.assertEqual(r.kare(sahneler, 0.0).size, (1080, 1920))
        self.assertEqual(len(rs.sahneler_kur(dict(sn, kapanis='Her gün yeni ilan'), None, None)), 6)

    def test_kapak_nedeni_vermez_esya_sonra_gelir(self):
        sn = rs.SENARYOLAR['tercih-ucreti']
        metinler = [m for _, m in sn['mesajlar']]
        self.assertNotIn('ücret', ' '.join([*sn['kanca'], *metinler[:2]]).lower())
        self.assertGreater(metinler.index('ESYA'), 2)
        self.assertIn('gönderdin mi', metinler[-1])
        self.assertIn('gönderdim', metinler[0])

    def test_ucret_ve_son_gun_kilavuz_kaydiyla_ayni(self):
        bilgi = sa.BILGI['2026-3']
        metin = ' '.join(m for _, m in rs.SENARYOLAR['tercih-ucreti']['mesajlar'])
        self.assertIn(f"{bilgi['ucret']} TL", metin)
        self.assertEqual(bilgi['odeme'], '2027-01-08')
        self.assertIn('8 Ocak', metin)


if __name__ == '__main__':
    unittest.main()
