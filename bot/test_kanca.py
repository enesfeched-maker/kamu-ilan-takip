import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import kanca
import reels
import yayin_kapisi as yk
import ilan_bot

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 2, 12, 30, tzinfo=TR)   # sabit gün; test sonucu çalıştığı güne bağlı değil


def ilan(n, puan, kurum='Örnek Belediyesi', bitis_gun=10):
    return {'id': f'i{n}', 'kurum': f'{kurum} {n}', 'baslik': f'{kurum} {n} memur alacak',
            'son_tarih': (SIMDI + timedelta(days=bitis_gun)).date().isoformat(),
            'kadro': '2 Memur', 'ogrenim': ['lisans'],
            'yz_kadrolar': [{'unvan': 'Memur', 'adet': 2, 'en_dusuk_puan': puan, 'puan_turu': 'P3'},
                            {'unvan': 'Mühendis', 'adet': 1, 'en_dusuk_puan': puan + 10, 'puan_turu': 'P3'}]}


def puan_dosyasi(kok, duzey, kayitlar, donem='2026/1'):
    (kok / 'puanlar').mkdir(parents=True, exist_ok=True)
    (kok / 'puanlar' / f'{duzey}.json').write_text(json.dumps({'donemler': {donem: kayitlar}}), encoding='utf-8')


def kayit(n, puan, unvan=None):
    return {'unvan': unvan or f'MEMUR {n}', 'kurum': f'ÖRNEK KURUMU {n}', 'il': 'ANKARA', 'min': puan, 'kontenjan': 1, 'kod': f'{n:04d}'}


class PuanSarti(unittest.TestCase):
    def test_en_dusuk_kadro_ve_gecersiz_puan_elenir(self):
        acik = [ilan(1, 65), ilan(2, 60), {'id': 'x', 'kurum': 'Y', 'yz_kadrolar': [{'unvan': 'A', 'en_dusuk_puan': None}]},
                {'id': 'z', 'kurum': 'Z', 'yz_kadrolar': [{'unvan': 'A', 'en_dusuk_puan': 170}]}]
        s = kanca.puan_sartlari(acik, SIMDI)
        self.assertEqual([(p, i['id'], ad) for p, i, ad in s], [(60, 'i2', 'Memur'), (65, 'i1', 'Memur')])

    def test_puanla_az_ilanda_yok_yeterince_ilanda_var(self):
        reels.palet_sec('kagit')
        self.assertIsNone(kanca.puanla_konusu([ilan(n, 60 + n) for n in range(3)], SIMDI))
        k = kanca.puanla_konusu([ilan(n, 60 + n) for n in range(6)], SIMDI)
        self.assertEqual(k['seri'], 'puanla')
        self.assertIn('60', k['baslik'])
        self.assertIn("85-90 şart değil", k['giris'])
        self.assertEqual(len(k['ilanlar']), 6)
        self.assertGreaterEqual(len(k['sahneler']), 4)   # kapak + 2 liste + kapanış

    def test_puan_siniri_ustu_girmez(self):
        reels.palet_sec('kagit')
        self.assertIsNone(kanca.puanla_konusu([ilan(n, 75) for n in range(6)], SIMDI))


