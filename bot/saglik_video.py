"""KPSS 2026/3 Sağlık Bakanlığı tercih videoları (docs/puanlar/saglik-2026-3.json).

Kanca seçimi (29 Aralık 2026 taraması): "29.061 alım" haberi herkeste var ve düşük izleniyor; tutan açılışlar tek bir kural
('1 başvuru hakkın var') ya da tek bir puan. Her video bu yüzden veriden çıkan tek bir çelişkiyle açılır.
Kullanım: python bot/saglik_video.py puan|atanmaz|tekniker|lise|iller|songun [--kare klasör]"""
import argparse
from pathlib import Path

import acilan_kadrolar as ak
import kanca
import puan_sayfalari as ps
import reels
import saglik_alimi as sa
from reels import binlik
from tercih_video import _kapak, _kapanis, liste, sesli_yaz

ROOT = Path(__file__).resolve().parent.parent
DONEM = '2026-3'
PALET = {'puan': 'sari_siyah', 'atanmaz': 'kobalt_turuncu', 'tekniker': 'mor_sari', 'lise': 'siyah_sari', 'iller': 'kobalt_turuncu', 'songun': 'sari_siyah'}
MUZIK = {'puan': 'sabah', 'atanmaz': 'ilan', 'tekniker': 'ilan', 'lise': 'sabah', 'iller': 'ilan', 'songun': 'sabah'}
UST = 'SAĞLIK BAKANLIĞI · KPSS 2026/3'
DIP = 'Son gün 7 Ocak, saat 23.59'


def _meslek(veri, yol):
    """MESLEKLER kaydından (ad, bu yılki kişi, 2025/5 özeti)."""
    m = next(x for x in sa.MESLEKLER if x[0] == yol)
    return m[3], ak.kisi(sa.kadrolar(veri, m[1], m[2])), sa.taban_ozeti(sa.taban_kayitlari(veri, m[1], m[2]))


def _tabanlar(veri, yollar):
    l = [_meslek(veri, y) for y in yollar]
    return [kanca._satir(ad, f'Bu yıl {binlik(n)} kişi alınacak', ps._p(o['p']), 'en düşük') for ad, n, o in sorted(l, key=lambda x: x[2]['p'])]


def _artis(veri, yollar):
    l = [_meslek(veri, y) for y in yollar]
    return [kanca._satir(ad, f'Geçen alımda {binlik(o["n"])} kişiydi', binlik(n), 'kişi') for ad, n, o in sorted(l, key=lambda x: -x[1] / x[2]['n'])]


def hemsiresiz_iller(veri):
    var = {k['il'] for k in sa.kadrolar(veri, 'lisans', ('HEMŞİRE',))}
    hepsi = {k['il'] for l in veri['kadrolar'].values() for k in l} - {'MERKEZ'}
    return sorted((ps.baslik_hali(x) for x in hepsi - var), key=lambda x: ['abcçdefgğhıijklmnoöprsştuüvyz'.find(h) for h in ps._kucuk(x)])


