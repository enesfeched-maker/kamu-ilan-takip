"""Kancalı puan videoları (27 Kasım 2026): günün ana sosyal paylaşımları (öğle ve akşam) bu biçimle çıkar.

Neden: 1–25 Kasım ölçümünde elle yazılmış puan kancalı videolar ("KPSS'de 85-90 şart değil", "Önlisansta 64,45 ile
atanan var") Instagram'da 306 bin ve 5,7 bin izlendi; şablon videoların medyanı 290–585'te kaldı. Kullanıcı kararı:
"özel kancalı videolara geçelim". Bu modül o kalıbı veriden, her gün kendiliğinden kurar.

Diziler (sırayla döner; verisi yetmeyen ya da yakında yapılan atlanır):
  puanla  Şu an açık ilanlarda en düşük puan şartı ("KPSS'de 85-90 şart değil")          -> docs/ilanlar.json yz_kadrolar
  atanan  ÖSYM son dönemde en düşük taban puanla atanılanlar ("Önlisansta 64,45 ile atanan var") -> docs/puanlar/<düzey>.json
  aralik  "70–75 puanla nereye atanılır?" (puan aralığındaki yerleşmeler)                     -> docs/puanlar/<düzey>.json
  bolum   "Hukuk mezunu KPSS ile kaç puanla atanır?" (o bölümü arayan kadroların tabanları)    -> docs/puanlar/<düzey>[-bolum].json
  il      "Ankara'da KPSS ile kaç puanla atanılır?" (o ildeki yerleşmeler, üç düzey birlikte)  -> docs/puanlar/<düzey>.json

22 Aralık 2026 ölçümü: YouTube'da ilk kez anlatılan başlık aralık ayında ortanca 1.471, aynı başlığın tekrarı 77 izlendi;
ilk üç dizinin toplam 13 başlığı olduğu için videoların çoğu tekrardı. Kural: aynı başlık aynı dönemin verisiyle
TEKRAR_GUN dolmadan yapılmaz; günün iki videosunu yaklaşık 100 ayrı başlığı olan bölüm ve il dizileri taşır.

29 Aralık 2026: bölüm ve il kapakları soruyu ve cevabı (en düşük taban) aynı karede veriyordu; TikTok'ta bölüm videoları
ortanca 3,3 saniye izlendi, kapak 3 saniye. Artık kapakta cevap yok: aynı kurumun aynı kadrosunda iki il (ya da aynı ilde iki
kurum) arasındaki puan farkı durur (puan_farki); fark yoksa soru ve kadro sayısı kalır, puanlar listede gelir.

29 Aralık 2026 (kullanıcı: "artık böyle paylaş"): konu() seçilen başlığı hikaye.py ile mesajlaşma hikâyesine çevirir; liste sahneleri
yalnız hikâye kurulamazsa çıkar. Kadroların tam listesi açıklama metninde kalır.

Sayıların hepsi veriden; tahmin yok. Kadroların puan şartı yalnız her kadroda 1–100 arası sayı varsa kullanılır.
Kullanım (önizleme): python bot/kanca.py puanla|atanan|aralik|bolum|il [--secim 'lisans:Hukuk' ya da ANKARA] [--cikti klasör]"""
import argparse
import json
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from PIL import ImageDraw

import kart_tasarimlari as k
import reels
from kart_tasarimlari import AYLAR, F
from reels import ALT, SAG, SOL, Oge, Sahne, hap, panel, yazi

ROOT = Path(__file__).resolve().parent.parent
DIZILER = ('puanla', 'atanan', 'aralik', 'bolum', 'il')
SIRA = ('bolum', 'il', 'puanla', 'il', 'bolum', 'atanan', 'bolum', 'il', 'aralik')   # öğle ve akşam bu sırada ilerler
TEKRAR_GUN = {'puanla': 14, 'atanan': 60, 'aralik': 60, 'bolum': 120, 'il': 120}   # aynı başlık, aynı dönem verisi
YENI_DONEM_GUN = 5   # ÖSYM yeni dönemi açıklarsa aynı başlık yeni puanlarla bu kadar gün sonra yapılabilir (en çok aranan hafta)
FARK_EN_AZ = 3   # kapağa giren en küçük puan farkı
FARK_GUN = 30   # aynı kurumun aynı kadrosu bu süre içinde ikinci kez kapak olmaz (Büro Personeli birçok bölümde ortak)
PUANLA_EN_AZ, PUANLA_SINIR, PUANLA_GOSTER = 4, 70, 8   # en az 4 ilan, puan şartı <= 70, en çok 8 satır
ATANAN_SATIR = 8
ARALIK_EN_AZ, ARALIK_GOSTER = 6, 8
DUZEYLER = (('onlisans', 'Önlisans', 'ÖNLİSANSTA'), ('ortaogretim', 'Ortaöğretim', 'LİSEDE'), ('lisans', 'Lisans', 'LİSANSTA'))
BULUNMA = {'onlisans': 'Önlisansta', 'ortaogretim': 'Lisede', 'lisans': 'Lisansta'}
MEZUN = {'Önlisans': 'önlisans mezunu', 'Ortaöğretim': 'lise mezunu', 'Lisans': 'lisans mezunu'}
ARALIKLAR = (('lisans', 70), ('onlisans', 70), ('ortaogretim', 70), ('lisans', 65), ('onlisans', 65),
             ('lisans', 75), ('ortaogretim', 65), ('onlisans', 75), ('lisans', 60))
