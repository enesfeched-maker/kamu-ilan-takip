"""10 Aralık 2026 ilan denetiminde sitede iki-üç kez görünen ilanlar, akademik ilan ve yayın penceresi son tarihi."""
import unittest

import kopya
import liste_verisi
from siniflandir import akademik_ilan

KK = 'https://kariyerkapisi.gov.tr/IlanDetay?i='
SBB = {'link': 'https://kamuilan.sbb.gov.tr/', 'kaynak': 'SBB Kamu İlan', 'kaynak_turu': 'sbb'}


def kk(guid, **alan):
    return dict({'id': KK + guid, 'link': KK + guid, 'ilan_turu': 'Sözleşmeli Personel İlanları'}, **alan)


def sbb(kimlik, **alan):
    return dict(SBB, id=kimlik, **alan)


def iskur(kimlik, **alan):
    return dict({'id': kimlik, 'link': f'https://www.iskur.gov.tr/medya/x/{kimlik}.pdf', 'kaynak': 'İŞKUR', 'kaynak_turu': 'iskur'}, **alan)


TUBA_SBB = sbb('sbb-408d0d4e8f68329f245717f2', kurum='TÜRKİYE BİLİMLER AKADEMİSİ (TÜBA)', baslik='TÜRKİYE BİLİMLER AKADEMİSİ (TÜBA) - 5 SüREKLİ İŞÇİ ALACAK',
               kadro='5 SüREKLİ İŞÇİ ALACAK', son_tarih='2026-12-14', ilk_gorulme='2026-12-02T14:45:11+03:00')
TUBA_KK = kk('8dbcb0dd-73ab-4367-9f0c-52780d781b6d', kurum='TÜRKİYE BİLİMLER AKADEMİSİ BAŞKANLIĞI (TÜBA)',
             baslik='TÜRKİYE BİLİMLER AKADEMİSİ BAŞKANLIĞI (TÜBA) - 2026 YILI TÜBA UZMANI ALIM İLANI', kadro='5 TÜBA Uzmanı',
             son_tarih='2026-12-14', yer='ANKARA • İSTANBUL', ilk_gorulme='2026-12-04T10:07:03+03:00')
TCDD_SBB = sbb('sbb-bff217f2e0411166d3d06195', kurum='T.C.DEVLET DEMİRYOLLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ', kadro='3 MÜFETTİŞ YARDIMCISI ALACAK',
               baslik='T.C.DEVLET DEMİRYOLLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ - 3 MÜFETTİŞ YARDIMCISI ALACAK', son_tarih='2027-01-08',
               ilk_gorulme='2026-12-08T15:06:55+03:00')
TCDD_KK = kk('1db8aa27-5562-4aba-9392-d02382e84c8f', kurum='TÜRKİYE CUMHURİYETİ DEVLET DEMİRYOLLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ',
             baslik='TÜRKİYE CUMHURİYETİ DEVLET DEMİRYOLLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ - 3 KİŞİLİK MÜFETTİŞ YARDIMCISI ALIMI',
             kadro='', son_tarih='2027-01-08', ilk_gorulme='2026-12-08T14:36:44+03:00')
TCDD_ISKUR = iskur('iskur-26a99415af5dc2074036f1b9', kurum='Türkiye Cumhuriyeti Devlet Demiryolları Genel Müdürlüğü', yer='Ankara',
                   baslik='TCDD İşletmesi Genel Müdürlüğü Müfettiş Yardımcılığı Sınav İlanı', son_tarih='2027-01-08',
                   ilk_gorulme='2026-12-08T10:06:50+03:00')
ISKI_ISKUR = iskur('iskur-61c6334ab87620adf8a2b1ed', kurum='İSKİ Genel Müdürlüğü', yer='İstanbul', kadro='5 Müfettiş Yardımcısı',
                   baslik='İstanbul Büyükşehir Belediyesi İSKİ Genel Müdürlüğü Müfettiş Yardımcısı Sınav İlanı', son_tarih='2026-12-28',
                   ilk_gorulme='2026-11-30T09:38:14+03:00')
ISKI_SBB = sbb('sbb-b843bed4bfeaf1faf4fac3cf', kurum='İSTANBUL SU VE KANALİZASYON İDARESİ GENEL MÜDÜRLÜĞÜ', kadro='5 MÜFETTİŞ YARDIMCISI ALACAK',
               baslik='İSTANBUL SU VE KANALİZASYON İDARESİ GENEL MÜDÜRLÜĞÜ - 5 MÜFETTİŞ YARDIMCISI ALACAK', son_tarih='2026-12-28',
               ilk_gorulme='2026-12-02T14:45:11+03:00')
DKMP_SBB = sbb('sbb-0d752c4ea10bba8264ce7133', kurum='DOĞA KORUMA VE MİLLİ PARKLAR GENEL MÜDÜRLÜĞÜ', kadro='Toplam 406 kişi — 166 Destek Personeli • 240 Mühendis',
               baslik='DOĞA KORUMA VE MİLLİ PARKLAR GENEL MÜDÜRLÜĞÜ - 406 SÖZLEŞMELİ PERSONEL ALACAK', son_tarih='2026-12-13',
               ilk_gorulme='2026-12-04T01:38:57+03:00')
