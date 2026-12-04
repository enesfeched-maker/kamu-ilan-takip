"""Denetim M3/M7/M9/M12/L1/L2 ve iptal duyurusu metni."""
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

import basvuru_penceresi as bp
import belge_alanlari as ba
import ilan_bot
import kopya
import kurum_sayfasi as ks
import liste_verisi as lv
import site_uret
from site_uret import TR

SIMDI = datetime(2026, 10, 5, 19, 0, tzinfo=TR)
GELIR = ('- Sınava ön başvurular 20-22 Ekim 2026 tarihleri arasında, nihai başvurular ise 30 Ekim - 3 Kasım 2026 tarihleri arasında '
         'alınacaktır. 30 Ekim - 3 Kasım 2026 tarihleri arasında ÖSYM’ye başvurusunu yapamayan adaylar için Geç Başvuru Günü 6 Kasım 2026 tarihi olarak belirlenmiştir.')
TTK4 = ('Türkiye Taşkömürü Kurumu işçi alımı. Yönetmelik hükümlerine göre, Bartın İş Kurumu aracılığı ile toplam 4 işçi alımı yapılacaktır. '
        'Talebimize istinaden Bartın İş Kurumunca 05.10.2026 - 09.10.2026 tarihleri arasında 5 günlük ilana çıkılacaktır. ' + 'Açıklama. ' * 10 +
        '-Bartın ilinde ikamet ediyor olmak, -Ortaöğretim mezunu olmak.')
TTK57 = TTK4.replace('Bartın', 'Zonguldak').replace('toplam 4', 'toplam 57')


class TtkIlTests(unittest.TestCase):
    def test_bartin_ve_zonguldak(self):
        self.assertEqual(ba.alanlar([TTK4], {'kadro': '4 SÜREKLİ İŞÇİ ALACAK', 'ilan_turu': 'İşçi'})['yer'], 'Bartın')
        self.assertEqual(ba.alanlar([TTK57], {'kadro': '57 SÜREKLİ İŞÇİ ALACAK', 'ilan_turu': 'İşçi'})['yer'], 'Zonguldak')

    def test_kayit_ili_belgeden(self):
        i = {'id': 'sbb-' + 'a' * 24, 'kaynak_turu': 'sbb', 'baslik': 'TÜRKİYE TAŞKÖMÜRÜ KURUMU GENEL MÜDÜRLÜĞÜ - 4 SÜREKLİ İŞÇİ ALACAK',
             'kurum': 'TÜRKİYE TAŞKÖMÜRÜ KURUMU GENEL MÜDÜRLÜĞÜ', 'kadro': '4 SÜREKLİ İŞÇİ ALACAK', 'ilan_turu': 'İşçi', 'link': 'https://kamuilan.sbb.gov.tr/',
             'son_tarih': '2099-10-09', 'belge_sha256': 'f' * 64, 'sbb_detay_surumu': 5}
        lv._BELGE_ONBELLEK.clear()
        with patch('sbb_detay.belge_sayfalari', return_value=[TTK4]):
            k = lv.kayit(lv.tamamla(i), None, {}, SIMDI)
        self.assertEqual(k['il'], 'Bartın')


class GrupSaatTests(unittest.TestCase):
    def test_saat_ikizden_gelir(self):
        p = {'key': 'a', 'son_tarih': '2026-10-06', 'ogrenim': [], 'puan_turleri': [], 'iller': []}
        i = {'key': 'b', 'son_tarih': '2026-10-06', 'son_zaman': '2026-10-06T17:00:00+03:00', 'baslangic_zaman': '2026-10-01T00:00:00+03:00',
             'ogrenim': [], 'puan_turleri': [], 'iller': []}
        lv.grup_birlestir(p, [i])
        self.assertEqual((p['son_zaman'], p['baslangic_zaman']), (i['son_zaman'], i['baslangic_zaman']))

    def test_farkli_gunun_saati_alinmaz_ve_mevcut_korunur(self):
        p = {'key': 'a', 'son_tarih': '2026-10-06', 'son_zaman': '2026-10-06T12:00:00+03:00', 'ogrenim': [], 'puan_turleri': [], 'iller': []}
        i = {'key': 'b', 'son_tarih': '2026-10-07', 'son_zaman': '2026-10-07T17:00:00+03:00', 'ogrenim': [], 'puan_turleri': [], 'iller': []}
        lv.grup_birlestir(p, [i])
        self.assertEqual(p['son_zaman'], '2026-10-06T12:00:00+03:00')
        q = {'key': 'c', 'son_tarih': '2026-10-06', 'ogrenim': [], 'puan_turleri': [], 'iller': []}
        lv.grup_birlestir(q, [i])
        self.assertNotIn('son_zaman', q)