BOLUM_EN_AZ, IL_EN_AZ, TABAN_GOSTER = 6, 8, 8
MANSET_BOYLARI = [132, 116, 100, 88, 76, 66, 58, 52]
# Herkesin bildiği adla bölümler, en çok kadrosu olandan başlayarak; iki düzey sırayla. Verisi yetmeyen atlanır.
BOLUMLER = (
    ('lisans', 'Kamu Yönetimi'), ('onlisans', 'Özel Güvenlik ve Koruma'), ('lisans', 'İşletme'), ('onlisans', 'Adalet'),
    ('lisans', 'Hukuk'), ('onlisans', 'Muhasebe'), ('lisans', 'İktisat'), ('onlisans', 'Bilgisayar Programcılığı'),
    ('lisans', 'Maliye'), ('onlisans', 'Elektrik'), ('lisans', 'Çalışma Ekonomisi'), ('onlisans', 'Aşçılık'),
    ('lisans', 'Elektrik-Elektronik Mühendisliği'), ('onlisans', 'Tapu ve Kadastro'), ('lisans', 'Uluslararası İlişkiler'),
    ('onlisans', 'Büro Yönetimi'), ('lisans', 'Makine Mühendisliği'), ('onlisans', 'Makine'),
    ('lisans', 'Bilgisayar Mühendisliği'), ('onlisans', 'Sosyal Güvenlik'), ('lisans', 'İnşaat Mühendisliği'), ('onlisans', 'İnşaat'),
    ('lisans', 'Matematik'), ('onlisans', 'Harita ve Kadastro'), ('lisans', 'Ekonometri'), ('onlisans', 'Maliye'),
    ('lisans', 'İstatistik'), ('onlisans', 'İlk ve Acil Yardım'), ('lisans', 'Yönetim Bilişim Sistemleri'), ('onlisans', 'Mekatronik'),
    ('lisans', 'Lojistik Yönetimi'), ('onlisans', 'Raylı Sistemler İşletmeciliği'), ('lisans', 'Mimarlık'), ('onlisans', 'Sosyal Hizmetler'),
    ('lisans', 'Hemşirelik'), ('onlisans', 'Elektronik Haberleşme Teknolojisi'), ('lisans', 'Endüstri Mühendisliği'), ('onlisans', 'İşletme Yönetimi'),
    ('lisans', 'Uluslararası Ticaret'), ('onlisans', 'Radyoloji'), ('lisans', 'Çevre Mühendisliği'), ('onlisans', 'Otomotiv'),
    ('lisans', 'Veteriner'), ('onlisans', 'Raylı Sistemler Makine Teknolojisi'), ('lisans', 'Sosyal Hizmet'), ('lisans', 'Fizik'),
    ('lisans', 'Elektronik ve Haberleşme Mühendisliği'), ('lisans', 'Yazılım Mühendisliği'), ('lisans', 'Jeoloji Mühendisliği'),
    ('lisans', 'Sigortacılık'), ('lisans', 'Bankacılık ve Finans'), ('lisans', 'İnsan Kaynakları Yönetimi'), ('lisans', 'Kimya Mühendisliği'),
    ('lisans', 'Maden Mühendisliği'), ('lisans', 'Meteoroloji Mühendisliği'), ('lisans', 'Şehir ve Bölge Planlama'),
    ('lisans', 'Bilgi ve Belge Yönetimi'), ('lisans', 'Acil Yardım ve Afet Yönetimi'),
)
PALETLER = ('sari_siyah', 'kobalt_turuncu', 'siyah_sari', 'mor_sari')   # karşıt renkler (kullanıcı, 2 Aralık 2026); yeşil yok
SORULAR = {
    'puanla': ['Puanın ve mezuniyetin ne? Yorumlara yaz 👇', 'Sen kaç puanla başvuracaksın? 👇'],
    'atanan': ['Senin puanın bu listeye yetiyor mu? 👇', 'Listede seni şaşırtan bir kadro oldu mu? 👇'],
    'aralik': ['Senin puanın bu aralıkta mı? 👇', 'Hangi kadroyu tercih ederdin? 👇'],
    'bolum': ['Sen hangi bölümden mezunsun, puanın kaç? 👇', 'Bu kadrolardan hangisini tercih ederdin? 👇'],
    'il': ['Sen hangi ilde çalışmak istersin? 👇', 'Bu ilde hangi kadroyu tercih ederdin? 👇'],
}
KAPANIS = 'Tüm ilanlar ve taban puanları kpsstercihi.com\'da 💛\nYeni ilanlar Telegram kanalında: t.me/kpsstercihi'


# ---------------------------------------------------------------- veri
def puan_yaz(x):
    return (f'{x:.2f}' if isinstance(x, float) and x != int(x) else str(int(x))).replace('.', ',')


def _gecerli_puan(p):
    return not isinstance(p, bool) and isinstance(p, (int, float)) and 1 <= p <= 100


def puan_sartlari(acik, simdi):
    """[(puan, ilan, kadro adı)] her ilandan en düşük puan şartlı kadro; puanı belli olmayan ilan girmez."""
    sonuc = []
    for i in acik:
        kadrolar = [x for x in (i.get('yz_kadrolar') or []) if isinstance(x, dict) and _gecerli_puan(x.get('en_dusuk_puan'))]
        if not kadrolar:
            continue
        en = min(kadrolar, key=lambda x: (x['en_dusuk_puan'], x.get('unvan') or ''))
        sonuc.append((en['en_dusuk_puan'], i, (en.get('unvan') or '').split(' — ')[0].strip() or 'Personel'))
    return sorted(sonuc, key=lambda x: (x[0], -(k.veri(x[1], None, simdi)['toplam'] or 0), x[1].get('id') or ''))