DKMP_KK = kk('5f3773b0-4c3d-403d-9194-f5878d185959', kurum='TARIM VE ORMAN BAKANLIĞI',
             baslik='TARIM VE ORMAN BAKANLIĞI - DOĞA KORUMA VE MİLLİ PARKLAR GENEL MÜDÜRLÜĞÜ- SÖZLEŞMELİ PERSONEL ALIMI İLANI',
             kadro='Toplam 406 kişi — 10 AVUKAT • 166 DESTEK PERSONELİ • 230 MÜHENDİS', son_tarih='2026-12-13', yer='ANKARA • ADANA',
             ilk_gorulme='2026-12-04T10:07:03+03:00')


class IlanDenetimi10AralikTests(unittest.TestCase):
    def test_sbb_genel_unvanli_kayit_ile_kk_tek_ilani_birlesir(self):
        self.assertEqual(kopya.kopya_bul([dict(TUBA_SBB), dict(TUBA_KK)])['kopya_of'], {TUBA_KK['id']: TUBA_SBB['id']})

    def test_ayni_gun_ayni_kurumun_iki_kk_ilani_varsa_birlesmez(self):
        ikinci = kk('22222222-2222-4222-8222-222222222222', kurum=TUBA_KK['kurum'], baslik=TUBA_KK['baslik'] + ' (2)',
                    kadro='2 Destek Personeli', son_tarih='2026-12-14', ilk_gorulme='2026-12-04T10:07:03+03:00')
        self.assertNotIn(TUBA_KK['id'], kopya.kopya_bul([dict(TUBA_SBB), dict(TUBA_KK), ikinci])['kopya_of'])

    def test_farkli_son_tarih_birlesmez(self):
        self.assertEqual(kopya.kopya_bul([dict(TUBA_SBB), dict(TUBA_KK, son_tarih='2026-12-21')])['kopya_of'], {})

    def test_tc_kisaltmasi_ve_tcdd_basligi_ayni_kurum(self):
        sonuc = kopya.kopya_bul([dict(TCDD_SBB), dict(TCDD_KK), dict(TCDD_ISKUR)])['kopya_of']
        self.assertEqual(sonuc, {TCDD_KK['id']: TCDD_SBB['id'], TCDD_ISKUR['id']: TCDD_SBB['id']})

    def test_iski_kisaltmasi(self):
        self.assertEqual(kopya.kopya_bul([dict(ISKI_ISKUR), dict(ISKI_SBB)])['kopya_of'], {ISKI_ISKUR['id']: ISKI_SBB['id']})

    def test_kk_kurum_alaninda_bakanlik_birim_basliktaysa_birlesir(self):
        self.assertEqual(kopya.kopya_bul([dict(DKMP_SBB), dict(DKMP_KK)])['kopya_of'], {DKMP_KK['id']: DKMP_SBB['id']})
        farkli_toplam = dict(DKMP_KK, kadro='Toplam 400 kişi — 10 AVUKAT • 390 DESTEK PERSONELİ')
        self.assertEqual(kopya.kopya_bul([dict(DKMP_SBB), farkli_toplam])['kopya_of'], {})

    def test_kurum_sade_tc_oneki(self):
        self.assertEqual(kopya.kurum_sade('t c devlet demiryollari isletmesi genel mudurlugu'),
                         'devlet demiryollari isletmesi genel mudurlugu')
        self.assertEqual(kopya.kurum_sade('tcdd isletmesi genel mudurlugu'), 'tcdd isletmesi genel mudurlugu')

    def test_arastirma_gorevlisi_sart_metninden_akademik(self):
        ilan = sbb('sbb-38ba6d0fc492ba2afd12a03e', kurum='BURSA TEKNİK ÜNİVERSİTESİ', baslik='BURSA TEKNİK ÜNİVERSİTESİ - 3 ALACAK', kadro='3 ALACAK',
                   sartlar=[{'kadro': 'Belgede belirtilen koşullar',
                             'metin': '1- Araştırma Görevlisi kadrolarına başvuracak adayların Öğretim Üyesi Dışındaki Öğretim '
                                      'Elemanı Kadrolarına Yapılacak Atamalarda …'}])
        self.assertTrue(akademik_ilan(ilan))
        self.assertFalse(akademik_ilan(dict(ilan, sartlar=[{'kadro': 'Memur', 'metin': 'Lisans mezunu olmak.'}])))

    def test_yayin_penceresi_son_tarih_degildir(self):
        ilan = kk('202535e6-f485-414e-a477-7bd164896437', son_tarih='2028-12-08', son_zaman='2028-12-08T10:00:00+03:00',
                  ilk_gorulme='2026-12-08T10:06:50+03:00')
        yeni = liste_verisi.yayin_penceresi_ayikla(ilan)
        self.assertIsNone(yeni['son_tarih'])
        self.assertIsNone(yeni['son_zaman'])
        self.assertEqual(ilan['son_tarih'], '2028-12-08')   # kayıt değişmez
        olagan = dict(ilan, son_tarih='2027-02-03')
        self.assertIs(liste_verisi.yayin_penceresi_ayikla(olagan), olagan)


if __name__ == '__main__':
    unittest.main()
