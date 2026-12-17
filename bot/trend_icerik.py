"""Trend konusunun içeriği (17 Aralık 2026): taramanın seçtiği konu için sayfaya kısa soru-cevap ekler.

Akış:
  1. trend_tara.py --sec konuyu seçer, `istek_kur` kanıt metnini (sitedeki sayfalar + açık ilan kayıtları) toplar ve
     sosyal/trend-istek.json'a yazar. Bu dosyanın main'e gelmesi claude.ai rutinini uyandırır (push.paths_changed).
  2. Rutin (sosyal/trend-talimat.md) en çok EN_COK_SORU soru-cevap yazar; `kaydet` denetler, sosyal/trend-cikti.json olur.
  3. trend-icerik.yml çıktıyı main'deki kodla YENİDEN denetler ve `al` ile sosyal/trend-icerik.json'a ekler.
     İlk ONAY_SAYISI metin 'taslak' kalır, kullanıcı onaylar; sonrakiler doğrudan 'yayinda' olur.
  4. site_uret her derlemede `isle` ile yayındaki metinleri sayfanın "Kısa cevaplar" bölümüne koyar; süresi dolan düşer.

Rutinin serbest metni siteye denetimsiz girmez: her cevap kaynaktan birebir bir alıntıya dayanır, cevaptaki her sayı o alıntıda
geçmelidir; bağlantı ve HTML yazılamaz.

  python bot/trend_icerik.py kaydet trend-is/cikti.json    # rutin
  python bot/trend_icerik.py al <cikti.json>                # iş akışı
  python bot/trend_icerik.py karar yayinla|sil [konu]       # iş akışı (kullanıcının kararı)
  python bot/trend_icerik.py bildir                         # iş akışı: onay bekleyen taslağı telefona yollar"""
import html as html_
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from siniflandir import kucuk

ROOT = Path(__file__).resolve().parent.parent
ISTEK = ROOT / 'sosyal' / 'trend-istek.json'
CIKTI = ROOT / 'sosyal' / 'trend-cikti.json'
ICERIK = ROOT / 'sosyal' / 'trend-icerik.json'
SITE = 'https://kpsstercihi.com/'
ONAY_SAYFASI = 'https://github.com/enesfeched-maker/kamu-ilan-takip/actions/workflows/trend-icerik.yml'
ONAY_SAYISI = 3
EN_COK_SORU = 3
EN_COK_SAYFA = 6                      # bir sayfada aynı anda duran en çok trend sorusu (yeniler kalır)
SORU_BOY, CEVAP_BOY, ALINTI_BOY = (15, 90), (40, 400), (15, 800)
GECERLI_GUN, EN_COK_GUN = 30, 60      # bitiş yazılmadıysa / en geç bu kadar gün sonra metin sayfadan düşer
METIN_SINIR, ILAN_SINIR, ILAN_METNI = 15000, 12, 4000
# Depoda elle yazılmış, derlemede baştan üretilmeyen sayfalar: metin eklenmez.
DURAGAN = {'', 'puanlar/', 'nereye/'}
MESLEK = {'zabıta': 'zabita-memuru', 'itfaiye eri': 'itfaiye-eri', 'güvenlik görevlisi': 'koruma-ve-guvenlik-gorevlisi', 'hemşire': 'hemsire',
          'büro personeli': 'buro-personeli', 'mühendis': 'muhendis', 'tekniker': 'tekniker', 'avukat': 'avukat', 'şoför': 'sofor'}
YASAK = re.compile(r'\b(şok|müjde\w*|kaçırma\w*|hemen|flaş|son dakika|garanti\w*|vb)\b|https?:|www\.|[<>{}]|[\U0001F000-\U0001FAFF☀-➿]', re.I)
ILAN_ALANLARI = ('kurum', 'baslik', 'ilan_turu', 'kadro', 'baslangic_zaman', 'son_zaman', 'son_tarih', 'kpss', 'puan_turleri', 'ogrenim', 'iller',
                 'yz_kadrolar', 'yz_ortak', 'basvuru_notu', 'ozet', 'sartlar')