# ---------------------------------------------------------------- sahneler
def _baslik(ust, satirlar, y=420, bas=0.0):
    R = reels.R
    o = [Oge(hap(ust, R.panel, R.yazi, 40, cizgi=R.vurgu), SOL, y, bas, 'buyu')]
    y += 140
    for n, s in enumerate(satirlar):
        kat = reels.sigan_yazi(s, [132, 116, 100, 88], SAG - SOL, 1, R.vurgu if n == len(satirlar) - 1 else R.yazi)
        o.append(Oge(kat, SOL, y, bas + 0.1 + 0.08 * n, 'sol'))
        y += kat.height + 6
    return o, y


def _satir(ust, alt, sag, sag_alt, w=SAG - SOL, h=200):
    """Satır: solda iki satır (kadro / kurum · yer), sağda iri puan ve altında küçük etiket."""
    R = reels.R
    kutu = panel(w, h, yaricap=36)
    d = ImageDraw.Draw(kutu)
    pw = round(d.textlength(sag, font=F(72, True)))
    d.text((w - 40, h / 2 - 14), sag, font=F(72, True), fill=R.vurgu, anchor='rm')
    d.text((w - 40, h / 2 + 44), sag_alt, font=F(28, True), fill=R.soluk, anchor='rm')
    gen = w - 80 - pw - 40
    s, yz = k.sigdir(d, ust, True, [44, 40, 36], gen, 2)
    ara = round(yz.size * 1.12)
    a = k.lines(d, alt, F(30), gen, 2 if len(s) == 1 else 1)   # uzun kurum adı kesilmesin
    y = (h - (len(s) * ara + 8 + 36 * len(a))) / 2
    k.blok(d, 40, y, s, yz, R.yazi, aralik=ara)
    k.blok(d, 40, y + len(s) * ara + 6, a, F(30), R.soluk, aralik=36)
    return kutu


def _liste_sahneleri(satirlar, baslik, dipnot, once=0):
    """4'erli satır sahneleri. once: önceki sahnelerde gösterilen satır sayısı (sıra rozeti sürer)."""
    R = reels.R
    sahneler = []
    for s in range(0, len(satirlar), 4):
        parca = satirlar[s:s + 4]
        o = [Oge(yazi(baslik, 56, R.vurgu), SOL, 400, 0.0, 'sol'),
             Oge(hap(f'{once + s + 1}–{once + s + len(parca)}' if len(parca) > 1 else f'{once + s + 1}', R.panel, R.soluk, 34, cizgi=R.cizgi), SAG - 150, 404, 0.0)]
        for m, kat in enumerate(parca):
            o.append(Oge(kat, SOL, 500 + m * 226, 0.15 + m * 0.18))
        if dipnot:
            o.append(Oge(yazi(dipnot, 32, R.soluk, False, genislik=SAG - SOL, satir=1), SOL, min(500 + 4 * 226, ALT - 40), 0.9))
        sahneler.append(Sahne(1.8 + 0.7 * len(parca), o))
    return sahneler


def _kisa_kurum(ilan):
    return reels.kisa_kurum(ilan)


def puanla_konusu(acik, simdi, docs=None):
    sartlar = [x for x in puan_sartlari(acik, simdi) if x[0] <= PUANLA_SINIR]
    if len(sartlar) < PUANLA_EN_AZ:
        return None
    R = reels.R
    t = sartlar[0][0]
    ay = f'{AYLAR[simdi.month - 1]} {simdi.year}'
    o, y = _baslik(f'ŞU AN AÇIK İLANLAR · {k.tr_buyuk(ay)}', ["KPSS'DE 85–90", 'ŞART DEĞİL'])
    o.append(Oge(yazi('En düşük puan şartı', 52, R.yazi), SOL, y + 40, 0.35, 'sol'))
    o.append(Oge(yazi(puan_yaz(t), 260, R.vurgu), SOL, y + 110, 0.45, 'yukari'))
    o.append(Oge(yazi(f'{len(sartlar)} ilanda {PUANLA_SINIR} ve altı puan yetiyor', 44, R.soluk, genislik=SAG - SOL, satir=2),
                 SOL, y + 440, 0.6))
    sahneler = [Sahne(3.0, o)]
    goster = sartlar[:PUANLA_GOSTER]
    satirlar = []
    for p, i, ad in goster:
        b = _bitis(i)
        alt = _kisa_kurum(i) + (f' · son gün {b.day} {AYLAR[b.month - 1]}' if b else '')
        satirlar.append(_satir(ad, alt, puan_yaz(p), 'en az'))
    sahneler += _liste_sahneleri(satirlar, 'BU PUANLA BAŞVURU', 'Puan şartı ilan metninden; diğer şartlar ilanda')
    sahneler.append(reels.kapanis_sahnesi('Şartların tamamı ve başvuru'))
    ilk = ', '.join(f'{_kisa_kurum(i)} {puan_yaz(p)}' for p, i, _ in goster[:3])
    return {'tur': 'kanca', 'seri': 'puanla', 'muzik': 'sabah', 'anahtar': f'kanca:puanla:{simdi.date()}',
            'ilanlar': [i['id'] for _, i, _ in goster],
            'baslik': f'KPSS {puan_yaz(t)} Puanla Başvurulabilen İlanlar · {ay}',
            'giris': f"KPSS'de 85-90 şart değil. Şu an açık ilanlarda en düşük puan şartı {puan_yaz(t)}. {ilk}.",
            'satirlar': [f'• {_kisa_kurum(i)}: {ad} ({puan_yaz(p)})' for p, i, ad in goster[:6]],
            'etiketler': ['#kpss', '#memuralımı', '#kpss2026'], 'sorular': SORULAR['puanla'], 'kapanis': KAPANIS,
            'hikaye': ilan_ozeti(*sartlar[0]), 'sahneler': sahneler}


