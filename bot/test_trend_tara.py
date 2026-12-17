import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import trend_tara as t

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2099, 3, 10, 15, 30, tzinfo=TR)
ACIK = [
    {'id': 'ogm', 'kurum': 'ORMAN GENEL MÜDÜRLÜĞÜ', 'baslik': 'ORMAN GENEL MÜDÜRLÜĞÜ - 76 KORUMA VE GÜVENLİK GÖREVLİSİ ALIMI', 'kadro': 'Toplam 76 kişi', 'kpss': 'kpss'},
    {'id': 'saglik', 'kurum': 'SAĞLIK BAKANLIĞI', 'baslik': 'SAĞLIK BAKANLIĞI - 20 MÜFETTİŞ YARDIMCISI', 'kadro': 'Toplam 20 kişi', 'kpss': 'kpss'},
    {'id': 'konya', 'kurum': 'KONYA BÜYÜKŞEHİR BELEDİYE BAŞKANLIĞI', 'baslik': 'KONYA BÜYÜKŞEHİR BELEDİYESİ - 100 İTFAİYE ERİ', 'kadro': 'Toplam 100 kişi', 'kpss': 'kpss'},
    {'id': 'karatay', 'kurum': 'Konya Karatay Belediyesi', 'baslik': 'Konya Karatay Belediyesi Zabıta Memuru Alım İlanı', 'kadro': 'Toplam 5 kişi', 'kpss': 'kpss'},
    {'id': 'tcdd', 'kurum': 'T.C.DEVLET DEMİRYOLLARI İŞLETMESİ GENEL MÜDÜRLÜĞÜ', 'baslik': 'TCDD 47 ENGELLİ İŞÇİ', 'kadro': 'Toplam 47 kişi', 'kpss': 'kpsssiz', 'ogrenim': ['ortaogretim']},
]
DONEM = [('KPSS-2098/1', 'Örnek yerleştirme', '2099-03-12', '2099-03-19')]


def gun(n):
    return (SIMDI.date() - timedelta(days=n)).isoformat()


class KonuBul(unittest.TestCase):
    def konu(self, s):
        k = t.konu_bul(s, ACIK)
        return k['konu'] if k['veri'] else None

    def test_tercih_sorgulari_ayri_konulara_gider(self):
        self.assertEqual(self.konu('kpss tercih kılavuzu yayınlandı mı'), 'tercih:kilavuz')
        self.assertEqual(self.konu('kpss tercih ücreti nasıl yatırılır'), 'tercih:ucret')
        self.assertEqual(self.konu('KPSS tercihleri ne zaman'), 'tercih:zaman')
        self.assertEqual(self.konu('kpss tercih sonuçları'), 'tercih:sonuc')

    def test_verisi_olmayan_konular_elenir(self):
        for s in ('kpss coğrafya genel tekrar', 'kpss puan hesaplama', 'kpss tercih kılavuzu 2024', 'mit personel alımı',
                  'konya büyükşehir belediye personel alımı sonuçları', 'hava durumu'):
            self.assertIsNone(self.konu(s), s)

    def test_kurum_ancak_ayirt_edici_adi_ve_turuyle_eslesir(self):
        self.assertEqual(self.konu('konya büyükşehir belediye personel alımı'), 'kurum:konya belediye')
        self.assertEqual(self.konu('ogm personel alımı'), 'kurum:orman')
        self.assertEqual(self.konu('tcdd işçi alımı'), 'kurum:devlet demiryolları')
        self.assertIsNone(self.konu('konya teknik üniversitesi personel alımı'))
        self.assertIsNone(self.konu('sağlık personeli alımı'))

    def test_baslikta_yazan_sayi_ilanda_yoksa_haber_baska_ilanindir(self):
        self.assertIsNone(self.konu('Sağlık Bakanlığı 38 000 Personel Alımı Kadro Dağılımı Belli Oldu !'))
        self.assertIsNone(self.konu('Sağlık Bakanlığı 38 bin personel alımı'))
        self.assertEqual(self.konu('Sağlık Bakanlığı 20 personel alımı 2099'), 'kurum:sağlık bakanlığı')
        self.assertEqual(self.konu('OGM 76 Güvenlik Görevlisi Alıyor! KPSS 70'), 'kurum:orman')