def sahneler(konu, veri):
    kilavuz, eski = 'Kaynak: ÖSYM KPSS-2026/3 kılavuzu', 'KPSS-2025/5 yerleştirmesi, 2024 KPSS puanı'
    iki = 'Kaynak: ÖSYM KPSS-2026/3 kılavuzu, KPSS-2025/5 sonuçları'
    son = _kapanis('Puanını ve bölümünü yaz', ['HASTANELERİ', 'TEK TEK GÖR'], DIP)
    if konu == 'puan':
        _, n, o = _meslek(veri, 'hemsire')
        s = [_kapak(UST, ['HEMŞİRELİĞE', 'YETEN PUAN:', ps._p(o['p'])], f'Son alımda. Bu yıl kadro iki katı: {binlik(n)} kişi', DIP)]
        s += liste(_tabanlar(veri, ('hemsire', 'ebe', 'perfuzyonist', 'buro-personeli', 'cocuk-gelisimci', 'sosyal-calismaci', 'fizyoterapist', 'diyetisyen')), 'SON ALIMIN TABANI', eski)
    elif konu == 'atanmaz':
        s = [_kapak(UST, ['YERLEŞSEN DE', 'BU 4 DURUMDA', 'ATANAMAZSIN'], 'Üçüncüsü sözleşmeden ayrılanları ilgilendiriyor', DIP)]
        s += liste([kanca._satir('Diploman yoksa', 'Tercihi gönderdiğin gün mezun olmalısın', '1', ''),
                    kanca._satir('4/B ya da 45/A’lı çalışıyorsan', '7 Ocak 2027’de sözleşmen sürüyorsa', '2', ''),
                    kanca._satir('Sözleşmen son 1 yılda bittiyse', '4 istisnası var, sitede yazıyor', '3', ''),
                    kanca._satir('Emekli aylığı alıyorsan', 'SGK emeklileri göreve başlatılmaz', '4', '')], 'KİMLER ATANAMAZ?', kilavuz)
        son = _kapanis('İstisnalar ve bütün şartlar', ['DURUMUNU', 'KONTROL ET'], DIP)
    elif konu == 'tekniker':
        s = [_kapak(UST, ['PARAMEDİK', 'KADROSU ARTMADI', 'SEKRETER ARTTI'], 'Önlisans mezunlarına 9.582 kadro var. Senin bölümün ne oldu?', DIP)]
        s += liste(_artis(veri, ('tibbi-sekreter', 'paramedik', 'radyoloji-teknikeri', 'laboratuvar-teknikeri', 'agiz-ve-dis-sagligi-teknikeri', 'anestezi-teknikeri',
                                 'diyaliz-teknikeri', 'eczane-teknikeri')), 'ALIM NE KADAR ARTTI?', iki)
    elif konu == 'lise':
        _, n, o = _meslek(veri, 'lise-mezunu-hemsire')
        s = [_kapak(UST, ['LİSE MEZUNUNA', f'{binlik(n)} HEMŞİRE', 'KADROSU'], f'Lisede hemşirelik okuyanlar için. Son taban {ps._p(o["p"])}', DIP)]
        s += liste(_tabanlar(veri, ('lise-mezunu-hemsire', 'acil-tip-teknisyeni', 'teknisyen')), 'LİSE MEZUNLARINA', eski)
        l = sa.kadrolar(veri, 'ortaogretim', ('HEMŞİRE',))
        s += liste([kanca._satir(ps.baslik_hali(il), 'Lise mezunu hemşire', binlik(k), 'kişi') for il, k in ak.topla(l, 'il')[:4]], 'EN ÇOK HANGİ İLDE?', kilavuz)
    elif konu == 'iller':
        yok = hemsiresiz_iller(veri)
        s = [_kapak(UST, [f'{len(yok)} İLDE', 'HEMŞİRE KADROSU', 'YOK'], 'Senin ilin listede mi? Lisans mezunu hemşire kadroları', DIP)]
        s += [_iller_sahnesi(yok, kilavuz)]
        l = sa.kadrolar(veri, 'lisans', ('HEMŞİRE',))
        gecen = _meslek(veri, 'hemsire')[2]['il']
        s += liste([kanca._satir(ps.baslik_hali(il), f'Geçen alımda {binlik(gecen[il][1])} kişiydi' if il in gecen else 'Hemşire', binlik(k), 'kişi') for il, k in ak.topla(l, 'il')[:4]], 'EN ÇOK HANGİ İLDE?', iki)
    else:
        s = [_kapak(UST, ['TERCİH YARIN', 'BİTİYOR, ÜCRETİ', 'UNUTMA'], '170 TL yatmazsa tercihlerin silinir', DIP)]
        s += liste([kanca._satir('Nitelik kodunu karşılaştır', 'Bölümün uymuyorsa sistem kaydetmez', '1', ''), kanca._satir('En çok istediğini başa yaz', 'En fazla 30 tercih', '2', ''),
                    kanca._satir('ÖSYM’ye bildirildi yazısını gör', 'Görmediysen tercihin gitmemiştir', '3', ''), kanca._satir('170 TL’yi yatır', 'Kartla son an: 8 Ocak, 23.59', '4', '')], 'GÖNDERMEDEN ÖNCE', kilavuz)
    return s + [son]


def _iller_sahnesi(iller, dipnot):
    R = reels.R
    o = [reels.Oge(reels.yazi('BU İLLERDE YOK', 56, R.vurgu), reels.SOL, 400, 0.0, 'sol')]
    yari = (len(iller) + 1) // 2
    for n, il in enumerate(iller):
        o.append(reels.Oge(reels.yazi(il, 48, R.yazi), reels.SOL + (n // yari) * (reels.SAG - reels.SOL) // 2, 510 + (n % yari) * 74, 0.05 + 0.02 * n))
    o.append(reels.Oge(reels.yazi(dipnot, 32, R.soluk, False), reels.SOL, 510 + yari * 74 + 20, 0.6))
    return reels.Sahne(5.5, o)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('konu', choices=list(PALET))
    p.add_argument('--kare', help='yalnız sahne karelerini bu klasöre yaz')
    p.add_argument('--cikti', default=str(ROOT / 'paylasim'))
    a = p.parse_args()
    veri = sa.oku(ROOT / 'docs', DONEM)
    reels.palet_sec(PALET[a.konu])
    s = sahneler(a.konu, veri)
    if a.kare:
        Path(a.kare).mkdir(parents=True, exist_ok=True)
        for n, im in enumerate(reels.sahne_kareleri(s), 1):
            im.save(Path(a.kare) / f'{a.konu}-{n}.png')
        return
    muzik, bas = reels.muzik_yolu(MUZIK[a.konu])
    yol = Path(a.cikti) / f'ozel-saglik-{DONEM}-{a.konu}.mp4'
    print(yol.name, sesli_yaz(s, yol, muzik, bas), 'sn')


if __name__ == '__main__':
    main()
