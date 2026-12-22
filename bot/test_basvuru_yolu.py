import unittest
from datetime import datetime, timedelta, timezone

import ilan_bakis
import ilan_rehber
import kurum_sayfasi as ks
import site_uret as su
from basvuru_yolu import basvuru_yolu

TR = timezone(timedelta(hours=3))
KK = 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111'
SBB = 'https://kamuilan.sbb.gov.tr/ilan/1'


def yol(ozet, link=SBB, **alan):
    y = basvuru_yolu(dict({'ozet': ozet, 'link': link}, **alan))
    return y and (y['yazi'], y['url'])


class BasvuruYolu(unittest.TestCase):
    def test_acik_yazilan_yollar(self):
        self.assertEqual(yol("Tercihler 24 Aralık saat 23.59'a kadar ÖSYM'den yapılır."), ("ÖSYM'den tercih yap", 'https://ais.osym.gov.tr/'))
        self.assertEqual(yol("Ön başvuru 13 Ocak'ta, nihai başvuru 3 Şubat'ta ÖSYM'den yapılır."), ("ÖSYM'den başvur", 'https://ais.osym.gov.tr/'))
        self.assertEqual(yol("Başvurular Kariyer Kapısı'ndan yapılır.", KK), ("Kariyer Kapısı'ndan başvur", KK))
        self.assertEqual(yol("Başvurular Kariyer Kapısı'ndan yapılır."), ("Kariyer Kapısı'ndan başvur", 'https://kariyerkapisi.gov.tr/isealim'))
        self.assertEqual(yol('Başvurular İŞKUR üzerinden yapılır.'), ("İŞKUR'dan başvur", 'https://esube.iskur.gov.tr/'))
        self.assertEqual(yol("Başvuru personeltemin.msb.gov.tr'den yapılır."), ('Başvuru sitesine git', 'https://personeltemin.msb.gov.tr'))
        self.assertEqual(yol('Başvurular e-Devlet üzerinden yapılır.', basvuru_notu='Adres: turkiye.gov.tr/svk-is-basvurusu'),
                         ("e-Devlet'ten başvur", 'https://turkiye.gov.tr/svk-is-basvurusu'))

    def test_belirsizse_tahmin_yok(self):
        self.assertIsNone(yol('Son başvuru 29 Aralık 2026.'))
        self.assertIsNone(yol('Başvurular elektronik ortamda yapılır. Belgeler şahsen teslim edilir.'))
        self.assertIsNone(yol('Şahsen veya posta yoluyla yapılan başvurular kabul edilmeyecektir.'))
        self.assertIsNone(yol("Sonuçlar Kariyer Kapısı'ndan duyurulur."))
        self.assertIsNone(yol("Başvurular ornek.com'dan yapılır."))   # resmî olmayan adrese düğme verilmez

    def test_elden_basvuru(self):
        y = basvuru_yolu({'ozet': 'Başvurular 6–8 Ocak 2027’de e-posta veya şahsen yapılır.', 'link': SBB})
        self.assertEqual((y['tur'], y['url'], y['yer']), ('elden', None, 'Şahsen veya e-posta'))

    def sayfa(self, ozet, simdi, **alan):
        item = dict({'id': KK, 'link': KK, 'baslik': 'A Bakanlığı 5 Memur Alımı', 'kurum': 'A Bakanlığı', 'kadro': '5 Memur', 'son_tarih': '2099-02-10', 'ozet': ozet}, **alan)
        return su.detail_page(item, simdi=simdi)[1].split('<div class="d-cta">')[1].split('</div>')[0]

    def test_dugme(self):
        simdi = datetime(2099, 2, 1, tzinfo=TR)
        d = self.sayfa("Tercihler ÖSYM'den yapılır.", simdi)
        self.assertLess(d.index('https://ais.osym.gov.tr/'), d.index('IlanDetay'))   # önce yapılacak iş, sonra resmî ilan
        self.assertEqual(d.count('btn-ana'), 1)
        self.assertIn('data-a-x="basvur"', d)
        kk = self.sayfa("Başvurular Kariyer Kapısı'ndan yapılır.", simdi)
        self.assertEqual(kk.count('data-a="resmi_ilan"'), 1)   # ilan ve başvuru aynı adres: tek düğme
        for kapali in (self.sayfa("Tercihler ÖSYM'den yapılır.", simdi, baslangic_zaman='2099-02-05T09:00:00+03:00'),   # başvuru başlamadı
                       self.sayfa("Tercihler ÖSYM'den yapılır.", datetime(2099, 3, 1, tzinfo=TR)),
                       self.sayfa('Başvurular belediyeye şahsen yapılır.', simdi, link=SBB, id='sbb-' + 'a' * 24)):
            self.assertNotIn('osym', kapali)
            self.assertNotIn('Başvur', kapali)
            self.assertIn('Resmî ilanı aç ↗', kapali)

    def test_basvuru_yeri_ve_soru(self):
        item = {'ozet': "Tercihler ÖSYM'den yapılır.", 'link': SBB, 'kadro': '5 Memur'}
        self.assertIn(('Başvuru yeri', 'ÖSYM (ais.osym.gov.tr)'), ilan_bakis.bilgiler(item))
        cevap = dict(ilan_rehber.sorular(item, 'A Alımı', 5))['A Alımı başvurusu nereden yapılır?']
        self.assertEqual(cevap, 'ÖSYM (ais.osym.gov.tr) üzerinden.')