class Hareket(unittest.TestCase):
    def test_gecmis_dolmadan_yeni_denmez(self):
        kayit = {'ilk': gun(0), 'sira': {gun(0): 1}}
        self.assertIsNone(t.hareket(kayit, [gun(1), gun(0)], SIMDI))
        self.assertEqual(t.hareket(kayit, [gun(3), gun(2), gun(1), gun(0)], SIMDI), 'yeni')

    def test_yukselme_ortancaya_gore(self):
        gunler = [gun(4), gun(3), gun(2), gun(0)]
        kayit = {'ilk': gun(4), 'sira': {gun(4): 8, gun(3): 7, gun(2): 8, gun(0): 2}}
        self.assertEqual(t.hareket(kayit, gunler, SIMDI), 'yukseldi')
        kayit['sira'][gun(0)] = 6
        self.assertIsNone(t.hareket(kayit, gunler, SIMDI))

    def test_gecmis_gunun_iyisini_tutar_eskiyi_siler(self):
        s = {'eski': {'ilk': gun(60), 'sira': {gun(60): 1}}, 'kpss': {'ilk': gun(0), 'sira': {gun(0): 2}}}
        t.gecmise_isle(s, {'kpss': 5}, SIMDI)
        self.assertEqual(s, {'kpss': {'ilk': gun(0), 'sira': {gun(0): 2}}})


class Takvim(unittest.TestCase):
    def test_tercih_yalniz_donem_yakininda(self):
        self.assertTrue(t.takvim_isareti('tercih:ucret', SIMDI, DONEM))
        self.assertIsNone(t.takvim_isareti('tercih:ucret', SIMDI - timedelta(days=30), DONEM))
        self.assertIsNone(t.takvim_isareti('tercih:sonuc', SIMDI, DONEM))
        self.assertTrue(t.takvim_isareti('tercih:sonuc', SIMDI + timedelta(days=12), DONEM))
        self.assertIsNone(t.takvim_isareti('tercih:ucret', SIMDI + timedelta(days=12), DONEM))
        self.assertIsNone(t.takvim_isareti('kurum:orman', SIMDI, DONEM))


class Secim(unittest.TestCase):
    def degerlendir(self, olcum, **k):
        s = t.gecmise_isle({}, olcum, SIMDI)
        a = dict(trendler=[], rakip={}, secilen=[], gecmis=[], donemler=[])
        a.update(k)
        return t.degerlendir(s, [gun(0)], olcum, a['trendler'], a['rakip'], ACIK, a['secilen'], a['gecmis'], a['donemler'], SIMDI)

    def test_artis_isareti_yoksa_konu_secilmez(self):
        adaylar = self.degerlendir({'ogm personel alımı': 1})
        self.assertFalse(adaylar[0]['uygun'])
        self.assertEqual(t.sec(adaylar, [], SIMDI), (None, None))

    def test_rakip_isareti_iki_ayri_kanal_ister(self):
        tek = {'kurum:orman': [{'kanal': 'A'}, {'kanal': 'A'}]}
        iki = {'kurum:orman': [{'kanal': 'A'}, {'kanal': 'B'}]}
        self.assertFalse(self.degerlendir({'ogm personel alımı': 1}, rakip=tek)[0]['uygun'])
        self.assertTrue(self.degerlendir({'ogm personel alımı': 1}, rakip=iki)[0]['uygun'])

    def test_son_yedi_gunde_islenen_konu_ve_tek_ilan_tekrar_secilmez(self):
        iki = {'kurum:orman': [{'kanal': 'A'}, {'kanal': 'B'}]}
        once = {'konu': 'kurum:orman', 'zaman': (SIMDI - timedelta(days=3)).isoformat()}
        self.assertFalse(self.degerlendir({'ogm personel alımı': 1}, rakip=iki, secilen=[once])[0]['uygun'])
        paylasim = {'zaman': (SIMDI - timedelta(days=2)).isoformat(), 'ilanlar': ['ogm']}
        self.assertFalse(self.degerlendir({'ogm personel alımı': 1}, rakip=iki, gecmis=[paylasim])[0]['uygun'])
        paylasim['zaman'] = (SIMDI - timedelta(days=9)).isoformat()
        self.assertTrue(self.degerlendir({'ogm personel alımı': 1}, rakip=iki, gecmis=[paylasim])[0]['uygun'])

    def test_gunde_en_cok_bir_konu(self):
        adaylar = self.degerlendir({'kpss tercih kılavuzu': 1}, donemler=DONEM)
        self.assertEqual(t.sec(adaylar, [], SIMDI)[0]['konu'], 'tercih:kilavuz')
        self.assertEqual(t.sec(adaylar, [{'konu': 'x', 'zaman': SIMDI.replace(hour=8).isoformat()}], SIMDI), (None, None))

    def test_sayfasi_olmayan_konu_atlanir(self):
        adaylar = self.degerlendir({'kpss tercih ücreti': 1, 'kpss tercih robotu': 2}, donemler=DONEM)
        self.assertEqual([a['konu'] for a in adaylar], ['tercih:ucret', 'tercih:robot'])
        secim, istek = t.sec(adaylar, [], SIMDI, lambda a: {'i': 1} if a['konu'] == 'tercih:robot' else None)
        self.assertEqual((secim['konu'], istek), ('tercih:robot', {'i': 1}))
        self.assertEqual(t.sec(adaylar, [], SIMDI, lambda a: None), (None, None))