def ilan_ozeti(puan, ilan, kadro):
    """hikaye.ilan_hikayesi için ilandaki bilgiler."""
    b = _bitis(ilan)
    return {'tur': 'ilan', 'puan': puan, 'kurum': _kisa_kurum(ilan), 'kadro': kadro, 'bitis': f'{b.day} {AYLAR[b.month - 1]}' if b else None}


def _bitis(i):
    from site_uret import _bitis as b
    return b(i)


def _puan_kayitlari(docs, duzey):
    docs = Path(docs or ROOT / 'docs')
    return _puan_oku(docs, duzey, _damga(docs, f'{duzey}.json'))


@lru_cache(maxsize=6)
def _puan_oku(docs, duzey, damga):   # başlık seçimi aynı dosyaları onlarca kez sorar
    from sosyal_motor import _puan_verisi
    return _puan_verisi(docs, duzey)


def _yer(r):
    import haftalik
    il = haftalik.basliga(r.get('il')) if r.get('il') else ''
    return haftalik._kisa(r.get('kurum')) + (f' · {il}' if il else '')


def atanan_konusu(acik, simdi, docs=None, duzey=None):
    import haftalik
    from puan_sayfalari import donem_yaz
    kod, ad, yer = next(d for d in DUZEYLER if d[0] == duzey) if duzey else DUZEYLER[0]
    donem, kayitlar = _puan_kayitlari(docs, kod)
    liste = haftalik.en_dusukler(kayitlar, ATANAN_SATIR)
    if not donem or len(liste) < ATANAN_SATIR:
        return None
    R = reels.R
    dy = donem_yaz(donem)
    en = liste[0]
    o, y = _baslik(f'KPSS {dy} · ÖSYM SONUÇLARI', [yer, f'{puan_yaz(en["min"])} İLE', 'ATANAN VAR'])
    o.append(Oge(yazi('Hangi kadro?', 72, R.yazi, genislik=SAG - SOL, satir=1), SOL, y + 40, 0.5))   # cevap listede
    o.append(Oge(yazi('Puanım düşük deyip vazgeçme', 46, R.soluk, genislik=SAG - SOL, satir=1), SOL, y + 150, 0.65))
    sahneler = [Sahne(3.0, o)]
    satirlar = [_satir(haftalik.basliga(r['unvan']), _yer(r), puan_yaz(r['min']), 'taban') for r in liste]
    sahneler += _liste_sahneleri(satirlar, 'EN DÜŞÜK TABANLAR', f'Kaynak: ÖSYM KPSS {dy} sayısal bilgiler')
    sahneler.append(reels.kapanis_sahnesi('Tercih yaparken işine yarayabilir'))
    return {'tur': 'kanca', 'seri': 'atanan', 'muzik': 'sabah', 'anahtar': f'kanca:atanan:{kod}:{donem}:{simdi.date()}',
            'ilanlar': [],
            'baslik': f'{BULUNMA[kod]} {puan_yaz(en["min"])} ile atanan var · KPSS {dy} en düşük tabanlar',
            'giris': f'📊 KPSS {dy} {ad.lower()} yerleştirmesinde en düşük taban puan {puan_yaz(en["min"])}: '
                     f'{haftalik.basliga(en["unvan"])}, {_yer(en)}. En düşük puanla atanılan kadrolar:',
            'satirlar': [f'• {haftalik.basliga(r["unvan"])}, {_yer(r)}: {puan_yaz(r["min"])}' for r in liste[:6]],
            'etiketler': ['#kpss', '#tabanpuan', f'#kpss{kod}'], 'sorular': SORULAR['atanan'], 'kapanis': KAPANIS,
            'hikaye': {'tur': 'taban', 'donem': dy, 'mezun': MEZUN[ad], 'satirlar': liste, 'alt': _yer}, 'sahneler': sahneler}


