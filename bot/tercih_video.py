"""Tercih dönemi videoları: yeni kılavuzun kadrolarından (docs/puanlar/acilan-<dönem>.json) kısa dikey videolar.

Sayıların hepsi kılavuz verisinden hesaplanır; metin tahmin içermez. Çıktı paylasim/ozel-tercih-<konu>.mp4; paylaşım tanımları
sosyal/ozel/ altında, sırası sosyal/ozel/sira.json'da. Kullanım: python bot/tercih_video.py duyuru|lisans|herkes|onlisans|lise|songun [--kare klasör] [--muzik dosya]"""
import argparse
import json
from pathlib import Path

from PIL import ImageDraw

import acilan_kadrolar as ak
import haftalik
import kanca
import reels
from kart_tasarimlari import AYLAR, F
from reels import SAG, SOL, VW, Oge, Sahne, binlik, hap, panel, yazi

ROOT = Path(__file__).resolve().parent.parent
GEN = SAG - SOL
PALET = {'duyuru': 'sari_siyah', 'lisans': 'kobalt_turuncu', 'herkes': 'siyah_sari', 'onlisans': 'mor_sari', 'lise': 'kobalt_turuncu', 'songun': 'sari_siyah'}
MUZIK = {'duyuru': 'sabah', 'lisans': 'ilan', 'herkes': 'sabah', 'onlisans': 'ilan', 'lise': 'sabah', 'songun': 'ilan'}


def _kapak(ust, satirlar, alt, dip=None):
    """İlk sahne = kapak: hareketsiz açılır (reels.kareler), üç iri satır ve altında son gün şeridi."""
    R = reels.R
    o, y = kanca._baslik(ust, satirlar, y=400)
    o.append(Oge(yazi(alt, 52, R.yazi, genislik=GEN, satir=3), SOL, y + 46, 0.4))
    if dip:
        o.append(Oge(hap(dip, R.acil, R.acil_ustu, 48), SOL, 1330, 0.6, 'buyu'))
    return Sahne(3.0, o)


def _kapanis(ust, satirlar, dip, sure=3.4):
    R = reels.R
    o = [Oge(yazi(ust, 52, R.soluk, genislik=GEN, satir=2, hiza='m'), SOL, 560, 0.0)]
    for n, s in enumerate(satirlar):
        o.append(Oge(yazi(s, 104, R.vurgu if n else R.yazi, genislik=GEN, hiza='m'), SOL, 720 + n * 120, 0.1 + n * 0.1))
    adres = panel(GEN, 150, R.vurgu, 44)
    ImageDraw.Draw(adres).text((adres.width / 2, 76), 'kpsstercihi.com', font=F(72, True), fill=R.vurgu_ustu, anchor='mm')
    o.append(Oge(adres, SOL, 1040, 0.4, 'buyu'))
    o.append(Oge(yazi(dip, 46, R.yazi, genislik=GEN, satir=2, hiza='m'), SOL, 1250, 0.6))
    return Sahne(sure, o, son=True)


def _ad(s):
    return haftalik.basliga(s.split(' / ')[0])


KISA = (('ÇEVRE, ŞEHİRCİLİK', 'Çevre Şehircilik Bakanlığı'), ('TAPU VE KADASTRO', 'Tapu Kadastro Genel Müdürlüğü'), ('TÜRKİYE ELEKTRİK İLETİM', 'TEİAŞ'),
        ('DEVLET DEMİRYOLLARI TAŞIMACILIK', 'TCDD Taşımacılık'), ('DEVLET HAVA MEYDANLARI', 'DHMİ'))


def _kurum(ku):
    """Adayların kullandığı kısa ad; satıra sığmayan resmî adlar için."""
    return next((kisa for parca, kisa in KISA if parca in ku), None) or haftalik._kisa(ku)


def _en_cok(satirlar):
    """'En çok: TEİAŞ, 120 kişi' ya da tek kurumsa kurumun adı."""
    l = ak.topla(satirlar, 'ku')
    return _kurum(l[0][0]) if len(l) == 1 else f'En çok: {_kurum(l[0][0])}, {binlik(l[0][1])} kişi'


