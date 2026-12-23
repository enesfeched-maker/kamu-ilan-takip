import json
import unittest
from unittest import mock

import tek_paylasim


class AnketTesti(unittest.TestCase):
    def test_anket_gorsele_yanit_olur_ve_oy_degistirilebilir(self):
        govde = json.loads(tek_paylasim.anket_govdesi({'soru': 'Soru?', 'secenekler': ['Evet', 'Hayır']}, '-1', 7))
        self.assertEqual(govde['reply_parameters'], {'message_id': 7})
        self.assertEqual(govde['options'], [{'text': 'Evet'}, {'text': 'Hayır'}])
        self.assertEqual(govde['type'], 'regular')
        self.assertTrue(govde['allows_revoting'])

    def test_dugmesiz_gorselde_klavye_gonderilmez(self):
        govde, _ = tek_paylasim.govde_hazirla({'foto': None}, '-1')
        self.assertNotIn(b'reply_markup', govde)

class IkiliDugmeTesti(unittest.TestCase):
    def test_tek_dugmeler_ikiser_yan_yana_site_dugmesi_tek(self):
        d = [[['A', 'u']], [['B', 'u']], [['C', 'u']], [['🌐 Tüm kamu ilanları', 'u']]]
        self.assertEqual([[x[0] for x in s] for s in tek_paylasim._ikili(d)], [['A', 'B'], ['C'], ['🌐 Tüm kamu ilanları']])

    def test_cok_dugmeli_satir_bozulmaz(self):
        d = [[['A', 'u']], [['B', 'u'], ['C', 'u']], [['D', 'u']], [['E', 'u']]]
        self.assertEqual([[x[0] for x in s] for s in tek_paylasim._ikili(d)], [['A'], ['B', 'C'], ['D', 'E']])


class SabitTesti(unittest.TestCase):
    def _kos(self, is_, sabit=None):
        cagri = []

        def sahte(yontem, govde, tur):
            cagri.append((yontem, json.loads(govde)))
            return {'pinned_message': sabit} if yontem == 'getChat' else {'message_id': 9}
        with mock.patch.object(tek_paylasim, 'telegram', sahte), mock.patch.dict('os.environ', TELEGRAM_CHAT_ID='-1'):
            is_()
        return cagri

    def test_gonderilir_ve_sessizce_sabitlenir(self):
        c = self._kos(lambda: tek_paylasim.main('paylasim/tercih-2026-2-sabit.json'))
        self.assertEqual([y for y, _ in c], ['sendMessage', 'pinChatMessage'])
        self.assertNotIn('reply_markup', c[0][1])
        self.assertEqual((c[1][1]['message_id'], c[1][1]['disable_notification']), (9, True))

    def test_gonderilmis_mesaj_yeniden_gonderilmez(self):
        c = self._kos(lambda: tek_paylasim.main('paylasim/tercih-2026-2-sabitle.json'))
        self.assertEqual([(y, g['message_id']) for y, g in c], [('pinChatMessage', 752)])

    def test_yayindaki_gonderinin_yalniz_dugmeleri_degisir(self):
        c = self._kos(lambda: tek_paylasim.main('paylasim/dugme-guncelle-23-aralik.json'))
        self.assertEqual({y for y, _ in c}, {'editMessageReplyMarkup'})
        self.assertEqual(c[0][1]['message_id'], 798)
        self.assertNotIn('t.me/share', json.dumps(c))

    def test_yalniz_kendi_sabiti_kaldirilir(self):
        kaldir = lambda: tek_paylasim.sabit_kaldir('kpss-2026-2')
        self.assertEqual(self._kos(kaldir, {'message_id': 5, 'text': 'x/kpss-2026-2-merkezi'})[-1][1]['message_id'], 5)
        self.assertEqual([y for y, _ in self._kos(kaldir, {'message_id': 6, 'text': 'başka'})], ['getChat'])
        self.assertEqual([y for y, _ in self._kos(kaldir)], ['getChat'])


if __name__ == '__main__':
    unittest.main()