class AsamaliBasvuruTests(unittest.TestCase):
    def test_nihai_bitis_kazanir(self):
        p = bp.pencere(GELIR, date(2026, 10, 1))
        self.assertEqual((p['baslangic'], p['bitis']), (date(2026, 10, 20), date(2026, 11, 3)))
        row = {'kaynak_turu': 'sbb', 'son_tarih': '2026-10-22', 'basvuru_notu': GELIR}
        yeni = bp.uygula(row, [GELIR], date(2026, 10, 1))
        self.assertEqual(yeni['son_tarih'], '2026-11-03')
        self.assertEqual(bp.asama_yazisi(yeni['basvuru_asamalari']), 'Ön başvuru 20–22 Ekim · Nihai başvuru 30 Ekim–3 Kasım')

    def test_tek_asama_degismez(self):
        self.assertNotIn('basvuru_asamalari', bp.uygula({'son_tarih': '2026-10-05'}, ['başvurular, 01/10/2026 – 05/10/2026 tarihleri arasında'], date(2026, 10, 1)))

    def test_detay_sayfasi_satiri_ve_kopya(self):
        i = {'id': 'sbb-' + 'a' * 24, 'kaynak_turu': 'sbb', 'baslik': 'GELİR İDARESİ BAŞKANLIĞI - 860 GELİR UZMAN YARDIMCISI ALACAK',
             'kurum': 'GELİR İDARESİ BAŞKANLIĞI', 'kadro': '860 GELİR UZMAN YARDIMCISI ALACAK', 'link': 'https://kamuilan.sbb.gov.tr/',
             'son_tarih': '2026-10-22', 'donem': '( 20 Ekim - 22 Ekim)', 'basvuru_notu': GELIR, 'ilk_gorulme': '2026-10-01T10:00:00+03:00'}
        t = lv.tamamla(i)
        self.assertEqual(t['son_tarih'], '2026-11-03')
        html = site_uret.detail_page(t, simdi=SIMDI)[1]
        self.assertIn('Ön başvuru 20–22 Ekim · Nihai başvuru 30 Ekim–3 Kasım', html)
        iskur = {'id': 'iskur-' + 'b' * 24, 'kaynak_turu': 'iskur', 'baslik': 'Gelir İdaresi Başkanlığı Gelir Uzman Yardımcısı Alım İlanı',
                 'kurum': 'Gelir İdaresi Başkanlığı', 'kadro': '860 GELİR UZMAN YARDIMCISI', 'son_tarih': '2026-10-23', 'yer': 'Ankara',
                 'link': 'https://www.iskur.gov.tr/medya/x/g.pdf', 'kaynaklar': [{'ad': 'İŞKUR', 'link': 'https://www.iskur.gov.tr/medya/x/g.pdf'}],
                 'ilk_gorulme': '2026-10-01T10:00:00+03:00', 'ilan_turu': 'Uzman'}
        self.assertTrue(kopya._asamada(t, iskur))
        self.assertEqual(len(kopya.kopya_bul([t, iskur])['kopya_of']), 1)

    def test_kk_kadro_ayrintisi_ve_kanal_metni(self):
        import resmi_detay
        rol = {'ilanBaslik': 'Destek Personeli / Edirne', 'kontenjanList': [{'il': 'EDİRNE', 'kontenjan': 5}],
               'ilanMetni': '11.Grup<br>Unvanı : Destek Personeli (Temizlik Görevlisi)<br>Kadro Adedi : 5<br>Görev İli : Edirne<br>'
                            'Öğrenim Grubu: Lise<br>Sınav Usulü : Uygulamalı Sınav + Sözlü Sınav<br>Özel Şartları :<br>'
                            '1- Son başvuru tarihi itibarıyla 40 yaşını doldurmamış olmak.<br>2- En az ortaöğretim (lise) ve dengi okul<br>mezunu olmak.'}
        a = resmi_detay.kadro_ayrintisi(rol)
        self.assertEqual((a['unvan'], a['adet'], a['iller'], a['ogrenim'], a['sinav']),
                         ('Destek Personeli (Temizlik Görevlisi)', 5, ['EDİRNE'], 'ortaogretim', 'Uygulamalı Sınav + Sözlü Sınav'))
        self.assertEqual(a['maddeler'], ['Son başvuru tarihi itibarıyla 40 yaşını doldurmamış olmak.',
                                         'En az ortaöğretim (lise) ve dengi okul mezunu olmak.'])
        ilan = {'kadro': 'Toplam 126 kişi — 1 BÜRO PERSONELİ • 25 DESTEK PERSONEL • 100 KORUMA VE GÜVENLİK GÖREVLİSİ'}
        satir = ilan_bot.kadro_ozeti(ilan).split('\n')
        self.assertEqual(satir[0], 'Toplam 126 kişi')
        self.assertTrue(satir[1].startswith('• Koruma ve Güvenlik Görevlisi — 100'))
        from siniflandir import etiketler
        e = etiketler({'kurum': 'Milli Saraylar', 'yer': 'EDİRNE • İSTANBUL', 'ozet': 'KPSS P3 lisans mezunu olmak.'})
        self.assertIn('#Edirne', e)
        self.assertIn('#İstanbul', e)

    def test_sart_maddesi_sadelesir(self):
        s = site_uret.sade_madde
        self.assertEqual(s('ÖSYM tarafından 2025 ve 2026 yılında yapılan Kamu Personeli Seçme Sınavında KPSS P3 puan türünde en az 60 '
                           '(altmış) puan almış olmak.'), '2025-2026 KPSS P3 en az 60 puan almış olmak.')
        self.assertEqual(s('10/6/2004 tarihli ve 5188 sayılı Özel Güvenlik Hizmetlerine Dair Kanun’un 10 uncu maddesinde belirtiler '
                           'şartlar ile “Özel Güvenlik Görevlileri Sağlık Şartları Yönetmeliği’nde belirtilen sağlık şartlarına sahip olmak,'),
                         'Özel Güvenlik Görevlileri Sağlık Şartları Yönetmeliği’nde belirtilen sağlık şartlarına sahip olmak.')
        self.assertEqual(s('Silahlı Güvenlik Kimlik Kartına sahip olmak. (Ancak, sözlü sınav sonucunda atanmaya hak kazananlara ilişkin '
                           'nihai liste ilan edildikten itibaren evrak ibraz süresi içerisinde belge sunulmalıdır.)'),
                         'Silahlı Güvenlik Kimlik Kartına sahip olmak.')
        self.assertEqual(s('İnşaat Mühendisliği lisans bölümünden ya da buna denkliği Yükseköğretim Kurulunca kabul edilmiş '
                           'yurtdışındaki Yükseköğretim Kurumlarından mezun olmak.'), 'İnşaat Mühendisliği lisans bölümünden mezun olmak.')
        self.assertEqual(s('Son başvuru tarihi itibarıyla 35 yaşını doldurmamış olmak.'), 'Son başvuru tarihi itibarıyla 35 yaşını doldurmamış olmak.')

    def test_kaynak_sirasi_ve_birlestirme(self):
        sbb = {'id': 'sbb-' + 'd' * 24, 'kaynak_turu': 'sbb', 'kadro': 'TAPU VE KADASTRO SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI',
               'son_tarih': '2026-10-19', 'sartlar': [{'metin': 'x'}]}
        u = 'https://kariyerkapisi.gov.tr/IlanDetay?i=12c5b0ac-cd05-4316-9d7c-39ed4d06a358'
        kk = {'id': u, 'link': u, 'kadro': 'Toplam 19 kişi — 3 YAZILIM TAKIM LİDERİ • 16 YAZILIM UZMANI', 'son_tarih': '2026-10-19',
              'son_zaman': '2026-10-19T23:59:00+03:00', 'ogrenim': ['lisans']}
        isk = {'id': 'iskur-' + 'e' * 24, 'kaynak_turu': 'iskur', 'son_tarih': '2026-10-23', 'son_zaman': '2026-10-23T17:00:00+03:00'}
        self.assertEqual(sorted([isk, kk, sbb], key=kopya._zengin), [sbb, kk, isk])
        y = kopya.birlestir([sbb, kk, isk], {'uyeler': {sbb['id']: [sbb, kk, isk]}})[0]
        self.assertEqual((y['son_tarih'], y['son_zaman'], y['ogrenim'], y['sartlar']), ('2026-10-19', '2026-10-19T23:59:00+03:00', ['lisans'], [{'metin': 'x'}]))
        self.assertTrue(y['kadro'].startswith('Toplam 19 kişi'))
        self.assertNotIn('ogrenim', sbb)   # girdi değişmez

    def test_iskur_kanal_beklemesi(self):
        an = ilan_bot.simdi()
        self.assertTrue(ilan_bot.iskur_bekliyor({'ilk_gorulme': (an - timedelta(minutes=30)).isoformat()}))
        self.assertFalse(ilan_bot.iskur_bekliyor({'ilk_gorulme': (an - timedelta(hours=3)).isoformat()}))
        self.assertFalse(ilan_bot.iskur_bekliyor({}))

    def test_elle_gizle_ve_alan_duzeltme(self):
        ilanlar = [{'id': 'a', 'son_tarih': '2026-11-02'}, {'id': 'b', 'son_tarih': '2026-11-22'}]
        with patch.object(site_uret, 'elle_kurallar', return_value=({'b'}, {'a': {'son_tarih': '2026-11-22'}})):
            self.assertEqual(site_uret.elle_uygula(ilanlar), [{'id': 'a', 'son_tarih': '2026-11-22'}])
        self.assertEqual(ilanlar[0]['son_tarih'], '2026-11-02')   # kayıt değişmez, kopya döner

    def test_iskur_kisaltma_kurumu_ve_baslangic_gunu_kopya(self):
        from ek_kaynaklar import institution
        self.assertEqual(institution('TMSF Fon Denetçi Yardımcılığı, Fon Uzman Yardımcılığı ve Fon Avukatlığı Sınav İlanı'),
                         'Tasarruf Mevduatı Sigorta Fonu Başkanlığı')
        self.assertEqual(institution('Tmsf Fon Avukatlığı Sınav İlanı'), 'Tasarruf Mevduatı Sigorta Fonu Başkanlığı')
        self.assertEqual(institution('İstanbul Kalkınma Ajansı Personel Alım İlanı'), 'İstanbul Kalkınma Ajansı')
        # İŞKUR başvurunun başladığı günü son tarih yazmış: Kariyer Kapısı 2–22 Kasım, İŞKUR '2 Kasım'.
        u = 'https://kariyerkapisi.gov.tr/IlanDetay?i=c1ab5cba-d22b-40ab-b89b-1d27431a422c'
        kk = {'id': u, 'link': u, 'baslik': 'İSTANBUL KALKINMA AJANSI - PERSONEL ALIM İLANI 5 UZMAN', 'kurum': 'İSTANBUL KALKINMA AJANSI',
              'kadro': '5 1.SINIF UZMAN', 'son_tarih': '2026-11-22', 'baslangic_zaman': '2026-11-02T01:01:00+03:00',
              'ozet': 'KPSS Puanı ile Başvuracak Uzman Personel Adayları İçin Asgari Şartlar', 'ilk_gorulme': '2026-10-12T09:54:58+03:00'}
        isk = {'id': 'iskur-' + 'c' * 24, 'kaynak_turu': 'iskur', 'baslik': 'İstanbul Kalkınma Ajansı Personel Alım İlanı',
               'kurum': 'İstanbul Kalkınma Ajansı', 'yer': 'İstanbul', 'son_tarih': '2026-11-02', 'ilan_turu': 'Kamu Personeli',
               'link': 'https://www.iskur.gov.tr/medya/x/i.pdf', 'kaynaklar': [{'ad': 'İŞKUR', 'link': 'https://www.iskur.gov.tr/medya/x/i.pdf'}],
               'ilk_gorulme': '2026-10-12T10:12:24+03:00'}
        self.assertEqual(kopya.kopya_bul([kk, isk])['kopya_of'], {isk['id']: u})
        self.assertEqual(kopya.kopya_bul([kk, dict(isk, son_tarih='2026-11-05')])['kopya_of'], {})


