"""Günlük kanca videolarının hikâyesi: puanlar veriyle tutarlı, sır kapakta yok, son mesaj ilk mesaja bağlanır."""
import json
import unittest
from pathlib import Path
from unittest import mock

import hikaye
import reels
import reels_sohbet as rs

KOK = Path(__file__).resolve().parent.parent


def kayit(p, il, kurum='TOPRAK OFİSİ', unvan='MUHASEBECİ', duzey='Lisans'):
    return {'unvan': unvan, 'kurum': kurum, 'il': il, 'min': p, '_duzey': duzey}


def taban(fark=True, **ek):
    l = [kayit(84.61, 'IĞDIR'), kayit(91.5, 'HATAY'), kayit(97.78, 'GİRESUN')]
    f = {'fark': 13.17, 'alt': l[0], 'ust': l[-1], 'grup': l} if fark else None
    return {'tur': 'taban', 'donem': '2026/2', 'il_mi': False, 'fark': f, 'mezun': 'Hukuk mezunu', 'satirlar': l, 'alt': lambda r: r['kurum'], **ek}


class Hikaye(unittest.TestCase):
    def test_ara_puan_iki_tabanin_arasinda(self):
        for a, u in ((84.61, 97.78), (88.11, 91.2), (70, 73), (84.99, 88)):
            self.assertTrue(a < hikaye.ara_puan(a, u) < u)
        self.assertIsNone(hikaye.ara_puan(84.2, 84.9))

    def test_duzen(self):
        for h in (taban(), taban(fark=False), {'tur': 'ilan', 'puan': 60, 'kurum': 'X', 'kadro': 'Memur', 'bitis': '8 Ocak'}):
            for tohum in range(4):
                sn = hikaye.senaryo(h, tohum)
                m = [x for _, x in sn['mesajlar']]
                self.assertIsNone(sn['kapanis'])
                self.assertGreaterEqual(m.index('ESYA'), 4)   # sır eşyayla, gerilimden sonra açılır
                self.assertEqual(m[-1], hikaye.SON)
                self.assertRegex(m[0], r'^\d+ aldım')
                kapak = ' '.join([*sn['kanca'], *m[:2]])
                self.assertNotIn('84,61', kapak)
                self.assertNotIn('atandı', ' '.join(m))

    def test_fark_varsa_kurgu_gunle_degisir(self):
        self.assertNotEqual(hikaye.senaryo(taban(), 0)['kanca'], hikaye.senaryo(taban(), 1)['kanca'])

    def test_il_dizisinde_yalniz_kisinin_duzeyi(self):
        l = [kayit(80, 'KONYA', duzey='Önlisans'), kayit(81, 'KONYA'), kayit(82, 'KONYA', duzey='Önlisans')]
        sn = hikaye.senaryo(taban(fark=False, satirlar=l), 0)
        self.assertEqual([p for _, p in sn['esya']['satirlar']], ['80', '82'])

    def test_kurulamazsa_liste_kalir(self):
        konu = {'anahtar': 'x', 'satirlar': [], 'sahneler': ['liste'], 'hikaye': taban()}
        reels.palet_sec('kagit')
        with mock.patch.object(rs, 'sahneler_kur', side_effect=ValueError('bozuk')):
            k = hikaye.uygula(konu, 0)
        self.assertEqual((k['sahneler'], reels.R.ad), (['liste'], 'kagit'))
        self.assertNotIn('bicim', k)
        self.assertEqual(hikaye.uygula({'hikaye': None, 'sahneler': 1}, 0), {'sahneler': 1})


class SaglikSirasi(unittest.TestCase):
    def test_metindeki_sayilar_veriyle_ayni(self):
        import saglik_video as sv
        import saglik_alimi as sa
        import puan_sayfalari as ps
        veri = sa.oku(KOK / 'docs', sv.DONEM)
        metin = lambda ad: json.dumps([rs.SENARYOLAR[ad]['mesajlar'], rs.SENARYOLAR[ad]['esya'], rs.SENARYOLAR[ad]['kanca']], ensure_ascii=False)
        b = reels.binlik
        t = metin('saglik-tekniker')
        for yol in ('tibbi-sekreter', 'radyoloji-teknikeri', 'paramedik'):
            _, n, o = sv._meslek(veri, yol)
            self.assertIn(b(n), t)
            self.assertIn(b(o['n']), t)
        self.assertIn(ps._p(sv._meslek(veri, 'paramedik')[2]['p']), t)
        self.assertIn(b(sa.toplam(veri, 'onlisans')), t)
        self.assertIn(b(sa.taban_ozeti(sa.taban_kayitlari(veri, 'onlisans'))['n']), t)
        _, n, o = sv._meslek(veri, 'lise-mezunu-hemsire')
        self.assertIn(b(n), metin('saglik-lise'))
        self.assertIn(ps._p(o['p']), metin('saglik-lise'))
        t, yok = metin('saglik-iller'), sv.hemsiresiz_iller(veri)
        self.assertIn('Mersin', yok)
        self.assertIn(f'{len(yok)} ilde', t)
        self.assertIn(b(sv._meslek(veri, 'hemsire')[1]), t)
        iller = dict(sv.ak.topla(sa.kadrolar(veri, 'lisans', ('HEMŞİRE',)), 'il'))
        self.assertIn(f"{iller['RİZE']} kişi", t)
        self.assertIn(f"{iller['SAKARYA']} kişi", t)


if __name__ == '__main__':
    unittest.main()