class Calistir(unittest.TestCase):
    def setUp(self):
        k = tempfile.TemporaryDirectory()
        self.addCleanup(k.cleanup)
        self.rakip = Path(k.name) / 'rakipler.json'
        self.rakip.write_text(json.dumps({'hesaplar': [{'ad': 'A', 'kaynak': 'UC1'}, {'ad': 'B', 'kaynak': 'UC2'}]}), encoding='utf-8')

    def indir(self, url, zaman_asimi=15):
        if 'feeds/videos.xml' in url:
            if url.endswith('UC2'):
                raise OSError('kapalı')
            return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>OGM 76 güvenlik görevlisi alımı</title>'
                    f'<published>{SIMDI.isoformat()}</published><link href="https://youtube.com/x"/></entry></feed>').encode()
        return json.dumps(['q', ['kpss tercih ücreti', 'OGM personel alımı']]).encode()

    def calistir(self, **k):
        return t.calistir({'taramalar': [], 'sorgular': {}, 'secilen': []}, ACIK, [], DONEM, SIMDI, indir=k.pop('indir', self.indir),
                          trend_oku=lambda: [], rakip_yolu=self.rakip, bekle=0, **k)

    def test_secim_ancak_istenince_gecmise_yazilir(self):
        durum, secim, _ = self.calistir()
        self.assertEqual(secim['konu'], 'tercih:ucret')
        self.assertEqual((durum['secilen'], durum['son']['okunamayan']), ([], 1))
        durum, _, istek = self.calistir(kaydet=True, istek=lambda a: {'konu': a['konu']})
        self.assertEqual(istek, {'konu': 'tercih:ucret'})
        self.assertEqual(durum['secilen'][0]['konu'], 'tercih:ucret')
        self.assertIn('KPSS tercih ücreti', t.ozet(durum))
        json.dumps(durum, ensure_ascii=False)

    def test_hic_oneri_okunamazsa_tarama_gecersiz(self):
        def kapali(url, zaman_asimi=15):
            raise OSError('kapalı')
        with self.assertRaises(SystemExit):
            self.calistir(indir=kapali)

    def test_bozuk_durum_dosyasi_sessizce_sifirlanmaz(self):
        yol = self.rakip.parent / 'trend.json'
        self.assertEqual(t.durum_oku(yol)['secilen'], [])
        yol.write_text('{bozuk', encoding='utf-8')
        with self.assertRaises(ValueError):
            t.durum_oku(yol)


if __name__ == '__main__':
    unittest.main()