class BelirsizTests(unittest.TestCase):
    def kk(self, **ek):
        u = 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111'
        return {'id': u, 'link': u, 'baslik': 'BURDUR MEHMET AKİF ERSOY ÜNİVERSİTESİ - Sözleşmeli Personel', 'kurum': 'BURDUR MEHMET AKİF ERSOY ÜNİVERSİTESİ',
                'ilk_gorulme': '2026-09-22T10:00:00+03:00', 'kadro': '2 TEKNİSYEN', **ek}

    def test_eski_tarihsiz_detaysiz_belirsiz(self):
        self.assertEqual(ks.durum(self.kk(), SIMDI), ('Tarih doğrulanamadı', 'belirsiz'))

    def test_taze_ya_da_detayli_ya_da_tarihli_degil(self):
        self.assertEqual(ks.durum(self.kk(ilk_gorulme='2026-10-01T10:00:00+03:00'), SIMDI)[1], 'none')
        self.assertEqual(ks.durum(self.kk(detay_guncelleme='2026-10-05T10:00:00+03:00'), SIMDI)[1], 'none')
        self.assertEqual(ks.durum(self.kk(son_tarih='2026-10-30'), SIMDI)[1], 'ok')
        self.assertEqual(ks.durum(self.kk(kaynak_turu='csb', id='csb-123456', link='https://yerelyonetimler.csb.gov.tr/x'), SIMDI)[1], 'none')

    def test_eski_tarihsiz_csb_belirsiz(self):
        csb = dict(kaynak_turu='csb', id='csb-477163', link='https://yerelyonetimler.csb.gov.tr/x')
        yayim = (SIMDI.date() - timedelta(days=46)).isoformat()
        self.assertEqual(ks.durum(self.kk(yayim_tarihi=yayim, **csb), SIMDI)[1], 'belirsiz')
        yayim = (SIMDI.date() - timedelta(days=20)).isoformat()
        self.assertEqual(ks.durum(self.kk(yayim_tarihi=yayim, **csb), SIMDI)[1], 'none')

    def test_listede_ama_sayilmaz(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as kok:
            v = lv.liste_uret([self.kk()], {}, Path(kok), SIMDI, None, {})
        self.assertEqual(len(v['ilanlar']), 1)
        self.assertEqual(v['ilanlar'][0]['durum'], 'belirsiz')
        self.assertEqual((v['sayilar']['acik'], v['sayilar']['kadro']), (0, 0))
        self.assertIn('tarih doğrulanamadı', ks.satir_html(v['ilanlar'][0], SIMDI))


class BaslikTests(unittest.TestCase):
    def test_karisik_buyuk_harf(self):
        self.assertEqual(ilan_bot.okunakli_baslik('57 SüREKLİ İŞÇİ ALACAK'), '57 Sürekli İşçi Alacak')
        self.assertEqual(ilan_bot.okunakli_baslik('ÖĞRETMEN/MÜHENDİS ALIMI'), 'Öğretmen/Mühendis Alımı')
        self.assertEqual(ilan_bot.okunakli_baslik('BDDK UZMAN YARDIMCISI'), 'BDDK Uzman Yardımcısı')
        self.assertEqual(ilan_bot.okunakli_baslik('Sürekli İşçi alımı'), 'Sürekli İşçi alımı')

    def test_site_kisaltma_korunur(self):
        self.assertEqual(site_uret._duzgun('BDDK UZMAN YARDIMCISI'), 'BDDK Uzman Yardımcısı')
        self.assertEqual(site_uret._duzgun('57 SüREKLİ İŞÇİ ALACAK'), '57 Sürekli İşçi Alacak')
        self.assertEqual(site_uret._duzgun('ZABITA MEMURU'), 'Zabıta Memuru')

    def test_unvan_tekrari(self):
        i = {'id': 'x', 'baslik': 'Y - alım', 'kurum': 'Y', 'kadro': '2 DESTEK PERSONELİ • 3 DESTEK PERSONEL • 1 TEKNİSYEN', 'son_tarih': '2026-10-30'}
        k = lv.kayit(i, None, {}, SIMDI)
        self.assertEqual(k['unvanlar'], ['destek personeli', 'teknisyen'])


class IptalDuyurusuTests(unittest.TestCase):
    ATU = {'id': 'sbb-' + '8' * 24, 'kaynak_turu': 'sbb', 'kaynak': 'SBB Kamu İlan', 'duyuru_turu': 'İptal duyurusu',
           'baslik': 'ADANA ALPARSLAN TÜRKEŞ BİLİM VE TEKNOLOJİ ÜNİVERSİTESİ - İPTAL İLANI', 'kurum': 'ADANA ALPARSLAN TÜRKEŞ BİLİM VE TEKNOLOJİ ÜNİVERSİTESİ',
           'duyuru_cumlesi': 'Adana Alparslan Türkeş Bilim ve Teknoloji Üniversitesi Rektörlüğünden: İPTAL İLANI 20.09.2026 tarihli ve 33376 sayılı Resmi '
                             'Gazete’de yayımlanan ve aşağıda belirtilen 6 Sıra Nolu Havacılık Yönetimi Anabilim Dalı 1 (bir) adet Araştırma Görevlisi kadrosu '
                             'ilanımız iptal edilmiştir.'}

    def test_akademik_iptal_sessiz(self):
        k = ilan_bot.duyuru_karari(self.ATU, [self.ATU], {}, {}, date(2026, 10, 3), set())
        self.assertEqual(k['islem'], 'sessiz')

    def test_cift_ilani_yok(self):
        d = dict(self.ATU, kurum='ÖRNEK BELEDİYESİ', baslik='ÖRNEK BELEDİYESİ - İPTAL İLANI',
                 duyuru_cumlesi='Örnek Belediyesinden: İPTAL İLANI 20.09.2026 tarihli ilanımızda yayımlanan aşağıda belirtilen İptal İlanı ilanı iptal edilmiştir.')
        for yanit in (True, False):
            self.assertNotIn('ilanı ilanı', ilan_bot.duyuru_metni(d, yanit, True).lower())


class KalicilikTest(unittest.TestCase):
    def test_birlesmede_ilk_gorulme_en_eskisi_kalir(self):
        from ek_kaynaklar import merge_sources
        eski = {'id': 'csb-478164', 'kaynak_turu': 'csb', 'kurum': 'Sarıidris', 'baslik': 'x', 'ilk_gorulme': '2026-10-09T17:28:05+03:00'}
        yeni = {'id': 'iskur-' + 'c' * 24, 'kaynak_turu': 'iskur', 'kurum': 'Sarıidris', 'baslik': 'y', 'link': 'https://www.iskur.gov.tr/a.pdf',
                'kaynak_kimlikleri': ['csb-478164'], 'ilk_gorulme': '2026-10-13T10:21:11+03:00'}
        sonuc = merge_sources([yeni], {'csb-478164': eski})
        self.assertEqual(len(sonuc), 1)
        self.assertEqual(sonuc[0]['ilk_gorulme'], '2026-10-09T17:28:05+03:00')

    def test_eski_kimlik_adresi_yeni_sayfaya_yonlendirilir(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            docs = Path(d)
            asil = 'iskur-' + 'c' * 24
            kk = 'https://kariyerkapisi.gov.tr/IlanDetay?i=11272843-b0f1-470e-af31-cc176fa0e5d4'
            ilan = {'id': asil, 'kaynak_kimlikleri': [asil, 'csb-478164', kk, '../kotu']}
            site_uret.yonlendirmeleri_yaz(docs, [ilan], {asil})
            sayfa = (docs / 'ilan' / 'csb-478164' / 'index.html').read_text(encoding='utf-8')
            self.assertIn(f'url={site_uret.BASE}ilan/{asil}/', sayfa)
            self.assertIn('noindex', sayfa)
            self.assertTrue((docs / 'ilan' / '11272843-b0f1-470e-af31-cc176fa0e5d4' / 'index.html').is_file())
            self.assertFalse((docs / 'ilan' / asil).exists())   # asıl sayfanın üzerine yazılmaz
            self.assertFalse((docs / 'kotu').exists())

    def test_sayfasi_kalkan_ilan_esine_ya_da_kurumuna_yonlenir(self):
        import tempfile
        from pathlib import Path
        import kurum_sayfasi as ks
        with tempfile.TemporaryDirectory() as d:
            docs = Path(d)
            asil, gizli, yalniz, duyuru, yabanci = ('iskur-' + 'a' * 24, 'sbb-' + 'b' * 24, 'sbb-' + 'c' * 24,
                                                    'sbb-' + 'd' * 24, 'sbb-' + 'e' * 24)
            kurum = 'Zafer Kalkınma Ajansı'
            slug = ks.kurum_slug(kurum)
            (docs / 'kurum' / slug).mkdir(parents=True)
            (docs / 'kurum' / slug / 'index.html').write_text('x', encoding='utf-8')
            ilanlar = [{'id': asil, 'kurum': kurum, 'son_tarih': '2099-12-14'},
                       {'id': gizli, 'kurum': kurum, 'son_tarih': '2099-12-14'},
                       {'id': yalniz, 'kurum': kurum, 'son_tarih': '2099-12-20'},
                       {'id': duyuru, 'kurum': kurum, 'son_tarih': '2099-12-14'},
                       {'id': yabanci, 'kurum': 'Bilinmeyen Kurum', 'son_tarih': '2099-12-14'}]
            takma = site_uret.yonlendirmeleri_yaz(docs, ilanlar, {asil}, {gizli, yalniz})
            oku = lambda k: (docs / 'ilan' / k / 'index.html').read_text(encoding='utf-8')
            self.assertIn(f'url={site_uret.BASE}ilan/{asil}/', oku(gizli))           # gizlenen kopya eşine
            self.assertIn(f'url={site_uret.BASE}kurum/{slug}/', oku(yalniz))         # eşi yok: kurum sayfası
            self.assertIn(f'url={site_uret.BASE}kurum/{slug}/', oku(duyuru))         # gizli değil: kuruma
            self.assertFalse((docs / 'ilan' / yabanci).exists())                     # kurum sayfası yoksa yazılmaz
            self.assertFalse((docs / 'ilan' / asil).exists())
            self.assertEqual(takma, {gizli: asil})

    def test_onyukleme_kurali_adres_gibi_gorunmez(self):
        # 4 Aralık 2026: "/ilan/*" deseni Search Console'da 404 adres olarak görünüyordu
        self.assertNotIn('/ilan/*', site_uret.ORTAK_HEAD)
        self.assertIn('speculationrules', site_uret.ORTAK_HEAD)


class DetayBekletmeTest(unittest.TestCase):
    def test_kk_disi_kaynaklar_resmi_ayrintiyi_beklemez(self):
        import ilan_bot
        cfg = {'resmi_detaylari_oku': True}
        for kaynak in ('sbb', 'iskur', 'csb'):
            self.assertFalse(ilan_bot.detay_bekletir({'kaynak_turu': kaynak, 'detay_guncelleme': '2026-10-13T00:06:48+03:00'}, cfg))
        self.assertTrue(ilan_bot.detay_bekletir({'id': 'kk', 'detay_guncelleme': '2000-01-01T00:00:00+03:00'}, cfg))
        self.assertFalse(ilan_bot.detay_bekletir({'id': 'kk'}, {}))


if __name__ == '__main__':
    unittest.main()
