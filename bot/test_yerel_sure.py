"""2 Aralık 2026: yerel tarama süre sınırına takılınca hiçbir şey aktaramıyordu; artık süre dolunca eski kayıt korunur."""
import unittest
from datetime import timedelta
from unittest import mock

import ek_kaynaklar
import yerel_tara

KK = 'https://kariyerkapisi.gov.tr/IlanDetay?i='


def ayrinti(saat_once):
    return {'detay_guncelleme': (ek_kaynaklar.now() - timedelta(hours=saat_once)).isoformat(),
            'kk_detay_surumu': yerel_tara.SURUM, 'sartlar': ['x']}


class SureSiniri(unittest.TestCase):
    def setUp(self):
        self.registry = {'ilanlar': [{'id': KK + 'eski', 'link': KK + 'eski'}, {'id': KK + 'yeni', 'link': KK + 'yeni'}]}
        self.old = {'detaylar': {KK + 'eski': ayrinti(30)}}   # 12 saatten eski
        yamalar = [mock.patch.object(yerel_tara, 'read_sbb', return_value=([], 0)),
                   mock.patch.object(yerel_tara, 'csb_oku', return_value=([], 0)),
                   mock.patch.object(yerel_tara, 'eksik_logolar', return_value={}),
                   mock.patch.object(yerel_tara.time, 'sleep')]
        for y in yamalar:
            y.start()
            self.addCleanup(y.stop)

    def test_sure_dolunca_yeni_okunur_eski_korunur(self):
        okunan = []
        with mock.patch.object(yerel_tara, 'detay_oku', side_effect=lambda l: okunan.append(l) or ayrinti(0)):
            sonuc = yerel_tara.collect(self.registry, self.old, sure=0)
        self.assertEqual(okunan, [KK + 'yeni'])
        self.assertIn(KK + 'eski', sonuc['detaylar'])    # sitede kaybolmasın
        self.assertIn(KK + 'yeni', sonuc['detaylar'])

    def test_sure_varken_eski_de_tazelenir(self):
        okunan = []
        with mock.patch.object(yerel_tara, 'detay_oku', side_effect=lambda l: okunan.append(l) or ayrinti(0)):
            yerel_tara.collect(self.registry, self.old, sure=600)
        self.assertEqual(sorted(okunan), [KK + 'eski', KK + 'yeni'])


if __name__ == '__main__':
    unittest.main()