class PuanDizileri(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.docs = Path(self.t.name)
        reels.palet_sec('kagit')

    def tearDown(self):
        self.t.cleanup()

    def test_atanan_en_dusuk_taban(self):
        puan_dosyasi(self.docs, 'onlisans', [kayit(n, 64.45 + n) for n in range(10)])
        k = kanca.atanan_konusu([], SIMDI, self.docs, 'onlisans')
        self.assertTrue(k['baslik'].startswith('Önlisansta 64,45 ile atanan var'))
        self.assertIn('64,45', k['giris'])

    def test_atanan_veri_azsa_yok(self):
        puan_dosyasi(self.docs, 'onlisans', [kayit(n, 64 + n) for n in range(5)])
        self.assertIsNone(kanca.atanan_konusu([], SIMDI, self.docs, 'onlisans'))

    def test_aralik_yalniz_aralikta_kalanlar(self):
        puan_dosyasi(self.docs, 'lisans', [kayit(n, 70 + n * 0.4) for n in range(12)] + [kayit(99, 80)])
        k = kanca.aralik_konusu([], SIMDI, self.docs, ('lisans', 70))
        self.assertIn('70-75', k['baslik'])
        self.assertIn('12 yerleşme', k['giris'])
        self.assertFalse(any('Memur 99' in s for s in k['satirlar']))   # 80 puanlı kayıt aralık dışında

    def test_konu_ayni_gun_ayni_diziyi_tekrarlamaz_ve_yakini_atlar(self):
        puan_dosyasi(self.docs, 'lisans', [kayit(n, 70 + n * 0.4) for n in range(12)])
        for d in ('onlisans', 'ortaogretim'):
            puan_dosyasi(self.docs, d, [kayit(n, 60 + n) for n in range(10)])
        acik = [ilan(n, 60 + n) for n in range(6)]
        ilk = kanca.konu('sabah', acik, SIMDI, [], self.docs)
        gecmis = [{'anahtar': ilk['anahtar'], 'zaman': SIMDI.isoformat(), 'vakit': 'sabah'}]
        ikinci = kanca.konu('aksam', acik, SIMDI.replace(hour=21), gecmis, self.docs)
        self.assertNotEqual(ilk['seri'], ikinci['seri'])
        self.assertEqual(ilk['bicim'], 'hikaye')   # 29 Aralık 2026: liste yerine mesajlaşma hikâyesi

    def bolum_dosyasi(self, kayitlar):
        puan_dosyasi(self.docs, 'lisans', [dict(x, nit=['4']) for x in kayitlar], '2026-1')
        (self.docs / 'puanlar' / 'lisans-bolum.json').write_text(json.dumps(
            {'bolumler': {'1': 'HUKUK'}, 'nitelikler': {'2026-1': {'4': ['1']}}}), encoding='utf-8')

    def test_bolum_ve_il_videosu(self):
        self.bolum_dosyasi([kayit(n, 70 + n) for n in range(10)])
        b = kanca.bolum_konusu([], SIMDI, self.docs, ('lisans', 'Hukuk'))
        self.assertEqual(b['baslik'], 'Hukuk mezunu KPSS ile kaç puanla atanır? (2026/1)')
        self.assertIn('10 kadro', b['giris'])
        self.assertIsNone(kanca.bolum_konusu([], SIMDI, self.docs, ('lisans', 'Fizik')))
        i = kanca.il_konusu([], SIMDI, self.docs, 'ANKARA')
        self.assertEqual(i['baslik'], "Ankara'da KPSS ile kaç puanla atanılır? (2026/1)")
        self.assertIn('70', i['satirlar'][0])

    def test_kapak_cevabi_vermez_puan_farkini_gosterir(self):
        ayni = [dict(kayit(n, p, 'MUHASEBECİ'), kurum='TOPRAK OFİSİ', il=il)
                for n, (p, il) in enumerate(((84.61, 'IĞDIR'), (91.5, 'HATAY'), (97.78, 'GİRESUN')))]
        self.bolum_dosyasi(ayni + [kayit(n, 70 + n) for n in range(10, 20)])
        with mock.patch.object(kanca, 'yazi', wraps=kanca.yazi) as y, mock.patch.object(kanca, '_satir', wraps=kanca._satir) as s, \
                mock.patch.object(kanca, '_liste_sahneleri', return_value=[]):
            b = kanca.bolum_konusu([], SIMDI, self.docs, ('lisans', 'Hukuk'))
            kapak = [c.args[2] for c in s.call_args_list[:2]]
        self.assertEqual(kapak, ['84,61', '97,78'])
        self.assertFalse([c for c in y.call_args_list if '80' in str(c.args[0])])   # en düşük taban kapakta yok
        self.assertEqual(b['fark'], 'MUHASEBECİ|TOPRAK OFİSİ')
        self.assertTrue(b['giris'].startswith('Aynı kurum, aynı kadro: Iğdır 84,61, Giresun 97,78.'))

    def test_fark_yoksa_soru_kapagi(self):
        self.bolum_dosyasi([kayit(n, 70 + n) for n in range(10)])   # her kurumun tek kadrosu
        with mock.patch.object(kanca, 'yazi', wraps=kanca.yazi) as y, mock.patch.object(kanca, '_liste_sahneleri', return_value=[]):
            b = kanca.bolum_konusu([], SIMDI, self.docs, ('lisans', 'Hukuk'))
        self.assertNotIn('fark', b)
        metin = [str(c.args[0]) for c in y.call_args_list]
        self.assertIn('10 kadro', metin)
        self.assertNotIn('70,00', metin)

    def test_puan_farki_yalniz_ayni_sartli_kadroyu_karsilastirir(self):
        grup, yer = (lambda r: (r['unvan'], r['kurum'])), (lambda r: r['il'])
        r = lambda n, p, il, nit: dict(kayit(n, p, 'MEMUR'), kurum='X', il=il, nit=nit)
        self.assertIsNone(kanca.puan_farki([r(1, 70, 'ANKARA', ['1']), r(2, 90, 'VAN', ['2'])], grup, yer))   # şartlar farklı
        self.assertIsNone(kanca.puan_farki([r(1, 70, 'ANKARA', ['1']), r(2, 90, 'ANKARA', ['1'])], grup, yer))   # aynı yer
        self.assertIsNone(kanca.puan_farki([r(1, 88, 'ANKARA', ['1']), r(2, 90, 'VAN', ['1'])], grup, yer))   # fark küçük
        s = [r(1, 70, 'ANKARA', ['1']), r(2, 90, 'VAN', ['1'])]
        self.assertEqual(kanca.puan_farki(s, grup, yer)['fark'], 20)
        self.assertIsNone(kanca.puan_farki(s, grup, yer, {'MEMUR|X'}))   # yakında kapak oldu

    def test_buyuk_iller_yeni_donemde_beklemez(self):
        eski = [{'anahtar': 'kanca:il:ANKARA:2026-1:2026-12-22', 'zaman': (SIMDI - timedelta(days=6)).isoformat()}]
        self.assertFalse(kanca._yakin(eski, 'il', 'ANKARA', SIMDI, '2026-2'))
        self.assertTrue(kanca._yakin(eski, 'il', 'ANKARA', SIMDI, '2026-1'))

    def test_il_eki(self):
        for il, beklenen in (('SİVAS', "Sivas'ta"), ('ARTVİN', "Artvin'de"), ('IĞDIR', "Iğdır'da"), ('GAZİANTEP', "Gaziantep'te")):
            self.assertEqual(kanca.bulunma(il), beklenen)

    def test_ayni_baslik_ayni_veriyle_tekrar_etmez_yeni_donemde_acilir(self):
        eski = [{'anahtar': 'kanca:bolum:lisans:Hukuk:2026-1:2026-10-10', 'zaman': (SIMDI - timedelta(days=53)).isoformat()}]
        self.assertTrue(kanca._yakin(eski, 'bolum', ('lisans', 'Hukuk'), SIMDI, '2026-1'))
        self.assertFalse(kanca._yakin(eski, 'bolum', ('lisans', 'Hukuk'), SIMDI, '2026-2'))
        self.assertFalse(kanca._yakin(eski, 'bolum', ('lisans', 'Maliye'), SIMDI, '2026-1'))
        self.assertFalse(kanca._yakin(eski, 'bolum', ('lisans', 'Hukuk'), SIMDI + timedelta(days=80), '2026-1'))

    def test_gercek_veride_otuz_gun_baslik_tekrari_yok(self):
        gecmis, basliklar = [], []
        with mock.patch.object(kanca, '_taban_videosu', lambda seri, param, donem, *a, **kw: {
                'anahtar': f'{kanca._onek(seri, param)}{donem}:x', 'baslik': a[3]}), \
                mock.patch.dict(kanca.KURUCU, {d: lambda *a: None for d in ('puanla', 'atanan', 'aralik')}):
            for g in range(30):
                for vakit, saat in (('sabah', 12), ('aksam', 21)):
                    an = SIMDI.replace(hour=saat) + timedelta(days=g)
                    k = kanca.konu(vakit, [], an, gecmis)
                    gecmis.append({'anahtar': k['anahtar'], 'zaman': an.isoformat()})
                    basliklar.append(k['baslik'])
        self.assertEqual(len(set(basliklar)), 60)

    def test_bolum_adlari_kapakta_kesilmez(self):
        for _, ad in kanca.BOLUMLER:
            satirlar, _ = kanca.k.sigdir(reels._OLC, kanca.k.tr_buyuk(f'{ad} mezunu'), True, kanca.MANSET_BOYLARI, reels.GEN, 2)
            self.assertFalse(satirlar[-1].endswith('…'), ad)

    def test_hic_veri_yoksa_none(self):
        self.assertIsNone(kanca.konu('sabah', [], SIMDI, [], self.docs))


class YayinKapisi(unittest.TestCase):
    def test_pencere_disinda_izin_yok(self):
        self.assertFalse(yk.karar('sabah', SIMDI.replace(hour=4, minute=10), [])[0])   # 27 Kasım'daki gecikmiş öğle videosu
        self.assertTrue(yk.karar('sabah', SIMDI, [])[0])
        self.assertFalse(yk.karar('ozel', SIMDI.replace(hour=2, minute=38), [])[0])
        self.assertTrue(yk.karar('aksam', SIMDI.replace(hour=21), [])[0])

    def test_gunde_bir_kez(self):
        g = [{'vakit': 'sabah', 'zaman': SIMDI.replace(hour=12, minute=31).isoformat()}]
        self.assertFalse(yk.karar('sabah', SIMDI.replace(hour=13), g)[0])
        self.assertTrue(yk.karar('aksam', SIMDI.replace(hour=21), g)[0])

    def test_elle_baslatilan_kapiya_takilmaz(self):
        self.assertTrue(yk.karar('sabah', SIMDI.replace(hour=3), [], elle=True)[0])


class TelegramAralik(unittest.TestCase):
    CFG = {'telegram_aralikli': True}

    def zaman(self, saat, dk=0):
        return SIMDI.replace(hour=saat, minute=dk)

    def test_gece_ilan_yok(self):
        for saat in (23, 0, 3, 7):
            self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(saat, 30), None, 3), 0)
        self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(8), None, 3), 1)

    def test_aralik_dolmadan_ikinci_ilan_yok(self):
        son = self.zaman(10).isoformat()
        self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(10, 30), son, 3), 0)    # normal saat: 60 dk
        self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(11), son, 3), 1)
        son = self.zaman(19).isoformat()
        self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(19, 30), son, 3), 1)    # yoğun saat: 30 dk

    def test_birikmede_aralik_kisalir(self):
        son = self.zaman(10).isoformat()
        self.assertEqual(ilan_bot.ilan_hakki(self.CFG, self.zaman(10, 30), son, 11), 1)

    def test_ayar_ile_gece_degisir(self):
        self.assertEqual(ilan_bot.ilan_hakki({'telegram_gece': [22, 9]}, self.zaman(8, 30), None, 1), 0)


if __name__ == '__main__':
    unittest.main()