def aralik_konusu(acik, simdi, docs=None, secim=None):
    import haftalik
    from puan_sayfalari import donem_yaz
    kod, alt = secim or ARALIKLAR[0]
    ust = alt + 5
    ad = next(d[1] for d in DUZEYLER if d[0] == kod)
    donem, kayitlar = _puan_kayitlari(docs, kod)
    bant = haftalik.puan_bandi(kayitlar, alt, ust)
    if not donem or len(bant) < ARALIK_EN_AZ:
        return None
    # aynı unvan listeyi doldurmasın; aralığa yayılsın diye eşit adımla seçilir
    tekil, gorulen = [], set()
    for r in bant:
        if r['unvan'] not in gorulen:
            gorulen.add(r['unvan'])
            tekil.append(r)
    if len(tekil) < ARALIK_EN_AZ:
        return None
    adim = max(1, len(tekil) // ARALIK_GOSTER)
    liste = tekil[::adim][:ARALIK_GOSTER]
    R = reels.R
    dy = donem_yaz(donem)
    o, y = _baslik(f'KPSS {dy} · {k.tr_buyuk(ad)}', [f'{alt}–{ust} PUANLA', 'NEREYE', 'ATANILIR?'])
    o.append(Oge(yazi(f'{len(bant)} yerleşme bu aralıkta', 56, R.yazi), SOL, y + 50, 0.4, 'sol'))
    o.append(Oge(yazi('Listede kendi puanını ara', 46, R.soluk, genislik=SAG - SOL, satir=1), SOL, y + 140, 0.6))
    sahneler = [Sahne(3.0, o)]
    satirlar = [_satir(haftalik.basliga(r['unvan']), _yer(r), puan_yaz(r['min']), 'taban') for r in liste]
    sahneler += _liste_sahneleri(satirlar, f'{alt}–{ust} ARASI', f'Kaynak: ÖSYM KPSS {dy} sayısal bilgiler')
    sahneler.append(reels.kapanis_sahnesi('Puanına göre tüm liste sitede'))
    return {'tur': 'kanca', 'seri': 'aralik', 'muzik': 'sabah', 'anahtar': f'kanca:aralik:{kod}:{alt}:{donem}:{simdi.date()}',
            'ilanlar': [],
            'baslik': f'KPSS {ad} {alt}-{ust} Puanla Nereye Atanılır? ({dy})',
            'giris': f'📊 KPSS {dy} {ad.lower()} yerleştirmesinde {alt}–{ust} puan aralığında {len(bant)} yerleşme var. '
                     f'Bu puanla atanılan kadrolardan bazıları:',
            'satirlar': [f'• {haftalik.basliga(r["unvan"])}, {_yer(r)}: {puan_yaz(r["min"])}' for r in liste[:6]],
            'etiketler': ['#kpss', '#kpsstercih', f'#kpss{kod}'], 'sorular': SORULAR['aralik'], 'kapanis': KAPANIS,
            'hikaye': {'tur': 'taban', 'donem': dy, 'mezun': MEZUN[ad], 'satirlar': liste, 'alt': _yer}, 'sahneler': sahneler}


# ---------------------------------------------------------------- bölüm ve il dizileri (22 Aralık 2026)
def _damga(docs, *adlar):
    """Veri dosyalarının değişim zamanı: önbellek eski dönemin verisini tutmasın."""
    return tuple((docs / 'puanlar' / a).stat().st_mtime_ns if (docs / 'puanlar' / a).exists() else 0 for a in adlar)


@lru_cache(maxsize=4)
def _bolum_verisi(docs, duzey, damga):
    """({sade bölüm adı: [(dönem, satır)]}, dönemler) — sitedeki bölüm sayfalarıyla aynı eşleştirme."""
    import puan_sayfalari as ps
    if not all(damga):
        return {}, []
    oku = lambda ad: json.loads((docs / 'puanlar' / ad).read_text(encoding='utf-8'))
    bolum = oku(f'{duzey}-bolum.json')
    ozel, _, donemler = ps.bolum_satirlari(oku(f'{duzey}.json'), bolum)
    sonuc = {}
    for anahtar, o in ps.bolum_gruplari(bolum).items():
        for ad in o['ad'].split(' / '):   # 'İŞLETME / İŞLETMECİLİK': iki ad da bulunabilsin
            sonuc.setdefault(_sade(ad), ozel.get(anahtar, []))
    return sonuc, donemler


def _sade(ad):
    from puan_sayfalari import _kucuk
    return ' '.join(_kucuk(ad).replace('-', ' ').split()).replace('elektrik ve elektronik', 'elektrik elektronik')


def _puanli(r):
    return isinstance(r.get('min'), (int, float)) and r['min'] > 0 and r.get('unvan')


def _yayili(satirlar, n=TABAN_GOSTER):
    """Yeterli ünvan varsa her ünvandan, yoksa her ünvan + yerden en düşük taban; en düşükten en yükseğe eşit aralıkla n tanesi."""
    sirali = sorted(satirlar, key=lambda r: (r['min'], r.get('kod') or ''))
    for anahtar in (lambda r: r['unvan'], lambda r: (r['unvan'], _yer(r), r.get('_duzey'))):
        tekil = {}
        for r in sirali:
            tekil.setdefault(anahtar(r), r)
        liste = list(tekil.values())
        if len(liste) >= n:
            break
    if len(liste) <= n:
        return liste
    return [liste[round(m * (len(liste) - 1) / (n - 1))] for m in range(n)]


def puan_farki(satirlar, grup, yer, atla=()):
    """Aynı kadronun iki yerdeki tabanı arasındaki en büyük fark: {'fark', 'alt', 'ust', 'grup', 'iz'} ya da None.
    grup(r): karşılaştırılan kadro (kurum + ünvan ya da düzey + ünvan); yer(r): farklı olması gereken ad (il ya da kurum).
    Yalnız başvuru şartı kodları (nit) birebir aynı kadrolar karşılaştırılır. atla: yakında kapak olmuş izler."""
    gruplar = {}
    for r in satirlar:
        if yer(r) and r.get('nit'):
            g = gruplar.setdefault((grup(r), tuple(sorted(r['nit']))), {})
            if yer(r) not in g or r['min'] < g[yer(r)]['min']:   # her yerin en düşük tabanı
                g[yer(r)] = r
    en = None
    for (ad, _), g in sorted(gruplar.items()):
        iz = '|'.join(ad)
        liste = sorted(g.values(), key=lambda r: (r['min'], r.get('kod') or ''))
        fark = round(liste[-1]['min'], 2) - round(liste[0]['min'], 2)
        if iz not in atla and fark >= FARK_EN_AZ and (en is None or fark > en['fark']):
            en = {'fark': fark, 'alt': liste[0], 'ust': liste[-1], 'grup': liste, 'iz': iz}
    return en


def _fark_kapagi(o, manset, fark, ust_yazi, satir):
    """Kapak: 'AYNI KURUM, AYNI KADRO / 13 PUAN FARK' ve iki satır (ilde 'AYNI KADRO, İKİ KURUM'). En düşük taban burada yazmaz."""
    R = reels.R
    kat = reels.sigan_yazi(manset, [100, 88, 76, 66, 58, 52], SAG - SOL, 2, R.yazi)
    o.append(Oge(kat, SOL, 510, 0.1, 'sol'))
    y = 510 + kat.height + 10
    kat = reels.sigan_yazi(ust_yazi, [76, 70, 64, 58], SAG - SOL, 1, R.yazi)
    o.append(Oge(kat, SOL, y, 0.2, 'sol'))
    y += kat.height
    kat = reels.sigan_yazi(f'{int(fark["fark"])} PUAN FARK', [140, 128, 116], SAG - SOL, 1, R.vurgu)
    o.append(Oge(kat, SOL, y, 0.28, 'sol'))
    y += kat.height + 10
    for n, r in enumerate((fark['alt'], fark['ust'])):
        o.append(Oge(satir(r), SOL, y + n * 222, 0.4 + 0.12 * n, 'yukari'))


def _soru_kapagi(o, manset, seri, kadro, alt_yazi):
    """Karşılaştırılacak kadro yoksa kapak: soru ve kadro sayısı; puanlar listede."""
    R = reels.R
    kat = reels.sigan_yazi(manset, MANSET_BOYLARI, SAG - SOL, 2, R.yazi)
    o.append(Oge(kat, SOL, 530, 0.1, 'sol'))
    y = 530 + kat.height + 16
    for n, s in enumerate(('KAÇ PUANLA', 'ATANILIR?' if seri == 'il' else 'ATANIR?')):
        kat = reels.sigan_yazi(s, [116, 100], SAG - SOL, 1, R.vurgu)
        o.append(Oge(kat, SOL, y, 0.2 + 0.08 * n, 'sol'))
        y += kat.height + 6
    o.append(Oge(yazi(f'{kadro} kadro', 120, R.yazi), SOL, y + 50, 0.4, 'yukari'))
    o.append(Oge(yazi(alt_yazi, 44, R.soluk, genislik=SAG - SOL, satir=2), SOL, y + 220, 0.55))


def _taban_videosu(seri, param, donem, donem_ad, hap_yazi, manset, baslik, giris, alt_yazi, liste, liste_basligi, satir_alt, etiketler, simdi,
                   satirlar=(), kadro=0, fark=None, mezun=None, yer=None):
    """bölüm ve il dizilerinin ortak kurgusu: kapakta puan farkı (yoksa soru), ardından kadrolar ve puanları."""
    import haftalik
    R = reels.R
    o = [Oge(hap(hap_yazi, R.panel, R.yazi, 40, cizgi=R.vurgu), SOL, 400, 0.0, 'buyu')]
    dipnot = f'Kaynak: ÖSYM KPSS {donem_ad} sayısal bilgiler'
    ciz = lambda l: [_satir(haftalik.basliga(r['unvan']), satir_alt(r), puan_yaz(r['min']), 'taban') for r in l]
    ek = {}
    if fark:
        il_mi = seri == 'il'
        ad = lambda r: haftalik._kisa(r.get('kurum')) if il_mi else haftalik.basliga(r['il'])
        unvan = haftalik.basliga(fark['alt']['unvan'])
        yan = f'{unvan} · {fark["alt"]["_duzey"]}' if il_mi else f'{unvan} · {haftalik._kisa(fark["alt"].get("kurum"))}'
        satir = lambda r: _satir(ad(r), yan, puan_yaz(r['min']), 'taban')
        ayni = 'Aynı kadro, iki kurum' if il_mi else 'Aynı kurum, aynı kadro'
        _fark_kapagi(o, manset, fark, k.tr_buyuk(ayni), satir)
        a, u = fark['alt'], fark['ust']
        giris = f'{ayni}: {ad(a)} {puan_yaz(a["min"])}, {ad(u)} {puan_yaz(u["min"])}.\n{giris}'
        ek['fark'] = fark['iz']
        kodlar = {id(r) for r in fark['grup']}
        if len(fark['grup']) >= 4:   # kapaktaki kadronun öteki yerleri, sonra başka kadrolar
            grup = fark['grup']
            sahneler = _liste_sahneleri([satir(grup[round(m * (len(grup) - 1) / 3)]) for m in range(4)],
                                        'KURUM KURUM PUANLAR' if il_mi else 'İL İL PUANLAR', dipnot)
            diger = _yayili([r for r in satirlar if id(r) not in kodlar and (r['unvan'] != a['unvan'] or not il_mi and r.get('kurum') != a.get('kurum'))], 4)
            if diger:
                sahneler += _liste_sahneleri(ciz(diger), 'DİĞER KADROLAR', dipnot, 4)
        else:   # az yer var: kapaktaki iki kadro genel listede de görünsün
            kalan = _yayili([r for r in satirlar if r is not a and r is not u], TABAN_GOSTER - 2)
            sahneler = _liste_sahneleri(ciz(sorted(kalan + [a, u], key=lambda r: r['min'])), liste_basligi, dipnot)
    else:
        _soru_kapagi(o, manset, seri, kadro, alt_yazi)
        sahneler = _liste_sahneleri(ciz(liste), liste_basligi, dipnot)
    sahneler = [Sahne(3.0, o)] + sahneler + [reels.kapanis_sahnesi('Puanına göre tüm liste sitede')]
    return {**ek, 'tur': 'kanca', 'seri': seri, 'muzik': 'sabah', 'anahtar': f'{_onek(seri, param)}{donem}:{simdi.date()}',
            'ilanlar': [], 'baslik': baslik, 'giris': giris,
            'satirlar': [f'• {haftalik.basliga(r["unvan"])}, {satir_alt(r)}: {puan_yaz(r["min"])}' for r in liste[:6]],
            'etiketler': etiketler, 'sorular': SORULAR[seri], 'kapanis': KAPANIS, 'sahneler': sahneler,
            'hikaye': {'tur': 'taban', 'donem': donem_ad, 'il_mi': seri == 'il', 'fark': fark, 'yer': yer, 'satirlar': liste, 'alt': satir_alt,
                       'mezun': mezun or MEZUN[(fark['alt'] if fark else liste[0])['_duzey']]}}


def bolum_konusu(acik, simdi, docs=None, secim=None, atla=()):
    """secim: (düzey, bölüm adı). Son dönemde yeterli kadro yoksa önceki dönemler eklenir (en çok son 4)."""
    from puan_sayfalari import donem_yaz
    duzey, ad = secim or BOLUMLER[0]
    docs = Path(docs or ROOT / 'docs')
    veri, donemler = _bolum_verisi(docs, duzey, _damga(docs, f'{duzey}.json', f'{duzey}-bolum.json'))
    satirlar = [(d, r) for d, r in veri.get(_sade(ad), []) if _puanli(r)]
    for n in range(1, len(donemler) + 1):
        pencere = donemler[-n:]
        secilen = [r for d, r in satirlar if d in pencere]
        liste = _yayili(secilen)
        if len(liste) >= BOLUM_EN_AZ:
            break
    else:
        return None
    dy = donem_yaz(pencere[-1]) if n == 1 else f'{donem_yaz(pencere[0])}–{donem_yaz(pencere[-1])}'
    onlisans = duzey == 'onlisans'
    kisi = f'{"Önlisans " if onlisans else ""}{ad} mezunu'
    kadro = sum(r.get('kontenjan') or 0 for r in secilen)
    return _taban_videosu(
        'bolum', (duzey, ad), donemler[-1], dy, f'KPSS {dy} · {"ÖNLİSANS" if onlisans else "LİSANS"}', k.tr_buyuk(f'{ad} mezunu'),
        f'{kisi} KPSS ile kaç puanla atanır? ({dy})',
        f'📊 KPSS {dy} yerleştirmesinde {ad} bölümünü arayan {kadro} kadro vardı. En düşük taban puan '
        f'{puan_yaz(liste[0]["min"])}. Kadrolardan bazıları:',
        'Bölümünü arayan kadro sayısı', liste, 'KADROLAR VE TABANLAR', _yer,
        ['#kpss', '#tabanpuan', '#' + ''.join(_sade(ad).split())], simdi, secilen, kadro,
        puan_farki(secilen, lambda r: (r['unvan'], r.get('kurum') or ''), lambda r: r.get('il'), atla) if n == 1 else None,   # iki dönemin puanı karşılaştırılmaz
        mezun=kisi[0].lower() + kisi[1:] if onlisans else kisi)


SERT = 'fstkçşhp'


def bulunma(il):
    """'ANKARA' -> "Ankara'da", 'ARTVİN' -> "Artvin'de", 'SİVAS' -> "Sivas'ta"."""
    import haftalik
    ad = haftalik.basliga(il)
    kucuk = _sade(il)
    unlu = [h for h in kucuk if h in 'aıoueiöü'][-1]
    return f"{ad}'{'t' if kucuk[-1] in SERT else 'd'}{'a' if unlu in 'aıou' else 'e'}"


def il_kayitlari(docs=None):
    """({il: [satır + _duzey]}, dönem): üç düzeyin son dönemi. Düzeylerin son dönemi ayrıysa yalnız en yenisi alınır."""
    veri = {kod: _puan_kayitlari(docs, kod) for kod, _, _ in DUZEYLER}
    donem = max((d for d, _ in veri.values() if d), default=None)
    iller = {}
    for kod, ad, _ in DUZEYLER:
        if veri[kod][0] == donem:
            for r in veri[kod][1]:
                if r.get('il') and _puanli(r):
                    iller.setdefault(r['il'], []).append({**r, '_duzey': ad})
    return iller, donem


def il_sirasi(docs=None):
    """Videosu yapılabilecek iller, en çok yerleşmesi olandan başlayarak."""
    iller, _ = il_kayitlari(docs)
    return sorted((i for i, l in iller.items() if len(_yayili(l)) >= IL_EN_AZ), key=lambda i: (-len(iller[i]), i))


def il_konusu(acik, simdi, docs=None, il=None):
    import haftalik
    from puan_sayfalari import donem_yaz
    iller, donem = il_kayitlari(docs)
    il = il or next(iter(il_sirasi(docs)), None)
    liste = _yayili(iller.get(il) or [])
    if len(liste) < IL_EN_AZ:
        return None
    dy, yer = donem_yaz(donem), bulunma(il)
    kadro = sum(r.get('kontenjan') or 0 for r in iller[il])
    return _taban_videosu(
        'il', il, donem, dy, f'KPSS {dy} · ÖSYM SONUÇLARI', k.tr_buyuk(yer),
        f'{yer} KPSS ile kaç puanla atanılır? ({dy})',
        f'📊 KPSS {dy} yerleştirmesinde {yer} {kadro} kadro vardı. En düşük taban puan {puan_yaz(liste[0]["min"])}. '
        f'Kadrolardan bazıları:',
        'Lise, önlisans ve lisans birlikte', liste, 'KADROLAR VE TABANLAR',
        lambda r: f'{r["_duzey"]} · {haftalik._kisa(r.get("kurum"))}',
        ['#kpss', '#tabanpuan', '#' + ''.join(_sade(il).split())], simdi, iller[il], kadro,
        puan_farki(iller[il], lambda r: (r['unvan'], r['_duzey']), lambda r: r.get('kurum')), yer=yer)


# ---------------------------------------------------------------- seçim
def _yakin(gecmis, dizi, param, simdi, donem=None):
    """Bu başlık yakında yapıldı mı? donem verilirse yeni ÖSYM dönemi başlığı YENI_DONEM_GUN sonra yeniden açar."""
    from sosyal_motor import _zaman
    for g in gecmis:
        anahtar = g.get('anahtar') or ''
        z = _zaman(g.get('zaman')) if anahtar.startswith(_onek(dizi, param)) else None
        if z:
            ayni_veri = donem is None or f':{donem}:' in anahtar
            if z > simdi - timedelta(days=TEKRAR_GUN[dizi] if ayni_veri else YENI_DONEM_GUN):
                return True
    return False


def adaylar(simdi, vakit, docs=None):
    """(dizi, parametre) sırası: SIRA'da öğle/akşam adımıyla ilerler; bölüm ve il en çok kadrosu olandan başlar."""
    bas = (simdi.toordinal() * 2 + (1 if vakit == 'aksam' else 0)) % len(SIRA)
    gun = simdi.toordinal()
    for dizi in dict.fromkeys(SIRA[bas:] + SIRA[:bas]):
        if dizi == 'puanla':
            secenekler = (None,)
        elif dizi == 'atanan':
            b = gun % len(DUZEYLER)
            secenekler = [d[0] for d in DUZEYLER[b:] + DUZEYLER[:b]]
        elif dizi == 'aralik':
            b = gun % len(ARALIKLAR)
            secenekler = ARALIKLAR[b:] + ARALIKLAR[:b]
        elif dizi == 'bolum':
            secenekler = BOLUMLER
        else:
            secenekler = il_sirasi(docs)
        for param in secenekler:
            yield dizi, param


def _onek(dizi, param):
    if dizi == 'puanla':
        return 'kanca:puanla:'
    if isinstance(param, tuple):
        return f'kanca:{dizi}:{param[0]}:{param[1]}:'
    return f'kanca:{dizi}:{param}:'


def _son_donem(docs, dizi, param):
    """Başlığın dayandığı ÖSYM dönemi; puanla dizisi açık ilanlardan kurulduğu için dönemi yok."""
    if dizi == 'puanla':
        return None
    if dizi == 'il':
        return max((d for d in (_puan_kayitlari(docs, kod)[0] for kod, _, _ in DUZEYLER) if d), default=None)
    return _puan_kayitlari(docs, param if dizi == 'atanan' else param[0])[0]


KURUCU = {'puanla': lambda acik, simdi, docs, param: puanla_konusu(acik, simdi, docs), 'atanan': atanan_konusu,
          'aralik': aralik_konusu, 'bolum': bolum_konusu, 'il': il_konusu}


def konu(vakit, acik, simdi, gecmis=(), docs=None):
    """Bu vaktin kancalı videosu (sosyal_motor.sablon_uret biçiminde konu) ya da None (veri yok / hepsi yakında yapıldı).
    Aynı gün yapılmış dizi ve TEKRAR_GUN içinde yapılmış başlık atlanır."""
    gecmis = [g for g in gecmis if (g.get('anahtar') or '').startswith('kanca:')]
    from sosyal_motor import _zaman
    izler = {g['fark'] for g in gecmis if g.get('fark') and (_zaman(g.get('zaman')) or simdi) > simdi - timedelta(days=FARK_GUN)}
    bugun = {g['anahtar'].split(':')[1] for g in gecmis if str(g.get('zaman', ''))[:10] == simdi.date().isoformat()}
    palet = PALETLER[(simdi.toordinal() * 2 + (1 if vakit == 'aksam' else 0)) % len(PALETLER)]
    reels.palet_sec(palet)
    donemler = {}
    for dizi, param in adaylar(simdi, vakit, docs):
        if dizi in bugun:
            continue
        kaynak = (dizi, param[0] if isinstance(param, tuple) else param if dizi == 'atanan' else None)
        if kaynak not in donemler:
            donemler[kaynak] = _son_donem(docs, dizi, param)
        if _yakin(gecmis, dizi, param, simdi, donemler[kaynak]):
            continue
        try:
            sonuc = KURUCU[dizi](acik, simdi, docs, param, **({'atla': izler} if dizi == 'bolum' else {}))
        except Exception as hata:   # bir dizinin beklenmedik verisi diğerlerini durdurmaz
            print(f'::warning::Kanca dizisi kurulamadı ({dizi} {param}): {hata}')
            continue
        if sonuc:
            sonuc['palet'] = palet
            import hikaye
            return hikaye.uygula(sonuc, simdi.toordinal() * 2 + (1 if vakit == 'aksam' else 0))
    return None


if __name__ == '__main__':
    import sosyal_motor as sm
    from datetime import datetime
    from site_uret import TR
    p = argparse.ArgumentParser()
    p.add_argument('dizi', choices=DIZILER)
    p.add_argument('--cikti', default='kanca-onizleme')
    p.add_argument('--secim', help="atanan: düzey, aralik: 'lisans:70', bolum: 'lisans:Hukuk', il: ANKARA")
    p.add_argument('--video', action='store_true')
    p.add_argument('--hikaye', type=int, help='mesajlaşma hikâyesi olarak kur; sayı kurguyu, kişiyi ve rengi seçer')
    a = p.parse_args()
    simdi = datetime.now(TR)
    acik = sm.acik_ilanlar(sm.ilanlari_yukle(), simdi)
    reels.palet_sec(PALETLER[0])
    secim = a.secim
    if secim and a.dizi in ('aralik', 'bolum'):
        duzey, deger = secim.split(':', 1)
        secim = (duzey, int(deger) if a.dizi == 'aralik' else deger)
    c = KURUCU[a.dizi](acik, simdi, None, secim)
    if not c:
        raise SystemExit('Veri yetersiz.')
    if a.hikaye is not None:
        import hikaye
        c = hikaye.uygula(c, a.hikaye)
    cikti = Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    for n, im in enumerate(reels.sahne_kareleri(c['sahneler']), 1):
        im.save(cikti / f'{n:02d}.png')
    if a.video:
        reels.video_yaz(c['sahneler'], cikti / 'reel.mp4')
    print(c['baslik'])
    print(c['giris'])