def _bolum_kadrolari(veri, duzey, ad):
    kodlar = {k for k, a in veri['bolum'][duzey].items() if a == ad}
    return [k for k in veri['kadrolar'][duzey] if kodlar & {b for o in k['o'] for b in veri['nit'][duzey][o]['b']}]


def _kisi_satirlari(ciftler, kadrolar):
    """kadrolar(ad) -> o satırın kadroları; alt satırda en çok kadro açan kurum yazar."""
    return [kanca._satir(_ad(a), _en_cok(kadrolar(a)), binlik(n), 'kişi') for a, n in ciftler]


def liste(satirlar, baslik, dipnot):
    s = kanca._liste_sahneleri(satirlar, baslik, dipnot)
    if len(s) == 1:   # tek sahnelik listede '1–4' sayacı bir şey anlatmaz
        del s[0].ogeler[1]
    return s


def sahneler(konu, veri):
    from rehberler import TERCIH_DONEMLERI
    donem = veri['donem'].replace('-', '/')
    bitis = next(d[3] for d in TERCIH_DONEMLERI if d[0] == 'KPSS-' + donem)
    son = f'{int(bitis[8:])} {AYLAR[int(bitis[5:7]) - 1]}'
    say = {d: ak.kisi(veri['kadrolar'][d]) for d, _, _ in ak.DUZEYLER}
    ust, dip = f'KPSS {donem} MERKEZİ ATAMA', f'Son gün {son}, saat 23.59'
    kaynak = f'Kaynak: ÖSYM KPSS-{donem} tercih kılavuzu'
    kapanis = _kapanis('Puanını ve bölümünü yaz', ['KADROLARI', 'TEK TEK GÖR'], dip)
    if konu == 'duyuru':
        gecmis = ak.onceki_donemler(ROOT / 'docs', veri['donem'], 1)
        (gd, g), = gecmis.items()
        s = [_kapak(f'KPSS {donem} · TERCİHLER BAŞLADI', [f'{binlik(sum(say.values()))} KADRO', 'TERCİH ÜCRETİ', 'YOK'],
                    'Lisans, önlisans ve lise mezunları için kadrolar açıldı', dip)]
        satir = [kanca._satir(f'{ad} ({p})', f'{gd.replace("-", "/")} döneminde {binlik(g[d])} kişiydi', binlik(say[d]), 'kişi') for d, ad, p in ak.DUZEYLER]
        s += liste(satir, 'KAÇ KİŞİ ALINACAK?', kaynak)
        b = [kanca._satir('Geçerli puan', 'Daha eski sınavlar geçmiyor', '2026', 'KPSS'), kanca._satir('Tercih hakkı', 'En çok istediğin kadro başa', '30', 'kadro'),
             kanca._satir('Tercih ücreti', 'Sınavdan sonraki ilk yerleştirme', 'Yok', 'bu dönem')]
        s += liste(b, 'TERCİHTEN ÖNCE', 'Tercih adresi: ais.osym.gov.tr')
    elif konu in ('lisans', 'onlisans'):
        l = [(a, n) for a, n, _ in ak.bolum_tablosu(veri, konu)]
        kapak = ['LİSANS' if konu == 'lisans' else 'ÖNLİSANS', 'BÖLÜM BÖLÜM', f'{binlik(say[konu])} KADRO']
        s = [_kapak(ust, kapak, 'Listede kendi bölümünü ara', dip)]
        s += liste(_kisi_satirlari(l[:16 if konu == 'lisans' else 12], lambda a: _bolum_kadrolari(veri, konu, a)), 'BÖLÜMÜNE AÇIK KADRO', 'Bir kadro birden çok bölüme açık olabilir')
    elif konu == 'herkes':
        l = ak.herkese_acik(veri, 'lisans')
        satir = []
        for ku, n in ak.topla(l, 'ku'):
            b = [k for k in l if k['ku'] == ku]
            iller, unvanlar = {k['il'] for k in b}, sorted({haftalik.basliga(k['u']).replace('Veri Hazırlama ve Kontrol İşletmeni', 'VHKİ') for k in b})
            yer = haftalik.basliga(iller.pop()) if len(iller) == 1 else f'{len(iller)} il'
            satir.append(kanca._satir(haftalik._kisa(ku), f'{", ".join(unvanlar)} · {yer}' + (' · ek şart var' if any(k['s'] for k in b) else ''), binlik(n), 'kişi'))
        s = [_kapak(ust, ['4001 KODUNA', 'YALNIZ', f'{ak.kisi(l)} KADRO'], 'Her lisans mezununun tercih edebildiği kadrolar bunlar', dip)]
        s += liste(satir, '4001 KADROLARI', kaynak)
    elif konu == 'lise':
        lise = veri['kadrolar']['ortaogretim']
        kod = ak.kisi(ak.herkese_acik(veri, 'ortaogretim'))
        s = [_kapak(ust, ['LİSE', 'MEZUNUNA', f'{binlik(say["ortaogretim"])} KADRO'], f'{binlik(kod)} kişilik kadroda lise alanı fark etmiyor', dip)]
        s += liste(_kisi_satirlari(ak.topla(lise, 'u')[:4], lambda a: [k for k in lise if k['u'] == a]), 'HANGİ KADRODA KAÇ KİŞİ?', kaynak)
        s += liste(_kisi_satirlari(ak.topla(lise, 'il')[:4], lambda a: [k for k in lise if k['il'] == a]), 'HANGİ İLDE KAÇ KİŞİ?', kaynak)
    else:
        s = [_kapak(ust, ['TERCİH İÇİN', 'YARIN', 'SON GÜN'], 'ÖSYM tercih süresini uzatmıyor', dip)]
        b = [kanca._satir('Nitelik kodlarını oku', 'Şartı taşımıyorsan atanamazsın', '1', ''), kanca._satir('En çok istediğini başa yaz', 'İlk yeten tercihe yerleşirsin', '2', ''),
             kanca._satir('Düşük tabanlı kadro ekle', 'Listenin sonunda dursun', '3', ''), kanca._satir('ÖSYM’ye bildirildi yazısını gör', 'Çıktısını sakla', '4', '')]
        s += liste(b, 'GÖNDERMEDEN ÖNCE', 'Tercih adresi: ais.osym.gov.tr')
    return s + [kapanis]


