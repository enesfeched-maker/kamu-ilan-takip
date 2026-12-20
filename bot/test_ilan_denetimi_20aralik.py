"""20 Aralık 2026 ilan denetimi: elle düzeltilen kayıtlar, yarım kalan maddeler, ölü Telegram sırası, çok satırlı nitelik metni."""
import json
import re
import unittest
from pathlib import Path

import bekci
import nitelik_ayikla
import yz_isle
from veri_kaydet import merge_registry

KOK = Path(__file__).resolve().parents[1]
NOT = '20 Aralık 2026 ilan denetimi: '


class IlanDenetimi20AralikTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        elle = json.loads((KOK / 'config.json').read_text(encoding='utf-8-sig'))['elle']['alanlar']
        cls.kayitlar = {k: v for k, v in elle.items() if v.get('_not', '').startswith(NOT)}

    def test_duzeltilen_kayitlarda_yarim_madde_ve_tekrar_ad_yok(self):
        self.assertEqual(len(self.kayitlar), 35)
        for kimlik, v in self.kayitlar.items():
            kadrolar = v.get('yz_kadrolar') or []
            for m in [m for k in kadrolar for m in k['kosullar'] + [k['unvan']]] + (v.get('yz_ortak') or []) + [v.get('ozet') or '']:
                self.assertNotRegex(m, r'…|\bvb\.|Bakınız', kimlik)
            adlar = [k['unvan'] for k in kadrolar]
            self.assertEqual(len(adlar), len(set(adlar)), kimlik)
            if len(kadrolar) > 1:
                self.assertTrue(v['kadro'].startswith(f"Toplam {sum(k['adet'] for k in kadrolar)} kişi — "), kimlik)

    def test_kisi_sayilari_ilanla_ayni(self):
        beklenen = {'sbb-cbd88867': 118, 'sbb-a1b6ca71': 273, 'i=97f45197': 71, 'i=850b21c2': 48, 'i=6fd982a6': 68, 'sbb-22517878': 75, 'i=53df86f7': 18}
        for parca, n in beklenen.items():
            v = next(v for k, v in self.kayitlar.items() if parca in k)
            self.assertEqual(sum(k['adet'] for k in v['yz_kadrolar']), n, parca)

    def test_adalet_18_muhendiste_kpss_sarti_var(self):
        v = next(v for k, v in self.kayitlar.items() if 'i=53df86f7' in k)
        self.assertEqual(v['kpss'], 'kpss')
        self.assertEqual({k['en_dusuk_puan'] for k in v['yz_kadrolar']}, {60})

    def test_uzun_madde_kesilmez(self):
        uzun = 'Veri merkezi işletme ve bakımında en az beş yıl tecrübe sahibi olduğunu belgelemek ' * 4
        self.assertEqual(yz_isle._kosul(uzun), uzun.strip())
        self.assertEqual(yz_isle._kisa('Uzman ' * 30, 250), ('Uzman ' * 30).strip())

    def test_olu_kayit_siraya_geri_gelmez(self):
        eski = {'guncelleme': '2026-12-20T10:00', 'ilanlar': [{'id': 'bitti', 'son_tarih': '2026-12-18'}, {'id': 'kalkti'}, {'id': 'araya'}],
                'telegram_bekleyen': ['bitti', 'kalkti', 'araya', 'kayitsiz']}
        yeni = {'guncelleme': '2026-12-20T11:00', 'ilanlar': [{'id': 'bitti', 'son_tarih': '2026-12-18'}, {'id': 'kalkti'}, {'id': 'a'}],
                'telegram_bekleyen': ['a'], 'canli_kimlikler': ['a']}
        for sol, sag in ((eski, yeni), (yeni, eski)):
            self.assertEqual(merge_registry(sol, sag)['telegram_bekleyen'], ['a', 'araya'])

    def test_bekci_olu_kaydi_saymaz(self):
        veri = {'ilanlar': [{'id': 'a', 'son_tarih': '2026-12-30'}, {'id': 'b', 'son_tarih': '2026-12-01'}, {'id': 'c'}],
                'canli_kimlikler': ['a', 'b'], 'telegram_bekleyen': ['a', 'b', 'c', 'd']}
        self.assertEqual(bekci.canli_bekleyen(veri, '2026-12-20'), 1)

    def test_cok_satirli_nitelik_metni_tam_okunur(self):
        t = nitelik_ayikla.orta_nitelik_tanimlari(['2009\nOrtaöğretim Kurumlarının Bahçecilik Alanı ve Dalları,\nTarım Alanı ve Dallarından mezun olmak.\n6004\n*\nBAHÇECİLİK'])
        self.assertEqual(t['2009']['m'], 'Ortaöğretim Kurumlarının Bahçecilik Alanı ve Dalları, Tarım Alanı ve Dallarından mezun olmak.')
        self.assertEqual(t['2009']['b'], ['6004-*'])

    def test_2026_2_lise_nitelikleri_tamamlanmis(self):
        nit = json.loads((KOK / 'docs/puanlar/acilan-2026-2.json').read_text(encoding='utf-8'))['nit']['ortaogretim']
        for kod, v in nit.items():
            self.assertRegex(v['m'], re.compile(r'mezun olmak', re.I), kod)


if __name__ == '__main__':
    unittest.main()
