"""puan_sarti: ilan metninden KPSS puan türü ve asgari puan okuma (gerçek ilanlarda görülen yazımlar)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import puan_sarti as pst


def m(metin, **ek):
    return {'ozet': metin, **ek}


class PuanSartiTest(unittest.TestCase):
    def test_temel(self):
        self.assertEqual(pst.sartlar(m('KPSS P3 puan türünden en az 60 puan')), {'P3': 60})
        self.assertEqual(pst.sartlar(m('KPSS P94 puan türünden en az 70 puan almış olmak')), {'P94': 70})

    def test_asgari_ve_yazili_sayi(self):
        self.assertEqual(pst.sartlar(m('KPSSP3 puan türünden asgari 70 (yetmiş) ve üzerinde puan almış olmak')), {'P3': 70})

    def test_ve_uzeri(self):
        self.assertEqual(pst.sartlar(m('2026 KPSS P3 puan türünden 70 ve üzeri puan almış olmak')), {'P3': 70})   # 2026 yıl, puan değil
        self.assertEqual(pst.sartlar(m('KPSS-P48 puan türünden 80 ve üzeri puan almış olmak')), {'P48': 80})

    def test_kod_yazimlari(self):
        self.assertEqual(pst.sartlar(m('KPSSP(3) puan türünden en az 65 puan')), {'P3': 65})
        self.assertEqual(pst.sartlar(m('KPSS (P3) puan türünden geçerli sonuç belgesi ile en az 70 puan almış olmak')), {'P3': 70})
        self.assertEqual(pst.sartlar(m('P93 puan türünden en az 55 puan')), {'P93': 55})

    def test_cok_kodlu_cumle(self):
        s = pst.sartlar(m('lisans mezunları için KPSSP3, ön lisans mezunları için KPSSP93 ve lise mezunları için KPSSP94 '
                          'puan türünden en az 60 ve üzerinde'))
        self.assertEqual(s, {'P3': 60, 'P93': 60, 'P94': 60})
        s = pst.sartlar(m('ortaöğretim mezunları için KPSS P94, ön lisans mezunları için KPSS P93 puan türünden en az 70 (yetmiş) puan'))
        self.assertEqual(s, {'P94': 70, 'P93': 70})

    def test_uzun_liste_ve_sonraki_en_az(self):
        self.assertEqual(pst.sartlar(m('KPSSP17, KPSSP18, KPSSP22 ... puan türlerinin herhangi birinden en az 80 puan')),
                         {'P17': 80, 'P18': 80, 'P22': 80})
        self.assertEqual(pst.sartlar(m('KPSSP17, KPSSP18 puan türlerinin herhangi birinden. En az 80 puan almış olmak')),
                         {'P17': 80, 'P18': 80})

    def test_olumsuz_ornekler(self):
        for metin in ('KPSS P19, KPSS P24 ... puan türlerinin herhangi birinden', '2026 yılı KPSS (B) Lisans sınavına girmiş olmak',
                      'Boyu en az 170 cm olmak', '18 yaşını tamamlamış olmak', 'Ön Lisans mezunu olmak, en az 70 puan almış olmak'):
            self.assertEqual(pst.sartlar(m(metin)), {}, metin)
            self.assertIsNone(pst.en_az(m(metin)), metin)
        self.assertEqual(pst.sartlar(m('KPSS P19, KPSS P24 puan türlerinin herhangi birinden')), {})

    def test_ondalik_cumle_bolmez(self):
        self.assertEqual(pst.sartlar(m('KPSS P3 puan türünden en az 70,5 puan almış olmak')), {'P3': 70.5})
        self.assertEqual(pst.sartlar(m('KPSS P3 puan türünden en az 70.5 puan almış olmak')), {'P3': 70.5})

    def test_ayri_cumleler_karismaz(self):
        s = pst.sartlar(m('KPSS P3 puan türünden en az 60 puan almış olmak; KPSS P93 puan türünden en az 70 puan almış olmak.'))
        self.assertEqual(s, {'P3': 60, 'P93': 70})

    def test_ayni_kod_en_dusuk(self):
        it = {'sartlar': [{'metin': 'KPSS P3 puan türünden en az 70 puan'}, {'metin': 'KPSS P3 puan türünden en az 60 puan'}]}
        self.assertEqual(pst.sartlar(it), {'P3': 60})

    def test_kaynaklar(self):
        self.assertEqual(pst.sartlar({'belge_ozeti': 'KPSS P3 puan türünden en az 60 puan'}), {'P3': 60})
        self.assertEqual(pst.sartlar({'kadro_detay': [{'maddeler': ['x', 'KPSS P94 puan türünden en az 62 puan']}]}), {'P94': 62})
        self.assertEqual(pst.sartlar({'kadro_ortak': [['Genel', ['KPSS P93 puan türünden en az 66 puan']]]}), {'P93': 66})

    def test_eksik_alanlar(self):
        for it in ({}, {'ozet': None, 'sartlar': None, 'kadro_detay': None, 'kadro_ortak': None, 'puan_turleri': None},
                   {'sartlar': [None, {'metin': None}], 'kadro_detay': [{'maddeler': None}], 'kadro_ortak': [['x', None]]}, None):
            self.assertEqual(pst.sartlar(it), {})
            self.assertEqual(pst.turler(it), set())
            self.assertIsNone(pst.en_az(it))

    def test_turler(self):
        self.assertEqual(pst.turler({'puan_turleri': ['P3', 'P94']}), {'P3', 'P94'})
        self.assertEqual(pst.turler(m('KPSSP93 ve KPSS-P48 puan türü', puan_turleri=['P3'])), {'P3', 'P93', 'P48'})
        self.assertEqual(pst.turler(m('2026 yılı KPSS (B) Lisans')), set())

    def test_en_az(self):
        it = m('KPSSP3 için en az 70, KPSSP93 puan türünden en az 60 puan')
        self.assertEqual(pst.sartlar(it), {'P3': 70, 'P93': 60})
        self.assertEqual(pst.en_az(it), 60)
        self.assertEqual(pst.en_az(it, ('P3',)), 70)
        self.assertIsNone(pst.en_az(it, ('P94',)))
        self.assertIsNone(pst.en_az(m('KPSS P48 puan türünden en az 80 puan')))   # varsayılan kodlarda yok

class HamKayitTest(unittest.TestCase):
    def tearDown(self):
        pst.ham_kaydet([])

    def test_kisa_kayit_ham_ilandan_okunur(self):
        ham = {'id': 'x1', 'sartlar': [{'metin': 'KPSS P3 puan türünden en az 65 puan almış olmak'}]}
        kisa = {'key': 'k1', 'id': 'x1', 'puan_turleri': ['P3']}
        self.assertEqual(pst.sartlar(kisa), {})
        pst.ham_kaydet([ham])
        self.assertEqual(pst.sartlar(kisa), {'P3': 65})
        self.assertEqual(pst.en_az(kisa), 65)

    def test_kaynak_kimligiyle_de_bulunur(self):
        pst.ham_kaydet([{'id': 'a', 'kaynak_kimlikleri': ['b'], 'ozet': 'KPSS P94 puan türünden en az 60 puan'}])
        self.assertEqual(pst.sartlar({'key': 'k', 'id': 'b'}), {'P94': 60})

    def test_id_olmayan_kisa_kayit_sayfa_anahtariyla_bulunur(self):
        pst.ham_kaydet([{'id': 'sbb-x', 'link': 'https://ornek/?i=abc', 'ozet': 'KPSS P3 puan türünden en az 75 puan'}], lambda i: 'abc')
        self.assertEqual(pst.sartlar({'key': 'abc'}), {'P3': 75})

    def test_metni_olan_kayit_kendi_metnini_kullanir(self):
        pst.ham_kaydet([{'id': 'a', 'ozet': 'KPSS P3 puan türünden en az 80 puan'}])
        self.assertEqual(pst.sartlar({'id': 'a', 'ozet': 'KPSS P3 puan türünden en az 70 puan'}), {'P3': 70})


if __name__ == '__main__':
    unittest.main()