class Yazim(unittest.TestCase):
    def test_kisaltma_ve_roma(self):
        for ham, dogru in (('ÖSYM MERKEZİ YERLEŞTİRME', 'ÖSYM Merkezi Yerleştirme'), ('GÖREVLİSİ (IV. GRUP)', 'Görevlisi (IV. Grup)'), ('UZMAN II. GRUP SBF/İİBF', 'Uzman II. Grup SBF/İİBF'),
                           ('T.C. SAĞLIK BAKANLIĞI', 'T.C. Sağlık Bakanlığı'), ('IĞDIR ILICA', 'Iğdır Ilıca')):
            self.assertEqual(su._duzgun(ham), dogru)
        self.assertEqual(ks.kurum_adi('KADIKÖY (İSTANBUL) BELEDİYE BAŞKANLIĞI'), 'Kadıköy (İstanbul) Belediye Başkanlığı')
        self.assertEqual(ks.kurum_adi('T.C.DEVLET DEMİRYOLLARI'), 'T.C. Devlet Demiryolları')

    def test_numarali_kadro_tek_yazilir(self):
        self.assertEqual(ks.kisa_manset(['Alan Uzmanı 1', 'Alan Uzmanı 4', 'Alan Uzmanı 2', 'Alan Uzmanı 3']), ('Alan Uzmanı', 4))
        self.assertEqual(ks.kisa_manset(['Uzman 1', 'Şoför']), ('Uzman 1, Şoför', 2))

    def test_arama_basligi(self):
        b = su._ilan_basligi
        self.assertEqual(b('Kültür ve Turizm Bakanlığı', 'Kültür ve Turizm Uzman Yardımcısı', ' 2026').count('Kültür'), 1)
        self.assertIn('Rekabet Uzman Yardımcısı', b('Rekabet Kurumu', '55 Rekabet Uzman Yardımcısı', ' 2026'))
        self.assertEqual(b('Munzur Üniversitesi Rektörlüğü', 'Destek Personeli — Erkek', ' 2026'), 'Munzur Üniversitesi Destek Personeli (Erkek) Alımı 2026')
        self.assertIn('Sağlık Memuru', b('Sağlık Bakanlığı', 'Sağlık Memuru (Toplum Sağlığı Merkezi ve Aile Hekimliği)', ' 2026'))   # 'Sağlık' ünvanın parçası
        self.assertEqual(b('Kadıköy Belediyesi', 'Zabıta Memuru (Erkek (Lisans), Kadın (Lisans), Erkek (Önlisans))', ' 2027'), 'Kadıköy Belediyesi Zabıta Memuru Alımı 2027')
        self.assertNotIn('—', b('Zeytinburnu Belediye Başkanlığı', 'Zabıta Memuru — Erkek, Zabıta Memuru — Kadın, Zabıta Memuru', ' 2027'))
        self.assertIn('1.sınıf Uzman', b('İstanbul Kalkınma Ajansı', '1.sınıf Uzman', ' 2026'))   # sayıyla bitişik ünvan
        uzun = b('Konya Büyükşehir Belediye Başkanlığı', 'İtfaiye Eri (İtfaiyecilik, Sivil Savunma ve İtfaiyecilik), İtfaiye Eri (Lise)', ' 2026')
        self.assertEqual(uzun.count('('), uzun.count(')'))


if __name__ == '__main__':
    unittest.main()