def sesli_yaz(s, yol, muzik, bas):
    """Önce sessiz video, sonra ayrı ses izi, sonra birleştirme: yerel ffmpeg 7.1 ses filtresiyle boru girdisini birlikte işleyemiyor."""
    import subprocess
    import tempfile
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    if not muzik:
        raise SystemExit('Müzik alınamadı; video sessiz üretilmez.')
    with tempfile.TemporaryDirectory() as g:
        sessiz, ses = Path(g) / 'v.mp4', Path(g) / 's.wav'
        sure = reels.video_yaz(s, sessiz)
        kos = lambda *x: subprocess.run([ff, '-y', '-loglevel', 'error', *map(str, x)], check=True)
        kos('-i', muzik, '-ss', f'{bas:.2f}', '-t', f'{sure:.2f}', '-af',
            f'loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:st={bas:.2f}:d=0.3,afade=t=out:st={bas + sure - 1:.2f}:d=1', '-ar', 48000, ses)
        kos('-i', sessiz, '-i', ses, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', yol)
    return sure


def main():
    p = argparse.ArgumentParser()
    p.add_argument('konu', choices=list(PALET))
    p.add_argument('--kare', help='yalnız sahne karelerini bu klasöre yaz')
    p.add_argument('--cikti', default=str(ROOT / 'paylasim'))
    a = p.parse_args()
    donem = ak.son_donem(ROOT / 'docs')
    veri = json.loads((ROOT / 'docs' / 'puanlar' / f'acilan-{donem}.json').read_text(encoding='utf-8'))
    reels.palet_sec(PALET[a.konu])
    s = sahneler(a.konu, veri)
    if a.kare:
        Path(a.kare).mkdir(parents=True, exist_ok=True)
        for n, im in enumerate(reels.sahne_kareleri(s), 1):
            im.save(Path(a.kare) / f'{a.konu}-{n}.png')
        return
    muzik, bas = reels.muzik_yolu(MUZIK[a.konu])
    yol = Path(a.cikti) / f'ozel-tercih-{donem}-{a.konu}.mp4'
    print(yol.name, sesli_yaz(s, yol, muzik, bas), 'sn')


if __name__ == '__main__':
    main()