ISARET = '<!--trend-->'


def _oku(yol, varsayilan=None):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return varsayilan


def _yaz(yol, veri):
    Path(yol).write_text(json.dumps(veri, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- istek (tarama tarafı)
def kadro_sayfasi():
    """Verisi olan son tercih döneminin kadro sayfası ('kpss-2026-2-merkezi-atama/') ya da None."""
    import acilan_kadrolar as ak
    donem = ak.son_donem(ROOT / 'docs')
    return ak.klasor(donem) + '/' if donem else None


def hedef_sayfa(aday, ilanlar):
    """Konunun metninin gireceği, sitede zaten olan sayfa; uygun sayfa yoksa None."""
    konu = aday['konu']
    if konu == 'tercih:kilavuz':
        return kadro_sayfasi() or aday['sayfa']
    if konu.startswith('kurum:') and ilanlar:
        from kurum_sayfasi import kurum_slug
        return f"kurum/{kurum_slug(ilanlar[0]['kurum'])}/"
    if konu.startswith('unvan:'):
        slug = MESLEK.get(konu.split(':', 1)[1])
        return f'meslek/{slug}/' if slug else None
    sayfa = aday.get('sayfa')
    return None if not sayfa or sayfa in DURAGAN else sayfa


def site_indir(yol):
    istek = urllib.request.Request(SITE + yol, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return r.read().decode('utf-8')


def sayfa_metni(h):
    """Sayfanın <main> metni ve içindeki sorular (soru işaretiyle biten h3 başlıkları)."""
    govde = h[h.find('<main'):h.rfind('</main>')] if '<main' in h else h
    govde = re.sub(r'(?s)<(script|style|noscript)\b.*?</\1>', ' ', govde)
    sorular = [html_.unescape(re.sub(r'<[^>]+>', '', s)).strip() for s in re.findall(r'(?s)<h3[^>]*>(.*?)</h3>', govde)]
    metin = re.sub(r'</(p|li|tr|h[1-6]|div|section)>', '\n', govde)
    metin = html_.unescape(re.sub(r'<[^>]+>', ' ', metin))
    metin = re.sub(r'\s*\n\s*', '\n', re.sub(r'[ \t\xa0]+', ' ', metin)).strip()
    return metin[:METIN_SINIR], [s for s in sorular if s.endswith('?')]


def duz_metin(v):
    """İlan kaydındaki iç içe değeri okunur düz metne çevirir (rutin buradan birebir alıntı yapar)."""
    if isinstance(v, dict):
        return ', '.join(f'{a}: {duz_metin(d)}' for a, d in v.items() if d not in (None, '', [], {}))
    if isinstance(v, list):
        return ' | '.join(duz_metin(d) for d in v)
    return str(v)


def ilan_metni(i):
    return '\n'.join(f'{a}: {duz_metin(i[a])}' for a in ILAN_ALANLARI if i.get(a))[:ILAN_METNI]


def istek_kur(aday, acik, simdi, indir=site_indir):
    """Rutine gidecek istek; hedef sayfa yoksa, açılmıyorsa ya da dizine kapalıysa None."""
    kimlikler = set(aday.get('ilanlar') or [])
    ilanlar = [i for i in acik if i.get('id') in kimlikler]
    sayfa = hedef_sayfa(aday, ilanlar)
    if not sayfa:
        return None
    kaynak, sorular = {}, []
    ek = kadro_sayfasi() if aday['konu'].startswith('tercih:') else None
    for n, yol in enumerate([sayfa] + ([ek] if ek and ek != sayfa else [])):
        try:
            h = indir(yol)
        except Exception as hata:
            print(f'Sayfa okunamadı ({yol}): {str(hata)[:80]}', file=sys.stderr)
            if n == 0:
                return None
            continue
        if n == 0 and re.search(r'<meta name="robots" content="[^"]*noindex', h):
            return None
        kaynak[yol], s = sayfa_metni(h)
        sorular += s
    kaynak.update((i['id'], ilan_metni(i)) for i in ilanlar[:ILAN_SINIR])
    return {'zaman': simdi.isoformat(timespec='seconds'), 'konu': aday['konu'], 'ad': aday['ad'], 'sayfa': sayfa,
            'sorgular': aday['sorgular'], 'isaretler': aday['isaretler'], 'mevcut_sorular': sorular, 'kaynaklar': kaynak}


# ---------------------------------------------------------------- denetim
def sayilar(metin):
    """Metindeki sayılar: binlik noktası atılır, '2026-12-24' üç sayıdır, '82,5' tek sayıdır."""
    metin = re.sub(r'(?<=\d)\.(?=\d{3}(?!\d))', '', str(metin))
    return {s.lstrip('0') or '0' for s in re.findall(r'\d+(?:,\d+)?', metin)}


def _sozcukler(s):
    return set(re.findall(r'\w+', kucuk(s)))


def ayni_soru(a, b):
    """Aynı soru farklı sözle: sözcüklerin en az %75'i ortaksa."""
    x, y = _sozcukler(a), _sozcukler(b)
    return bool(x and y) and len(x & y) / len(x | y) >= 0.75


def _tek_satir(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def denetle(cikti, istek, simdi):
    """(temiz kayıt, hatalar). Hata varsa kayıt None. Boş `sorular` geçerlidir: yazmaya değer bir şey yok demektir."""
    if not isinstance(cikti, dict) or not isinstance(cikti.get('sorular'), list):
        return None, ['Çıktı {"konu", "sorular": [...], "neden"} biçiminde olmalı.']
    h, temiz, kanit = [], [], {a: _tek_satir(m) for a, m in istek['kaynaklar'].items()}
    if cikti.get('konu') != istek['konu']:
        h.append(f"konu '{istek['konu']}' olmalı.")
    neden = str(cikti.get('neden') or '').strip()[:300]
    if not neden:
        h.append('neden boş: hangi aramaya cevap verdiğini ya da neden yazmadığını bir cümleyle yaz.')
    if len(cikti['sorular']) > EN_COK_SORU:
        h.append(f'En çok {EN_COK_SORU} soru.')
    for n, s in enumerate(cikti['sorular'], 1):
        if not isinstance(s, dict) or not all(isinstance(s.get(a), str) for a in ('soru', 'cevap', 'kaynak', 'alinti')):
            h.append(f'{n}. soru: soru, cevap, kaynak ve alinti metin olmalı.')
            continue
        soru, cevap, kaynak, alinti = (_tek_satir(s[a]) for a in ('soru', 'cevap', 'kaynak', 'alinti'))
        if not soru.endswith('?') or not SORU_BOY[0] <= len(soru) <= SORU_BOY[1]:
            h.append(f'{n}. soru: {SORU_BOY[0]}–{SORU_BOY[1]} karakter olmalı ve soru işaretiyle bitmeli.')
        if not CEVAP_BOY[0] <= len(cevap) <= CEVAP_BOY[1]:
            h.append(f'{n}. cevap {len(cevap)} karakter; {CEVAP_BOY[0]}–{CEVAP_BOY[1]} olmalı.')
        for m in YASAK.finditer(soru + ' ' + cevap):
            h.append(f'{n}. soru: yazılamaz: {m.group(0)!r}')
        for eski in istek['mevcut_sorular'] + [t['soru'] for t in temiz]:
            if ayni_soru(soru, eski):
                h.append(f'{n}. soru sayfada zaten var: {eski}')
        if kaynak not in kanit:
            h.append(f"{n}. kaynak istekteki bir sayfa yolu ya da ilan kimliği olmalı: {', '.join(kanit)}")
        elif not ALINTI_BOY[0] <= len(alinti) <= ALINTI_BOY[1] or alinti not in kanit[kaynak]:
            h.append(f'{n}. alinti kaynakta birebir geçmiyor ({ALINTI_BOY[0]}–{ALINTI_BOY[1]} karakter, kaynaktan kopyala).')
        else:
            eksik = (sayilar(cevap) - sayilar(alinti)) | (sayilar(soru) - sayilar(kanit[kaynak]))
            if eksik:
                h.append(f"{n}. sayı alıntıda geçmiyor: {', '.join(sorted(eksik))}")
        temiz.append({'soru': soru, 'cevap': cevap, 'kaynak': kaynak, 'alinti': alinti})
    bugun = simdi.date()
    try:
        bitis = date.fromisoformat(cikti['bitis']) if cikti.get('bitis') else bugun + timedelta(days=GECERLI_GUN)
        if bitis < bugun:
            h.append('bitis geçmişte.')
    except (TypeError, ValueError):
        h.append('bitis YYYY-AA-GG olmalı.')
        bitis = bugun
    if h:
        return None, h
    kayit = {'konu': istek['konu'], 'ad': istek['ad'], 'sayfa': istek['sayfa'], 'istek': istek['zaman'], 'tarih': bugun.isoformat(),
             'bitis': min(bitis, bugun + timedelta(days=EN_COK_GUN)).isoformat(), 'sorular': temiz, 'neden': neden}
    return kayit, []


def ekle(kayitlar, kayit):
    """Yeni kaydı listeye ekler. Aynı istek iki kez eklenmez. İlk ONAY_SAYISI metin kullanıcının onayını bekler."""
    if any(k['istek'] == kayit['istek'] for k in kayitlar):
        return kayitlar
    onayli = sum(k.get('onay') == 'kullanici' for k in kayitlar)
    durum = 'atlandi' if not kayit['sorular'] else 'yayinda' if onayli >= ONAY_SAYISI else 'taslak'
    return kayitlar + [{**kayit, 'durum': durum}]


def karar_ver(kayitlar, karar, konu=None):
    """En yeni taslağı (ya da konusu verileni) yayınlar ya da siler; konusu verilirse yayındaki metin de silinir. Yoksa None."""
    durumlar = {'taslak', 'yayinda'} if karar == 'sil' and konu else {'taslak'}
    for k in reversed(kayitlar):
        if k['durum'] in durumlar and (not konu or k['konu'] == konu):
            k.update({'durum': 'yayinda', 'onay': 'kullanici'} if karar == 'yayinla' else {'durum': 'silindi'})
            return k
    return None


# ---------------------------------------------------------------- site
def gecerli(kayitlar, simdi):
    bugun = simdi.date().isoformat()
    return [k for k in kayitlar if k['durum'] == 'yayinda' and bugun <= k['bitis']]


def sayfaya_koy(h, sorular):
    """Soru-cevapları sayfanın 'Kısa cevaplar' bölümünün başına ve FAQPage verisine ekler; değişmediyse aynı metin döner."""
    if ISARET in h or '</main>' not in h:
        return h
    var = sayfa_metni(h)[1]
    yeni = [s for s in sorular if not any(ayni_soru(s['soru'], v) for v in var)]
    if not yeni:
        return h
    esc = lambda m: html_.escape(m, quote=True)
    blok = ISARET + ''.join(f"<h3>{esc(s['soru'])}</h3><p>{esc(s['cevap'])}</p>" for s in yeni)
    ogeler = [{'@type': 'Question', 'name': s['soru'], 'acceptedAnswer': {'@type': 'Answer', 'text': s['cevap']}} for s in yeni]
    dok = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e')
    konuldu = False

    def sema(m):
        nonlocal konuldu
        try:
            v = json.loads(m.group(2))
        except ValueError:
            return m.group(0)
        faq = next((d for d in (v.get('@graph') or [v]) if isinstance(d, dict) and d.get('@type') == 'FAQPage'), None) if isinstance(v, dict) else None
        if konuldu or not faq:
            return m.group(0)
        faq['mainEntity'] = ogeler + list(faq.get('mainEntity') or [])
        konuldu = True
        return m.group(1) + dok(v) + m.group(3)
    h = re.sub(r'(?s)(<script type="application/ld\+json">)(.*?)(</script>)', sema, h)
    ek = '' if konuldu else ('<script type="application/ld+json">' + dok({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': ogeler}) + '</script>')
    m = re.search(r'<h2[^>]*>Kısa cevaplar</h2>(?:</div>)?', h)
    if m:
        return h[:m.end()] + blok + ek + h[m.end():]
    son = h.rfind('</article></main>')
    son = son if son >= 0 else h.rfind('</main>')
    return h[:son] + f'<section class="bolum"><h2>Kısa cevaplar</h2>{blok}{ek}</section>' + h[son:]


def isle(docs, simdi, yol=ICERIK):
    """Yayındaki metinleri üretilmiş sayfalara koyar; {sayfa yolu: tarih} döndürür (site haritası için)."""
    sayfalar, sonuc = {}, {}
    for k in gecerli((_oku(yol) or {}).get('kayitlar') or [], simdi):
        if k['sayfa'] not in DURAGAN:
            sayfalar.setdefault(k['sayfa'], []).insert(0, k)      # yeni metin üstte
    for sayfa, liste in sayfalar.items():
        dosya = Path(docs) / sayfa / 'index.html'
        if not dosya.is_file():
            continue
        h = dosya.read_text(encoding='utf-8')
        yeni = sayfaya_koy(h, [s for k in liste for s in k['sorular']][:EN_COK_SAYFA])
        if yeni != h:
            dosya.write_text(yeni, encoding='utf-8')
            sonuc[sayfa] = max(k['tarih'] for k in liste)
    return sonuc


# ---------------------------------------------------------------- komutlar
def bildirim(k):
    sorular = '\n\n'.join(f"{s['soru']}\n{s['cevap']}" for s in k['sorular'])
    return {'title': f"Onayını bekleyen metin: {k['ad']}", 'click': ONAY_SAYFASI, 'dugme': 'Onay sayfası',
            'message': f"Sayfa: {SITE}{k['sayfa']}\n\n{sorular}"}


def main(arg):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    from site_uret import TR
    simdi = datetime.now(TR)
    if len(arg) == 2 and arg[0] in ('kaydet', 'al'):
        kayit, hatalar = denetle(_oku(arg[1]), _oku(ISTEK), simdi)
        for h in hatalar:
            print('Hata: ' + h)
        if hatalar:
            return 1
        if arg[0] == 'kaydet':
            _yaz(CIKTI, {'konu': kayit['konu'], 'bitis': kayit['bitis'], 'sorular': kayit['sorular'], 'neden': kayit['neden']})
            print(f"Tamam: {len(kayit['sorular'])} soru, {CIKTI.relative_to(ROOT).as_posix()}")
            return 0
        kayitlar = ekle((_oku(ICERIK) or {}).get('kayitlar') or [], kayit)
        _yaz(ICERIK, {'kayitlar': kayitlar})
        print(f"{kayitlar[-1]['konu']}: {kayitlar[-1]['durum']}")
        return 0
    if len(arg) in (2, 3) and arg[0] == 'karar' and arg[1] in ('yayinla', 'sil'):
        veri = _oku(ICERIK) or {'kayitlar': []}
        k = karar_ver(veri['kayitlar'], arg[1], arg[2] if len(arg) == 3 else None)
        if not k:
            print('Onay bekleyen metin yok.')
            return 1
        _yaz(ICERIK, veri)
        print(f"{k['konu']}: {k['durum']}")
        return 0
    if arg == ['bildir']:
        from kisisel_bildirim import kanal_adi, ntfy
        veri, konu = _oku(ICERIK) or {'kayitlar': []}, kanal_adi(os.environ.get('NTFY_KONU'))
        if not konu:
            print('::warning::NTFY_KONU yok ya da geçersiz; bildirim gönderilmedi.')
        for k in veri['kayitlar']:
            if k['durum'] == 'taslak' and not k.get('bildirildi') and konu:
                if ntfy(konu, bildirim(k)):
                    k['bildirildi'] = simdi.isoformat(timespec='seconds')
                    _yaz(ICERIK, veri)
                    print(f"{k['konu']}: bildirim gitti")
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
