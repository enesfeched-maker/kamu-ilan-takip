"""Generate crawlable public detail pages from the existing verified registry."""
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
import json as _json
try:
    BASE = _json.loads((ROOT / 'config.json').read_text(encoding='utf-8')).get('site_url') or 'https://kpsstercihi.com/'
except (OSError, ValueError):
    BASE = 'https://kpsstercihi.com/'
if not BASE.endswith('/'):
    BASE += '/'
TR = timezone(timedelta(hours=3))
KART_GENISLIK = 720
LOGO_BOYUT = 128
EN_COK_LOGO_INDIRME = 150
CSS_SURUM = 30
LOGO_SURUM = 2
ACIK_ZEMIN, KOYU_ZEMIN = '#F6F6F1', '#0D0E0C'
FORUM_SURUM = 23   # docs/forum.js + docs/forum.css önbellek sürümü
HESAP_SURUM = 6   # docs/hesap.js (üst çubuktaki hesap girişi) önbellek sürümü
ASISTAN_SURUM = 4   # docs/asistan.js + docs/asistan.css ('Soru sor' asistanı) önbellek sürümü
ANALIZ_SURUM = 4  # docs/a.js (çerezsiz ziyaret istatistiği, izne bağlı Google Analytics) önbellek sürümü
# <head> içinde, theme-color etiketinden sonra: kit-theme (elle seçim) > sistem koyu tercihi > gece 20:00-07:00 koyu > açık.
TEMA_BETIGI = ('<script>try{var r=document.documentElement,O=window.kitOto=function(){try{if(matchMedia("(prefers-color-scheme: dark)").matches)return!0}catch(e){}var h=new Date().getHours();return h>=20||h<7},K=window.kitKoyu=function(){var s;try{s=JSON.parse(localStorage.getItem("kit-theme"))}catch(e){}s=s&&s.t||s;return s==="dark"||s==="light"?s==="dark":O()},U=function(){if(window.kitTemaUygula)return window.kitTemaUygula();var d=K(),m=document.querySelector("meta[name=theme-color]");r.dataset.theme=d?"dark":"light";if(m)m.content=d?"' + KOYU_ZEMIN + '":"' + ACIK_ZEMIN + '"},C=function(){if((K()?"dark":"light")!==r.dataset.theme)U()};U();setInterval(C,3e5);try{matchMedia("(prefers-color-scheme: dark)").addEventListener("change",C)}catch(e){}}catch(e){document.documentElement.dataset.theme="light"}</script>')
TG_IKON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m21 4-18 7.2 6 2.3M21 4l-3 16-8.5-6.5M21 4 9.5 13.5v5.5l3-3.5"/></svg>'
SOHBET_IKON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12.5a7.5 7.5 0 0 1-11 6.6L4 20l1-4.3A7.5 7.5 0 1 1 20 12.5z"/></svg>'
KISI_IKON ='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5c1.2-3.6 4-5.5 7.5-5.5s6.3 1.9 7.5 5.5"/></svg>'


def esc(value):
    return html.escape(str(value or ''), quote=True)


def ikonlar(kok):
    """Sekme simgesi + iOS ana ekran simgesi + web uygulaması bildirimi."""
    v = LOGO_SURUM
    return (f'<link rel="icon" href="{kok}assets/logo-32.png?v={v}" type="image/png" sizes="32x32">'
            f'<link rel="icon" href="{kok}assets/logo-192.png?v={v}" type="image/png" sizes="192x192">'
            f'<link rel="apple-touch-icon" href="{kok}assets/logo-180.png?v={v}">'
            f'<link rel="manifest" href="{kok}manifest.webmanifest">')


KABUK_SURUM = 12
TG_DOLU = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21.5 3.6 2.9 10.8c-1.1.4-1.1 1.2-.2 1.5l4.8 1.5 1.8 5.6c.2.6.4.8.9.8.4 0 .6-.2.9-.4l2.4-2.3 4.9 3.6c.9.5 1.5.2 1.8-.8l3.2-15.1c.3-1.3-.5-1.9-1.4-1.6zM9 13.4l9.3-5.9c.4-.3.8-.1.5.2l-7.9 7.1-.3 3.4z"/></svg>'
HAMBURGER_IKON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>'
# Mobil menü düğmesi: iç sayfaların kendi betiğine bağlı kalmasın diye üst barın hemen ardından çalışır.
MENU_BETIGI = ('<script>(function(){var h=document.getElementById("tb"),b=document.getElementById("tb-ac");if(!h||!b)return;'
               'b.onclick=function(){var o=!h.classList.contains("acik");h.classList.toggle("acik",o);b.setAttribute("aria-expanded",String(o));'
               'b.setAttribute("aria-label",o?"Menüyü kapat":"Menüyü aç")}})()</script>')


def uygun_serit(kok):
    """Telefonda (menü kapalıyken) üst çubuğun altında tam genişlik "Bana Uygun İlanlar" şeridi; masaüstünde gizli (tasarim.css .tb-uygun).
    24 Kasım 2026: kullanıcı aracın menüde gizli kalmamasını istedi."""
    return (f'<a class="tb-uygun" href="{kok}nereye/" data-a="menu" data-a-x="Bana Uygun İlanlar (şerit)">Bana Uygun İlanlar'
            '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></a>')


# İlan sayfasında kanala tek içerik içi çağrı (22 Aralık 2026): ziyaretin çoğu ilan sayfasında bitiyor ve sayfada yalnız üst
# çubuktaki küçük düğme vardı; siteden kanala tıklama 6 haftada haftalık 514'ten 69'a inmişti. Ölçüm: tikla_hedef 'telegram|ilan'.
KANAL_KUTUSU = ('<aside class="kf-durt kf-kanal" aria-label="Telegram kanalı"><div class="kf-durt-yazi"><b>Yeni ilan çıkınca haberin olsun</b>'
                '<span>Yeni kamu ilanlarını ve yaklaşan son günleri Telegram kanalında paylaşıyoruz. Ücretsiz.</span></div>'
                f'<a href="https://t.me/kpsstercihi" target="_blank" rel="noopener" data-a="telegram" data-a-x="ilan">{TG_DOLU}Kanala katıl</a></aside>')


def ust_html(kok, aktif=''):
    """Ana sayfayla aynı ince koyu üst bar (docs/index.html .tb, docs/kabuk.css); bağlantılar `kok` göreli."""
    # Menüde 'Tercih Robotu' /puanlar/ aracına gider; veri dizini /kpss-taban-puanlari/ alt bilgideki 'KPSS taban puanları' bağlantısından ve robot sayfasındaki bağlantıdan erişilir (18 Kasım 2026: iki giriş aynı niyeti hedefliyordu).
    # Akademik menüden çıktı (Kasım 2026): aramadan gelenler için /akademik/ sayfası ve alt bilgi bağlantısı var.
    # Forum yeni bölüm olarak vurgulu (tb-yeni) ve "Yeni" rozetli gösterilir (Kasım 2026'da Katiplik'ten taşındı).
    # 'Bana Uygun İlanlar' /nereye/ aracına gider (puan + bölüm → başvurulabilecek ilanlar); menüde buton görünümlüdür (tb-cta).
    # 'Tercih Robotu' 24 Kasım 2026'da menüden kaldırılmıştı; 15 Aralık 2026'da KPSS-2026/2 tercihleri ve 'kpss tercih' aramasındaki düşüş için geri kondu.
    menu = [('İlanlar', f'{kok}#ilanlar', 'ilanlar'),
            ('Bana Uygun İlanlar', f'{kok}nereye/', 'nereye'),
            ('Tercih Robotu', f'{kok}puanlar/', 'puanlar'),
            ('Katiplik', f'{kok}katiplik/', 'katiplik'),
            ('Forum', f'{kok}forum/', 'forum'),
            ('Kaydedilenler', f'{kok}#kayitli', '')]

    def sinif(ad, a):
        s = (['aktif'] if a and a == aktif else []) + (['tb-yeni'] if ad == 'Forum' else []) + (['tb-cta'] if a == 'nereye' else [])
        return (f' class="{" ".join(s)}"' if s else '') + (' aria-current="page"' if a and a == aktif else '')

    def ek(ad):
        if ad == 'Kaydedilenler':
            return '<b class="tb-sayi" id="saved-count-m" hidden>0</b>'
        return '<b class="tb-rozet">Yeni</b>' if ad == 'Forum' else ''
    # ölçüm anahtarı eski adla kalır (4 Ara 2026 'Kayıtlı' → 'Kaydedilenler'): trafik karşılaştırması bozulmasın
    bagla = ''.join(f'<a href="{h}" data-a="menu" data-a-x="{"Kayıtlı" if ad == "Kaydedilenler" else ad}"{sinif(ad, a)}>{ad}{ek(ad)}</a>' for ad, h, a in menu)
    return (f'<header class="tb" id="tb"><div class="tb-ic"><a class="tb-marka" href="{kok}" aria-label="KPSS Tercihi ana sayfa">'
            f'<img src="{kok}assets/logo-96.webp?v={LOGO_SURUM}" alt="" width="34" height="34"><span>KPSS Tercihi</span></a>'
            f'<a class="tb-tg" href="https://t.me/kpsstercihi" target="_blank" rel="noopener" data-a="telegram" data-a-x="ust">{TG_DOLU}<span class="tam">Telegram\'a katıl</span><span class="kisa">Telegram</span></a>'
            f'<button type="button" class="tb-ac" id="tb-ac" aria-expanded="false" aria-controls="tb-nav" aria-label="Menüyü aç">{HAMBURGER_IKON}</button>'
            f'<nav class="tb-nav" id="tb-nav" aria-label="Ana menü">{bagla}<span class="tb-ayrac" aria-hidden="true"></span>'
            f'<a class="tb-ikon" href="{kok}?profil=1" aria-label="Profil">{KISI_IKON}<span class="tb-etiket">Profil</span></a>'
            f'<span class="tb-tema"><span class="tb-tema-et">Tema</span><button type="button" class="anahtar" id="theme" aria-pressed="false" aria-label="Koyu temaya geç"><span class="bulut"></span><span class="yildiz y1"></span><span class="yildiz y2"></span><span class="yildiz y3"></span><span class="top"></span></button></span>'
            f'</nav></div>{"" if aktif == "nereye" else uygun_serit(kok)}</header>{MENU_BETIGI}<script src="{kok}hesap.js?v={HESAP_SURUM}" data-f="{FORUM_SURUM}" defer></script><script src="{kok}asistan.js?v={ASISTAN_SURUM}" defer></script>')


REKLAM_BETIGI = '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8335827974832277" crossorigin="anonymous"></script>'


# Elle yerleştirilen AdSense birimleri (22 Kasım 2026): slot kimliği boşsa hiçbir reklam alanı basılmaz.
# Yerleşim kuralı: yalnız içeriğin akış aralarında; başlık, Başvur düğmesi ve ilk ekranın çevresinde, sabit/yüzen alan yok.
REKLAM_ISTEMCI = 'ca-pub-8335827974832277'
# 24 Kasım 2026: otomatik reklamlara dönüldü (elle birimlerde görünürlük %13, Sayfa RPM ₺27→₺21); eski kimlikler: sayfa 3230210595, akış 2506874605.
REKLAM_SLOT_SAYFA = ''   # ilan ayrıntı sayfası alanları
REKLAM_SLOT_AKIS = ''    # ana sayfa liste arası (docs/portal.js, #cards[data-rk-akis])


def reklam_alani(slot, ad):
    """Slot boşsa ''; doluysa etiketli, tek seferlik push yapan reklam birimi."""
    if not slot:
        return ''
    return (f'<div class="rk" data-rk="{esc(ad)}"><p class="rk-et">Reklam</p>'
            f'<ins class="adsbygoogle" style="display:block" data-ad-client="{REKLAM_ISTEMCI}" data-ad-slot="{esc(slot)}" '
            f'data-ad-format="auto" data-full-width-responsive="true"></ins>'
            f'<script>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script></div>')


# Sosyal hesaplar (12 Kasım 2026, kullanıcı onayıyla yayımlandı): alt bilgide bağlantı + Organization sameAs.
SOSYAL = (('Instagram', 'https://www.instagram.com/kpsstercihii/'), ('TikTok', 'https://www.tiktok.com/@kpsstercihi'), ('YouTube', 'https://www.youtube.com/@KPSSTercihii'))


def _sosyal_linkler():
    return ''.join(f'<a href="{u}" target="_blank" rel="noopener" data-a="sosyal" data-a-x="{ad.lower()}">{ad}</a>' for ad, u in SOSYAL)


def alt_html(kok, yil=None):
    """Ana sayfayla aynı koyu alt bilgi: marka, bağlantılar ve bağımsızlık notu."""
    yil = yil or datetime.now(TR).year
    return (f'<footer class="ab"><div class="ab-ic"><div class="ab-marka"><img src="{kok}assets/logo-96.webp?v={LOGO_SURUM}" alt="" width="36" height="36">'
            f'<div><strong>KPSS Tercihi</strong><span>Kamu ilanları, sade ve tek yerde</span></div></div>'
            f'<nav class="ab-linkler" aria-label="Alt bilgi"><a href="https://t.me/kpsstercihi" target="_blank" rel="noopener" data-a="telegram" data-a-x="alt">Telegram</a>{_sosyal_linkler()}<a href="{kok}katiplik/">Katiplik sınavı</a><a href="{kok}akademik/">Akademik ilanlar</a><a href="{kok}kpss-taban-puanlari/">KPSS taban puanları</a><a href="{kok}rehber/kpss-tercih/">KPSS tercih</a><a href="{kok}kamu-personel-alimi/">Kamu personel alımı</a><a href="{kok}nitelik-kodu/">Nitelik kodları</a><a href="{kok}rehber/">Rehberler</a><a href="{kok}analiz/">İstatistikler</a><a href="{kok}kurum/">Kurumlar</a><a href="{kok}il/">İller</a><a href="{kok}meslek/">Meslekler</a><a href="{kok}hakkimizda/">Hakkımızda</a><a href="{kok}iletisim/">İletişim</a><a href="{kok}gizlilik/">Gizlilik</a><a href="{kok}kullanim-kosullari/">Kullanım koşulları</a></nav>'
            f'<p class="ab-not">© <span id="yil">{yil}</span> KPSS Tercihi</p></div></footer>')


TITLE_SINIRI = 62   # 60'a inince '(Önlisans)'/'(Lisans)' gibi ayırt edici ekler düşüp başlıklar çakışıyor (15 Kasım 2026 denemesi)
ACIKLAMA_SINIRI = 160
VARSAYILAN_GORSEL = 'https://kpsstercihi.com/assets/logo-512.png'


_SONDA_KALMAZ = {'ve', 'veya', 'ile', 'ya', 'için'}   # kesilen başlık bağlaçla bitmesin ("… Öğretim Görevlisi ve")


def _sozcukte_kes(metin, sinir):
    kesik = metin[:sinir].rsplit(' ', 1)[0].rstrip(' ,;:-–—|')
    while ' ' in kesik and kesik.rsplit(' ', 1)[1].lower() in _SONDA_KALMAZ:
        kesik = kesik.rsplit(' ', 1)[0].rstrip(' ,;:-–—|')
    return kesik


EDITOR = 'KPSS Tercihi Editörlüğü'
_AYLAR = ('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')


def tarih_yazi(iso):
    """'2026-11-01' -> '1 Kasım 2026'."""
    yil, ay, gun = (int(x) for x in str(iso)[:10].split('-'))
    return f'{gun} {_AYLAR[ay - 1]} {yil}'


def kunye_html(kok, yayin=None, guncelleme=None):
    """Yazının görünür künyesi: kim hazırladı, ne zaman yayımlandı ve güncellendi (şemadaki tarihlerle aynı)."""
    parca = [f'<a href="{kok}hakkimizda/">{EDITOR}</a>']
    if yayin:
        parca.append(f'Yayın: {tarih_yazi(yayin)}')
    if guncelleme and guncelleme != yayin:
        parca.append(f'Güncelleme: {tarih_yazi(guncelleme)}')
    return '<p class="muted kunye">' + ' · '.join(parca) + '</p>'


def kurulus_ld(base):
    """Hakkımızda ve İletişim sayfalarındaki yayıncı kimliği (schema.org Organization)."""
    return {'@type': 'Organization', '@id': base + '#org', 'name': 'KPSS Tercihi', 'url': base,   # ana sayfadaki kuruluşla aynı kimlik (tek varlık)
            'logo': VARSAYILAN_GORSEL, 'email': 'iletisim@kpsstercihi.com', 'sameAs': ['https://t.me/kpsstercihi'] + [u for _, u in SOSYAL]}


def cumlede_bitir(metin):
    """Kaynakta '…' ile kesilmiş metni son tam cümlede bitirir; tam cümle yoksa metne dokunmaz."""
    metin = (metin or '').rstrip()
    if not metin.endswith(('…', '...')):
        return metin
    govde = metin.rstrip('.… ')
    son = max(govde.rfind('. '), govde.rfind('! '), govde.rfind('? '))
    return govde[:son + 1] if son >= 40 else metin


def kisa_baslik(baslik):
    """Arama sonucunda kesilmeyen başlık: sınırı aşınca önce marka eki, sonra sondaki sözcükler atılır."""
    if len(baslik) <= TITLE_SINIRI:
        return baslik
    govde = re.sub(r'\s+[|—–-]\s+(?:Kamu İlanları|KPSS Tercihi).*$', '', baslik)
    return govde if len(govde) <= TITLE_SINIRI else _sozcukte_kes(govde, TITLE_SINIRI)


def kisa_aciklama(aciklama):
    """Sınırı aşan açıklama son tam cümlede biter; yeterince uzun tam cümle yoksa sözcükte kesilip '…' alır."""
    if len(aciklama) <= ACIKLAMA_SINIRI:
        return aciklama
    sonlar = [m.end() for m in re.finditer(r'[a-zçğıöşü0-9)%]{2}[.!?](?=\s+[A-ZÇĞİÖŞÜ“])', aciklama[:ACIKLAMA_SINIRI + 2]) if m.end() <= ACIKLAMA_SINIRI]
    if sonlar and sonlar[-1] >= 80:
        return aciklama[:sonlar[-1]]
    return _sozcukte_kes(aciklama, ACIKLAMA_SINIRI - 1) + '…'


def varsayilan_gorsel(ek_head):
    """Kendi kart görseli olmayan sayfalar paylaşılınca da logo ve kart görünsün."""
    if 'og:image' in (ek_head or ''):
        return ''
    return f'<meta property="og:image" content="{VARSAYILAN_GORSEL}"><meta name="twitter:card" content="summary"><meta name="twitter:image" content="{VARSAYILAN_GORSEL}">'


def sayfa_basi(baslik, aciklama, canonical, kok, og_tur='website', ek_head='', og_baslik=None):
    """<!doctype> … <body> açılışına kadar ortak kısım (kurum ve ilan sayfaları).
    Reklam betiği yalnız dizinlenen sayfalara girer: noindex sayfa gerçek içerik sayılmaz (AdSense, 1 Kasım 2026)."""
    reklam = '' if 'noindex' in (ek_head or '') else REKLAM_BETIGI
    ozet = kisa_aciklama(aciklama)
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="google-adsense-account" content="ca-pub-8335827974832277">{reklam}'
            f'<meta name="theme-color" content="{ACIK_ZEMIN}"><meta name="color-scheme" content="light dark">{TEMA_BETIGI}'
            f'<title>{esc(kisa_baslik(baslik))}</title><meta name="description" content="{esc(ozet)}"><link rel="canonical" href="{canonical}">'
            f'<meta property="og:title" content="{esc(og_baslik or baslik)}"><meta property="og:description" content="{esc(ozet)}"><meta property="og:type" content="{og_tur}"><meta property="og:site_name" content="KPSS Tercihi"><meta property="og:locale" content="tr_TR">{ek_head}{"" if og_tur == "article" else varsayilan_gorsel(ek_head)}'
            f'<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;display=swap">'
            f'<link rel="stylesheet" href="{kok}sayfa.css?v={CSS_SURUM}"><link rel="stylesheet" href="{kok}kabuk.css?v={KABUK_SURUM}">{ikonlar(kok)}<script src="{kok}a.js?v={ANALIZ_SURUM}" defer></script><script src="{kok}sayfa.js?v={CSS_SURUM}" defer></script>'
            f'{ORTAK_HEAD}</head>')


# 15 Kasım 2026 SEO denetimi: yönlendiren adres politikası (sunucu başlığı GitHub Pages'te verilemiyor), yeni ilan akışı
# ve ilan bağlantılarının üzerine gelince önceden yüklenmesi (Speculation Rules; yalnız prefetch, reklam sayfası önceden çalışmaz).
# Kasım 2026 yeni tasarım: "okuma masası" katmanı (docs/tasarim.css) ve keşif betiği (docs/kesfet.js; benzer ilanlar,
# sıradaki ilan, topluluk şeridi). Kök göreli: site alan adının kökünde yayımlanır; her sayfada en son yüklenir.
TASARIM_SURUM = 14
TASARIM_HEAD = (f'<link rel="stylesheet" href="/tasarim.css?v={TASARIM_SURUM}">'
                f'<script src="/kesfet.js?v={TASARIM_SURUM}" defer></script>')
ORTAK_HEAD = ('<meta name="referrer" content="strict-origin-when-cross-origin">'
              '<meta name="p:domain_verify" content="9d3e3e64658ae8d07868c092d85eb947">'   # Pinterest alan adı doğrulaması (25 Kasım 2026)
              '<link rel="alternate" type="application/rss+xml" title="KPSS Tercihi: yeni kamu ilanları" href="https://kpsstercihi.com/rss.xml">'
              '<script type="speculationrules">{"prefetch":[{"source":"document","where":{"selector_matches":"a[href*=\u0027ilan/\u0027]"},"eagerness":"moderate"}]}</script>'
              f'{TASARIM_HEAD}')


def ilk_gorsel_hemen(html):
    """<main> içindeki ilk görsel tembel yüklenmesin (ekranın üstünde; LCP adayı)."""
    bas = html.find('<main')
    img = html.find('<img', bas) if bas >= 0 else -1
    if img < 0:
        return html
    son = html.find('>', img)
    return html[:img] + html[img:son].replace(' loading="lazy"', '') + html[son:]


def _kurum_bloklari(item, gorsel, logo_html):
    """(hero kurum bağlantısı, breadcrumb parçası, yan kart) — kurum sayfasına tek bağlantı."""
    from kurum_sayfasi import kurum_adi, kurum_slug
    ad = esc(kurum_adi(item.get('kurum')))
    if not (item.get('kurum') or '').strip():
        return f'<div class="detail-org">{logo_html}<p>Kurum belirtilmemiş</p></div>', '', ''
    slug = (gorsel or {}).get('kurum_slug') or kurum_slug(item['kurum'])
    n = (gorsel or {}).get('kurum_sayisi') or 1
    href = f'../../kurum/{esc(slug)}/'
    etiket = f'Bu kurumun tüm ilanları ({n})' if n > 1 else 'Kurum sayfası'
    hero = (f'<a class="kurum-link" href="{href}" title="{ad} — kurumun tüm ilanları">{logo_html}'
            f'<span><b>{ad}</b><span class="more">{etiket} <i aria-hidden="true">→</i></span></span></a>')
    kirinti = f'<span aria-hidden="true">/</span><a href="{href}">{ad}</a>'
    yan = (f'<a class="aside-kurum" href="{href}">{logo_html}<span><b>{ad}</b>'
           f'<span class="more">{f"Diğer {n - 1} ilanını gör" if n > 1 else "Kurum sayfasını gör"} →</span></span></a>')
    return hero, kirinti, yan


def sayfa_kabugu(baslik, aciklama, canonical, icerik, govde_sinifi='', og_baslik=None, ek_head=''):
    """Kurum sayfaları için ortak iskelet (ilan sayfasıyla aynı üst/alt bölüm)."""
    kok = '../../'
    return (sayfa_basi(baslik, aciklama, canonical, kok, ek_head=ek_head, og_baslik=og_baslik)
            + f'<body class="{govde_sinifi}"><a class="skip" href="#icerik">İçeriğe geç</a>{ust_html(kok)}{ilk_gorsel_hemen(icerik)}{alt_html(kok)}'
              f'<noscript><div class="not wrap">Bazı özellikler (kaydetme, kalan gün) için JavaScript gerekir.</div></noscript></body></html>')


def _virgul(n, k=1):
    return f'{n:.{k}f}'.replace('.', ',')


_KOSUL_ETIKET = {'Belgedeki kadro koşullarından alıntı': 'Genel koşul', 'Belgede belirtilen koşullar': 'Genel koşul',
                 'Sınav puanı koşulu · kadroya göre muafiyetler için belgeyi inceleyin': 'KPSS puanı', 'Sınav puanı koşulu': 'KPSS puanı'}
# PDF tablosu düz metne dökülünce sütunlar birbirine karışır (başlık sözcükleri, BP01 gibi kodlar, "4birinden").
_KARISIK_RE = re.compile(r'\b[A-ZÇĞİÖŞÜ]{2,4}\d{2,3}\b|\d[a-zçğıöşü]{3,}')
_TABLO_BASLIK_RE = re.compile(r'\b(?:Ünvan|Unvanı|Kodu|Cinsiyet|Aranan Nitelikler|Sıra No|Adet)\b')


def _kosul_temiz(metin):
    """Koşul metnini sadeleştirir; sütunları karışmış (okunmaz) metinde '' döner."""
    from metin_onar import onar
    metin = onar(re.sub(r'\s+', ' ', metin or '').strip()) or ''
    if not metin or _KARISIK_RE.search(metin) or len(_TABLO_BASLIK_RE.findall(metin)) >= 2:
        return ''
    metin = re.sub(r'^(?:\d{1,2}[).-]|[a-zçğ]\))\s*', '', metin)
    return metin[:1].upper() + metin[1:]


def _kosul_html(metin):
    """a) b) c) maddelerini alt alta yazar."""
    return re.sub(r'\s(?=[a-zçğ]\)\s)', '<br>', esc(metin))


def _kadro_tablosu(item, kosulsuz=False):
    """Kadro / kontenjan tablosu (kadro adıyla eşleşen koşul metni aynı satırda) ve eşleşmeyen koşullar için ikinci tablo.
    HTML bölümü döner (başlıkla birlikte); gösterilecek bir şey yoksa boş metin."""
    import kurum_sayfasi as ks
    from siniflandir import kucuk
    kadrolar = ks.kadrolar(item)
    sartlar = [dict(s) for s in item.get('sartlar') or []]
    if not kadrolar and not sartlar:
        return ''
    def sinirli(kisa, uzun):
        return bool(kisa) and re.search(r'(?<!\w)' + re.escape(kisa) + r'(?!\w)', uzun) is not None
    if kosulsuz:  # koşullar ayrıca (PDF'ten madde madde) gösterilecek: yalnız kadro / kontenjan
        sartlar = []
    satirlar, kullanilan = [], set()
    satir_sart = [re.fullmatch(r'(.+?) · (\d+) kadro', s.get('kadro') or '') for s in sartlar]
    if sum(1 for m in satir_sart if m) >= 2:   # ÇŞB tablosu: her satır ayrı kadro (aynı unvanlı satırlar birleşip kontenjan şaşmasın)
        kadrolar = []
        kullanilan = {n for n, m in enumerate(satir_sart) if m}
        satirlar = [(m.group(1), int(m.group(2)), _kosul_temiz(s.get('metin'))) for m, s in zip(satir_sart, sartlar) if m]
    for adet, ad in ([] if satirlar else kadrolar):
        a, secilen = kucuk(ad), None
        bos = [(n, kucuk(s.get('kadro') or '')) for n, s in enumerate(sartlar) if n not in kullanilan]
        secilen = next((n for n, b in bos if a and a == b), None)
        if secilen is None:
            secilen = next((n for n, b in bos if sinirli(a, b) or sinirli(b, a)), None)
        metin = ''
        if secilen is not None:
            kullanilan.add(secilen)
            metin = _kosul_temiz(sartlar[secilen].get('metin'))
        satirlar.append((ad, adet, metin))
    kalan, gorulen = [], {m for _, _, m in satirlar if m}
    for n, s in enumerate(sartlar):   # aynı koşul metni (üst tabloda ya da önceki satırda) bir kez gösterilir
        m = _kosul_temiz(s.get('metin')) if n not in kullanilan else ''
        if m and m not in gorulen:
            gorulen.add(m)
            kalan.append({'kadro': _KOSUL_ETIKET.get(s.get('kadro'), s.get('kadro')), 'metin': m})
    html_ = ''
    if satirlar:
        kosullu = any(m for _, _, m in satirlar)
        govde = ''.join(
            f'<tr><td>{esc(ad)}</td><td class="sayi" data-et="Kontenjan">{esc(ks.SAYI_YAZ(adet) if adet else "—")}</td>'
            + (f'<td data-et="Koşullar">{_kosul_html(metin) if metin else "Resmî ilandan kontrol et"}</td>' if kosullu else '') + '</tr>'
            for ad, adet, metin in satirlar)
        baslik = '<th scope="col">Kadro</th><th scope="col" class="sayi">Kontenjan</th>' + ('<th scope="col">Başvuru koşulları</th>' if kosullu else '')
        html_ += (f'<h2>{"Kadro ve başvuru koşulları" if kosullu else "Kadro ve kontenjan"}</h2>'
                  f'<div class="tablo-kap"><table class="ktablo"><thead><tr>{baslik}</tr></thead><tbody>{govde}</tbody></table></div>')
    if kalan:
        govde = ''.join(f'<tr><td>{esc(s.get("kadro") or "Genel")}</td><td>{_kosul_html(s["metin"])}</td></tr>' for s in kalan)
        html_ += (f'<h{"3" if satirlar else "2"} class="alt-h">Başvuru koşullarından seçmeler</h{"3" if satirlar else "2"}>'
                  f'<div class="tablo-kap"><table class="ktablo"><thead><tr><th scope="col">Konu</th><th scope="col">Koşul</th></tr></thead><tbody>{govde}</tbody></table></div>')
    return html_

BELGE_KLASORU = Path(__file__).resolve().parents[1] / 'docs' / 'belgeler' / 'sbb'


def _pdf_kadrolari(item):
    """İlan belgesinin (SBB PDF kopyası) kadro tablosu satırları; belge yoksa ya da tablo okunamazsa ()."""
    sha = str(item.get('belge_sha256') or '')
    if not re.fullmatch(r'[a-f0-9]{64}', sha) or not (BELGE_KLASORU / f'{sha}.pdf').is_file():
        return ()
    import pdf_tablo
    return pdf_tablo.tablo_oku(str(BELGE_KLASORU / f'{sha}.pdf'))


def _unvan_duzgun(ad):
    ad = re.sub(r'^\d{6,}\s*[-–]\s*', '', ad or '')   # Kariyer Kapısı pozisyon kodu: '20260311 - Hemşire (Lisans)'
    return _duzgun(ad) if ad.upper() == ad else ad


KK_OGRENIM = {'lisans': 'Lisans', 'onlisans': 'Önlisans', 'ortaogretim': 'Ortaöğretim'}
KK_ACIK = 2   # bu kadar kadroya dek kartlar açık durur; fazlasında yalnız ünvan, mezuniyet ve kişi sayısı görünür, dokununca açılır


def _kart_duzeyi(metinler, turler=()):
    """Kadronun mezuniyet düzeyleri: KPSS puan türünden, yoksa şart metninden (sıra: lisans, önlisans, ortaöğretim)."""
    import csb_ek
    bulunan = {csb_ek.PT_DUZEY[t] for t in turler if t in csb_ek.PT_DUZEY} or set(csb_ek.ogrenim(' '.join(metinler), ''))
    return [d for d in KK_OGRENIM if d in bulunan]


def _kk_kartlari(kartlar):
    """[(ünvan, kişi, [düzey], gövde, [(etiket, değer)])] → kart listesi. Çok kadroda kapalı satırlar (23 Aralık 2026: 44 kadrolu ilan
    15 telefon ekranı sürüyordu); data-og ile kesfet.js seçilen mezuniyeti üste alır."""
    kapali, html_ = len(kartlar) > KK_ACIK, ''
    for unvan, adet, duzey, govde, alt in kartlar:
        og = f' data-og="{" ".join(duzey)}"' if duzey else ''
        if duzey and not kapali:
            alt = [('Mezuniyet', ' / '.join(KK_OGRENIM[d] for d in duzey))] + alt
        ic = govde + (f'<div class="kk-alt">{"".join(f"<span><em>{esc(e)}</em> {esc(v)}</span>" for e, v in alt)}</div>' if alt else '')
        bas = (f'<strong>{esc(unvan)}</strong>' + (f'<span class="kk-og">{esc(" / ".join(KK_OGRENIM[d] for d in duzey))}</span>' if duzey and kapali else '')
               + (f'<span class="kk-adet">{adet} kişi</span>' if adet else ''))
        html_ += (f'<details class="kk"{og}><summary class="kk-bas">{bas}</summary>{ic}</details>' if kapali and ic
                  else f'<div class="kk"{og}><div class="kk-bas">{bas}</div>{ic}</div>')
    return f'<div class="kk-liste">{html_}</div>'


def _kadro_kartlari(item, satirlar, belge):
    """PDF tablosundan kadro kartları: ünvan + kişi sayısı, nitelikler madde madde, KPSS türü/taban, cinsiyet;
    altta tüm kadrolar için ortak koşullar ve resmî belge bağlantısı."""
    import pdf_tablo
    kartlar = []
    for s in satirlar:
        alt = []
        if s['tur'] or s['taban']:
            kpss = ', '.join(s['tur']) + (' · ' if s['tur'] and s['taban'] else '') + (f'en az {s["taban"]} puan' if s['taban'] else '')
            alt.append(('KPSS', kpss))
        if s['cinsiyet']:
            alt.append(('Cinsiyet', s['cinsiyet']))
        maddeler = ''.join(f'<li>{esc(sade_madde(m))}</li>' for m in s['nitelik'] if sade_madde(m))
        kartlar.append((_unvan_duzgun(s['unvan']), s['adet'], _kart_duzeyi(s['nitelik'], s['tur'] or ()), f'<ul>{maddeler}</ul>' if maddeler else '', alt))
    metin = ' '.join(str(x.get('metin') or '') for x in item.get('sartlar') or []) + ' ' + str(item.get('ozet') or '')
    ortak = ''.join(f'<li>{esc(x)}</li>' for x in pdf_tablo.ortak_kosullar(metin))
    baglanti = (f'<li>Genel şartların tamamı ve istenen belgeler: <a class="yazi-link" href="{esc(belge)}" target="_blank" '
                f'rel="noopener noreferrer">resmî ilan belgesi (PDF) ↗</a></li>') if belge else ''
    return (f'<h2>Kadrolar ve başvuru koşulları</h2>{_kk_kartlari(kartlar)}'
            + (f'<div class="kk-ortak"><h3>Tüm kadrolar için</h3><ul>{ortak}{baglanti}</ul></div>' if ortak or baglanti else ''))


def _yz_kadro_kartlari(item, belge):
    """Gemini kayıtları: kadro kartı başına ünvan, kişi, kısa koşullar, öğrenim/KPSS/il; altta tüm kadrolar için."""
    kartlar = []
    for k in item['yz_kadrolar']:
        alt = []
        kpss = ' · '.join(x for x in (k.get('puan_turu') or '', f'en az {k["en_dusuk_puan"]:g} puan' if isinstance(k.get('en_dusuk_puan'), (int, float)) else '') if x)
        if kpss:
            alt.append(('KPSS', kpss))
        if k.get('il'):
            alt.append(('İl', k['il']))
        maddeler = ''.join(f'<li>{esc(m)}</li>' for m in k.get('kosullar') or [])
        kartlar.append((k['unvan'], k.get('adet'), [k['ogrenim']] if k.get('ogrenim') in KK_OGRENIM else [], f'<ul>{maddeler}</ul>' if maddeler else '', alt))
    ortak = ''.join(f'<li>{esc(m)}</li>' for m in item.get('yz_ortak') or [])
    baglanti = (f'<li>Genel şartların tamamı ve istenen belgeler: <a class="yazi-link" href="{esc(belge)}" target="_blank" '
                f'rel="noopener noreferrer">resmî ilan ↗</a></li>') if belge else ''
    return (f'<h2>Kadrolar ve başvuru koşulları</h2>{_kk_kartlari(kartlar)}'
            + (f'<div class="kk-ortak"><h3>Tüm kadrolar için</h3><ul>{ortak}{baglanti}</ul></div>' if ortak or baglanti else ''))


def sade_madde(m):
    """Şart maddesini okunur kısalığa indirir (12 Ekim 2026 kullanıcı kararı: kişi baktığı anda anlamalı):
    'ÖSYM tarafından 2025 ve 2026 yılında yapılan … KPSS P3 puan türünde en az 60 (altmış) puan almış olmak' -> '2025-2026 KPSS P3
    en az 60 puan almış olmak'; '10/6/2004 tarihli ve 5188 sayılı … Kanun'un 10 uncu maddesinde belirtilen şartlar ile' gibi mevzuat
    öncülleri ve '(Ancak …)' gibi uzun parantez açıklamaları atılır; '60 (altmış)' -> '60'; sondaki virgül nokta olur."""
    from metin_onar import onar
    m = onar(re.sub(r'\s+', ' ', str(m or '')).strip()) or ''
    puan = re.search(r'KPSS\)?\s*(?:\(\w\)\s*grubu\s*)?(P\s?\d{1,3})\b.*?en az\s*(\d{2,3})', m)
    if puan and re.search(r'puan\w*\s+(?:almış|sahip)', m) and len(m) > 50:
        yillar = sorted(set(re.findall(r'\b(20\d\d)\b', m)))
        yil = (yillar[0] if len(yillar) == 1 else f'{yillar[0]}-{yillar[-1]}') + ' ' if yillar else ''
        return f'{yil}KPSS {puan.group(1).replace(" ", "")} en az {puan.group(2)} puan almış olmak.'
    m = re.sub(r'^\d{1,2}[./]\d{1,2}[./]\d{4}\s+tarihli\s+ve\s+\d+\s+sayılı\s+.*?(?:belirtilen|belirtilen|belirtiler)\s+şartlar\s+ile\s+', '', m)
    m = re.sub(r'\s*\([^()]{80,}\)?\s*$', '', m)   # sondaki uzun parantez açıklaması (belge yükleme, istisna notu)
    m = re.sub(r'(?<=\.)\s+Ancak\s.{120,}$', '', m)   # uzun istisna cümlesi ('Ancak … kabul edilir.') ayrıntısı resmî ilanda
    m = re.sub(r'\s*(?:,\s*)?(?:ya da|veya)\s+(?:buna|bunlara)\s+denkliği\s+Yükseköğretim\s+Kurulunca\s+kabul\s+edilmiş\s+yurt\s?dışındaki\s+'
               r'Yükseköğretim\s+Kurumlarından', '', m)   # her ilanda geçen YÖK denklik kalıbı
    m = re.sub(r'\bmezun\s+mezun', 'mezun', m)
    m = re.sub(r'(\d+)\s*\((?:[a-zçğıöşü]+)\)', r'\1', m)
    m = m.replace('“', '').replace('”', '').replace('"', '')
    m = re.sub(r'[,;]\s*$', '.', m.strip())
    if m and m[-1] not in '.!?)':
        m += '.'
    return m[:1].upper() + m[1:] if m else m


def _bolum_html(bolumler, gorunen=6):
    """Başlıklı koşul bölümleri: [[başlık, [madde]]]. İlk `gorunen` madde açık, kalanı 'Tamamını göster' altında katlanır
    (kısa listede katlama yapılmaz). 'Tercihen' bölümleri zorunlu şartlardan ayrı işaretlenir."""
    # Önce kadroya özgü şartlar, sonra tercih nedenleri, en son herkese uyan genel şartlar (Türk vatandaşı olmak …):
    # okuyan kişi asıl eleyici şartı ilk bakışta görsün.
    def sira(b):
        return 2 if re.search(r'(?i)genel\s+(?:şart|koşul)', b or '') and not re.search(r'(?i)özel|ozel', b or '') else 1 if re.match(r'(?i)\W*tercih', b or '') or re.search(r'(?i)tercih nedenleri', b or '') else 0
    bolumler = sorted(bolumler, key=lambda bm: sira(bm[0]))
    duz = [(b, m) for b, ms in bolumler for m in ms if sade_madde(m)]
    if len(duz) <= gorunen + 2:
        gorunen = len(duz)

    def yaz(parca, onceki=None):
        html_, acik = '', None
        for b, m in parca:
            if b != acik:
                if acik is not None:
                    html_ += '</ul>'
                tercih = sira(b) == 1
                html_ += (f'<p class="kk-bb{" kk-tercih" if tercih else ""}">{esc(b)}</p>' if b and b != onceki else '') + '<ul>'
                acik, onceki = b, None
            html_ += f'<li>{esc(sade_madde(m))}</li>'
        return html_ + ('</ul>' if acik is not None else '')
    ilk, kalan = duz[:gorunen], duz[gorunen:]
    html_ = yaz(ilk)
    if kalan:
        html_ += (f'<details class="sb-devam"><summary>Tamamını göster ({len(kalan)} madde daha)</summary>'
                  f'{yaz(kalan, ilk[-1][0] if ilk else None)}</details>')
    return html_


def _kk_kadro_kartlari(kadrolar, kaynak, ortak=None):
    """Kariyer Kapısı kadro ayrıntısından kadro kartları (PDF kartlarıyla aynı görünüm): ünvan + kişi sayısı, kadroya özgü
    koşullar başlıklı bölümler hâlinde, altta öğrenim, görev yeri (il başına kişi), sınav usulü. Tüm kadrolarda aynı olan
    koşullar (`ortak`) kartların altında bir kez gösterilir. Aynı ünvan ve aynı şartlı il grupları tek kartta birleşir."""
    gruplar = {}
    for k in kadrolar:
        bolumler = k.get('bolumler') or ([['', list(k['maddeler'])]] if k.get('maddeler') else [])
        # 'Kıdemli Sistem Uzmanı (2 Kişi - Tam Zamanlı, Aylık Brüt … 4 Katına Kadar)': kişi sayısı rozette, çalışma biçimi ayrı satırda
        unvan, calisma = k['unvan'], ''
        m = re.search(r'\s*\(\s*\d+\s*(?:\([^)]*\)\s*)?ki[şs]i\b([^()]*)\)\s*$', unvan, re.I)
        if m:
            unvan, calisma = unvan[:m.start()].strip(), m.group(1).strip(' -–,')
        anahtar = (unvan, calisma, json.dumps(bolumler, ensure_ascii=False))
        g = gruplar.setdefault(anahtar, {'unvan': unvan, 'adet': 0, 'iller': {}, 'ogrenim': k.get('ogrenim'),
                                         'sinav': k.get('sinav'), 'bolumler': bolumler, 'calisma': calisma})
        g['adet'] += k.get('adet') or 0
        for il in k.get('iller') or []:
            g['iller'][il] = g['iller'].get(il, 0) + (k.get('adet') or 0)
    kartlar = []
    for g in sorted(gruplar.values(), key=lambda g: -g['adet']):
        alt = []
        if g['iller']:
            yer = ' · '.join(f'{_unvan_duzgun(il)} {n}' if len(g['iller']) > 1 and n else _unvan_duzgun(il) for il, n in g['iller'].items())
            alt.append(('Görev yeri', yer))
        if g['sinav']:
            alt.append(('Sınav', g['sinav']))
        if g['calisma']:
            alt.append(('Çalışma', g['calisma']))
        maddeler = _bolum_html(g['bolumler'])
        kartlar.append((_unvan_duzgun(g['unvan']), g['adet'], [g['ogrenim']] if g['ogrenim'] in KK_OGRENIM else [],
                        maddeler if maddeler else '' if ortak else '<p class="kk-yok">Şartlar için resmî ilana bak.</p>', alt))
    baglanti = (f'<p class="sb-kaynak">Başvuru belgeleri ve şartların tamamı: <a class="yazi-link" href="{esc(kaynak)}" target="_blank" '
                f'rel="noopener noreferrer">resmî ilan ↗</a></p>') if kaynak else ''
    ortak_html = _bolum_html(ortak or [], 8)
    tek = len(gruplar) == 1
    return (f'<h2>{"Başvuru koşulları" if tek and not ortak else "Kadrolar ve başvuru koşulları"}</h2>{_kk_kartlari(kartlar)}'
            + (f'<div class="kk-ortak"><h3>Tüm kadrolar için ortak koşullar</h3>{ortak_html}</div>' if ortak_html else '')
            + baglanti)


def _pdf_sart_bolumleri(item):
    """Tablosuz ilan belgesindeki şart bölümleri (pdf_tablo.sart_bolumleri); belge yoksa ()."""
    sha = str(item.get('belge_sha256') or '')
    if not re.fullmatch(r'[a-f0-9]{64}', sha) or not (BELGE_KLASORU / f'{sha}.pdf').is_file():
        return ()
    import pdf_tablo
    return pdf_tablo.sart_bolumleri(str(BELGE_KLASORU / f'{sha}.pdf'))


def _sart_bolumleri_html(bolumler, belge, gorunen=10):
    """Başvuru şartları: her bölüm başlıklı madde listesi; pozisyon adları kalın ara başlık; uzun liste katlanır."""
    from metin_onar import onar

    def li(metin, alt):
        metin = onar(metin)
        if not metin:
            return ''
        return f'<li class="sb-alt">{esc(metin)}</li>' if alt else f'<li>{esc(metin)}</li>'
    govde = ''
    for ad, maddeler in bolumler:
        ilk, kalan = maddeler[:gorunen], maddeler[gorunen:]
        if len(kalan) <= 2:
            ilk, kalan = maddeler, ()
        govde += f'<div class="sb"><h3>{esc(ad)}</h3><ul>{"".join(li(m, a) for m, a in ilk)}</ul>'
        if kalan:
            n = sum(not a for _, a in kalan)
            govde += (f'<details class="sb-devam"><summary>Tamamını göster ({n} madde daha)</summary>'
                      f'<ul>{"".join(li(m, a) for m, a in kalan)}</ul></details>')
        govde += '</div>'
    baglanti = (f'<p class="sb-kaynak">Başvuru belgeleri ve şartların tamamı: <a class="yazi-link" href="{esc(belge)}" '
                f'target="_blank" rel="noopener noreferrer">resmî ilan belgesi (PDF) ↗</a></p>') if belge else ''
    return f'<h2>Başvuru şartları</h2>{govde}{baglanti}'


def _kopya_notlari(kopya):
    """(ikincil kayıt için üst not, birincil kayıt için kaynak satırı) — kopya: kopya.sayfa_bilgisi() çıktısı ya da None."""
    if not kopya:
        return '', ''
    if kopya.get('rol') == 'duzeltme':
        return (f'<p class="not uyari"><strong>Bu bir düzeltme duyurusudur.</strong> '
                f'<a class="yazi-link" href="../{esc(kopya["birincil"])}/">Düzeltilen ilanın güncel sayfası →</a></p>'), ''
    if kopya.get('rol') == 'ikincil':
        return (f'<p class="not kopya-not"><strong>Bu ilan başka bir kaynakta da yayımlandı.</strong> '
                f'<a class="yazi-link" href="../{esc(kopya["birincil"])}/">Bu ilanın daha ayrıntılı kaydı →</a></p>'), ''
    adlar = kopya.get('adlar') or []
    baglar = ', '.join(f'<a href="{esc(h)}" target="_blank" rel="noopener noreferrer">{esc(a)} ↗</a>' if h else esc(a) for a, h in kopya.get('baglantilar') or [])
    if len(adlar) < 2 or not baglar:
        return '', ''
    return '', f'<p class="d-kaynaklar">Bu ilan {len(adlar)} kaynakta yayımlandı: {baglar}</p>'


_DUZELTME_BASLIK = {'tarih': 'Başvuru tarihi değişti', 'basvuru': 'Başvuru şekli değişti'}


def _silinen_csb_eki(item, simdi=None):
    """ÇŞB duyurusunun sayfası silinmiş sayılıyorsa açık kalan ilan belgesi; yoksa None."""
    from csb_kaynak import ilan_eki, sayfasi_silinir
    return ilan_eki(item) if str(item.get('link') or '').startswith('https://yerelyonetimler.csb.gov.tr/') and sayfasi_silinir(item, simdi) else None


def _duzeltme_kutusu(item, simdi=None):
    """Orijinal ilan sayfasında düzeltme uyarısı (duzeltme.uygula): ne değişti + resmî metindeki yeni hâl + resmî duyuru."""
    from urllib.parse import urlparse
    from csb_kaynak import EK_ADRESI, sayfasi_silinir
    kutular = ''
    for d in item.get('duzeltmeler') or []:
        baslik = _DUZELTME_BASLIK.get(d.get('tur'), 'Bu ilanda düzeltme yapıldı')
        satir = f'<strong>⚠️ {esc(baslik)}.</strong>'
        if d.get('yeni_son_tarih'):
            try:
                y = datetime.fromisoformat(d['yeni_son_tarih'])
                satir += f' Yeni son başvuru: <strong>{y.strftime("%d.%m.%Y")}</strong>.'
            except ValueError:
                pass
        if d.get('cumle'):
            satir += f' <span class="muted">“{esc(d["cumle"])}”</span>'
        link = str(d.get('link') or '')
        if link.startswith('https://yerelyonetimler.csb.gov.tr/') and (sayfasi_silinir(item, simdi) or sayfasi_silinir({'yayim_tarihi': d.get('tarih')}, simdi)):
            ek = str(d.get('belge') or '')
            if EK_ADRESI.match(ek):
                satir += f' <a class="yazi-link" href="{esc(ek)}" target="_blank" rel="noopener noreferrer">Resmî düzeltme ↗</a>'
            link = ''
        u = urlparse(link)
        if u.scheme == 'https' and u.hostname in {'kariyerkapisi.gov.tr', 'kamuilan.sbb.gov.tr', 'www.iskur.gov.tr', 'iskur.gov.tr', 'yerelyonetimler.csb.gov.tr','www.ogm.gov.tr','pgm.ktb.gov.tr','pdb.marmara.edu.tr'}:
            satir += f' <a class="yazi-link" href="{esc(link)}" target="_blank" rel="noopener noreferrer">Resmî düzeltme ↗</a>'
        kutular += f'<p class="not uyari duzeltme-not">{satir}</p>'
    return kutular


def benzer_ilanlar(kayit, kayitlar, en_cok=5):
    """Aynı unvan/meslek fotoğrafı olan diğer açık ilanlar (liste.json kayıtları), en çok `en_cok`; en yakın son tarih önce."""
    if not kayit:
        return []
    from siniflandir import kucuk

    onbellek = {}

    def unvanlar(k):
        if k.get('key') not in onbellek:
            onbellek[k.get('key')] = set(k.get('unvanlar') or ()) or {re.sub(r'^\d+\s+', '', kucuk(p)).strip() for p in re.split(r'\s*,\s*', k.get('manset') or '') if p.strip()}
        return onbellek[k.get('key')]
    mevcut = unvanlar(kayit)
    meslek = {m for m in kayit.get('meslek') or [] if not m.startswith('30-')}
    sonuc = []
    for k in kayitlar or []:
        if k.get('key') == kayit.get('key'):
            continue
        skor = 2 if mevcut & unvanlar(k) else 1 if meslek & set(k.get('meslek') or []) else 0
        if skor:
            sonuc.append((-skor, k.get('son_tarih') or '9999', k.get('key') or '', k))
    return [p[3] for p in sorted(sonuc, key=lambda p: p[:3])[:en_cok]]


def _durum_metni(item, simdi):
    """(rozet metni, durum sınıfı): ks.durum + 'tarih yok' ve 'başvuru ... açılıyor' metinleri."""
    import kurum_sayfasi as ks
    metin, sinif = ks.durum(item, simdi)
    if sinif == 'none':
        metin = 'Son tarihi resmî ilandan doğrula'
    if sinif == 'upcoming' and item.get('baslangic_zaman'):
        try:
            b = datetime.fromisoformat(item['baslangic_zaman']).astimezone(TR)
            metin = f'Başvuru {b.day} {ks.AY[b.month - 1]}’{ks.AY_EKI[b.month - 1]} açılıyor'
        except ValueError:
            pass
    return metin, sinif


def hero_html(item, gorsel, kayit, simdi, kok='../../'):
    """İlan ayrıntısı başlık kartı: <section class="dh"> — kurum, başlık, afiş karosu (meslek fotoğrafı + kadro sayısı)
    ve bilgi şeridi (son başvuru + geri sayım · yer · öğrenim · KPSS)."""
    import kurum_sayfasi as ks
    import liste_verisi
    gorsel = gorsel or {}
    alanlar = ks.kart_alanlari(item)
    toplam = alanlar.get('toplam')
    h1 = liste_verisi.baslik_temiz(alanlar['manset'])
    if toplam:  # sayı karoda büyük yazılıyor: başlıkta tekrar etme ("9 Zabıta Memuru" -> "Zabıta Memuru")
        h1 = re.sub(r'^\d+\s+', '', h1)
    if alanlar.get('ek'):
        h1 += f' +{int(alanlar["ek"])}'
    # kurum
    kurum = ''
    if (item.get('kurum') or '').strip():
        ad = esc(ks.kurum_adi(item.get('kurum')))
        if gorsel.get('logo'):
            logo = f'<img class="detail-logo" src="{kok}{esc(gorsel["logo"])}" alt="" width="36" height="36">'
        else:
            logo = f'<span class="detail-logo institution-badge" style="--h:{_ton(item.get("kurum"))}" aria-hidden="true">{esc(_bas_harfler(item.get("kurum")))}</span>'
        slug = gorsel.get('kurum_slug') or ks.kurum_slug(item['kurum'])
        n = gorsel.get('kurum_sayisi') or 1
        etiket = f'Kurumun tüm ilanları ({n}) →' if n > 1 else 'Kurumun tüm ilanları →'
        kurum = (f'<a class="dh-kurum" href="{kok}kurum/{esc(slug)}/" title="{ad} — kurumun tüm ilanları">{logo}'
                 f'<span><b>{ad}</b><small>{etiket}</small></span></a>')
    # durum rozeti: kalan gün Son başvuru hücresinde; rozet yalnız acil ya da özel durumda (yakında/kapalı/iptal/duyuru)
    metin, sinif = _durum_metni(item, simdi)
    pill = 'kapali' if sinif in ('closed', 'cancelled') else 'yakinda' if sinif == 'upcoming' else ''
    gun = None
    if item.get('son_tarih'):
        try:
            gun = (datetime.fromisoformat(item['son_tarih']).date() - simdi.date()).days
        except ValueError:
            pass
    acil = sinif in ('today', 'urgent') and gun is not None and gun <= 2
    if acil:
        pill = 'acil'
    goster = acil or sinif in ('upcoming', 'closed', 'cancelled', 'info')
    pill_html = f'<span class="pill{" " + pill if pill else ""}">{esc(metin)}</span>' if goster else ''
    # afiş karosu: fotoğraf (isteğe bağlı) + kadro sayısı; ikisi de yoksa karo yok
    foto = next((f for f in ((kayit or {}).get('meslek') or alanlar.get('meslek') or []) if not f.startswith('30-')), None)
    afis = ''
    if foto or toplam:
        img = f'<img src="{kok}assets/meslek/kucuk/{esc(foto)}" alt="" width="232" height="232" decoding="async">' if foto else ''
        cap = f'<figcaption><b>{esc(ks.SAYI_YAZ(toplam))}</b><small>kadro</small></figcaption>' if toplam else ''
        afis = f'<figure class="dh-afis{"" if foto else " fotosuz"}">{img}{cap}</figure>'
    # bilgi şeridi
    son = _bitis(item)
    if son:
        s = son.astimezone(TR)
        tarih = f'{s.day} {ks.AY[s.month - 1]} {s.year}' + (f', {s:%H:%M}' if item.get('son_zaman') else '')
        geri = esc(metin if sinif in ('ok', 'soon', 'urgent', 'today', 'upcoming', 'closed') else '')
        veri = (f' data-son="{esc(item["son_tarih"])}" data-zaman="{esc(item.get("son_zaman") or "")}"'
                if sinif in ('ok', 'soon', 'urgent', 'today') and item.get('son_tarih') else '')
        son_html = (f'<div class="dh-son{" acil" if acil else " yok" if sinif in ("closed", "cancelled") else ""}"><dt>Son başvuru</dt>'
                    f'<dd>{tarih}<span class="dh-geri"{veri}>{geri}</span></dd></div>')
    else:
        son_html = '<div class="dh-son yok tarihsiz"><dt>Son başvuru</dt><dd>Resmî ilanda<span class="dh-geri">Tarihi ilandan doğrula</span></dd></div>'
    ogr = [o for o in ((kayit or {}).get('ogrenim') or item.get('ogrenim') or []) if o in ks.LEVELS]
    pt = (kayit or {}).get('puan_turleri') or liste_verisi.puan_turleri(item)
    kpss = ', '.join(pt[:3]) if pt else 'Gerekli' if item.get('kpss') == 'kpss' else 'Gerekmez' if item.get('kpss') == 'kpsssiz' else ''
    yer = ks.yer_metni(item, (kayit or {}).get('il') or '')

    def hucre(dt, dd):
        return f'<div><dt>{dt}</dt><dd{"" if dd else " class=" + chr(34) + "bos" + chr(34)}>{esc(dd) if dd else "İlanda"}</dd></div>'
    bilgi = (f'<dl class="dh-bilgi">{son_html}{hucre("Yer", yer)}'
             f'{hucre("Mezuniyet", " / ".join(ks.LEVELS[o] for o in ogr))}{hucre("KPSS", kpss)}</dl>')
    ust = f'<div class="dh-ust">{pill_html}</div>' if pill_html else ''
    # H1 tek başına 'Uzman' / 'Memur' kalıyordu (SEO denetimi, 15 Kasım 2026): kurum adı başlığın parçası, görünüm aynı (hemen üstünde yazıyor)
    h1_kurum = f'<span class="sr-only"> — {esc(ks.kurum_adi(item.get("kurum")))}</span>' if (item.get('kurum') or '').strip() else ''
    return (f'<section class="dh{"" if afis else " afissiz"}" aria-labelledby="dh-baslik">'
            f'<div class="dh-ana">{kurum}<div class="dh-baslik">{ust}'
            f'<h1 id="dh-baslik">{esc(h1)}{h1_kurum}</h1></div></div>{afis}{bilgi}</section>')


def _tarih_yazi(d):
    import kurum_sayfasi as ks
    d = d.astimezone(TR)
    return f'{d.day} {ks.AY[d.month - 1]} {d.year}'


def _kisa_kurum_adi(kurum):
    """Arama başlığında yer açar: sondaki kısaltma varsa o, yoksa 'Rektörlüğü', 'Belediye Başkanlığı' gibi uzun ekler kısalır."""
    m = re.search(r'\(([A-ZÇĞİÖŞÜ]{2,8})\)\s*$', kurum)
    if m:
        return m.group(1)
    k = re.sub(r'\s*\([^)]*\)\s*$', '', kurum)
    k = re.sub(r'\s+Rektörlüğü$', '', k)
    k = re.sub(r'(Kurumu)\s+(?:Başkanlığı|Genel Sekreterliği)$', r'\1', k)
    return re.sub(r'\s+Belediye Başkanlığı$', ' Belediyesi', k)


def _kisa_manset(manset):
    """Birden çok kadro sayılan ya da uzun kalıplı manşetin yalnız ilk mesleği."""
    m = re.sub(r'\s*\+\d+\s*$', '', manset).split(',')[0].strip()
    m = re.sub(r'(?i)\ben az\b.{0,80}?\bmezunlarından\b', ' ', m)
    m = re.sub(r'\b20\d\d\s+[Yy]ılı\b', ' ', m)
    m = re.sub(r'\bTürk Silahlı Kuvvetler(?:i|ine|inin)\b', 'TSK', m)
    return ' '.join(m.split())


def _sonu_temiz_kes(metin, sinir):
    """Sözcükte keser; 've', 'Genel' gibi yarım kalan sözcüğü sonda bırakmaz."""
    if len(metin) <= sinir:
        return metin
    return re.sub(r'(?:\s+(?:ve|veya|ile|için|Genel|Yüksek))+$', '', _sozcukte_kes(metin, sinir))


def _ilan_basligi(kurum, manset, yil):
    """Sınıra sığan en zengin 'Kurum Meslek Alımı Yıl' biçimi; meslek adı başlıktan asla düşmez."""
    def ek(m):
        return '' if re.search(r'(?i)al[ıi]m|ilan|s[ıi]nav|duyuru|temin', m) else ' Alımı'
    from siniflandir import kucuk
    manset = re.sub(r'\s+—\s+(Erkek|Kadın)(?:\s*\(([^()]*)\))?$', lambda m: f' ({m.group(1)}{", " + m.group(2) if m.group(2) else ""})', manset)   # 'Memuru — Erkek Alımı' okunmuyordu
    kisa_k = _kisa_kurum_adi(kurum)
    cekirdek = re.sub(r'\s+(?:Bakanlığı|Kurumu)$', '', kisa_k)
    m = re.match(r'(?:\d[\d.]*\s+)?', manset)
    sade = manset
    if ' ' in cekirdek and kucuk(manset[m.end():]).startswith(kucuk(cekirdek) + ' '):   # sığmayınca 'Kültür ve Turizm Kültür ve Turizm Uzman Yardımcısı' oluyordu; tek sözcükte silinmez ('Sağlık Memuru' ünvandır)
        sade = m.group() + manset[m.end() + len(cekirdek):].strip()
    kisa_m = re.sub(r'\s+—\s+(Erkek|Kadın)$', r' (\1)', _kisa_manset(sade))   # 'Memuru — Erkek, Memuru — Kadın' virgülden bölününce
    while kisa_m.count('(') > kisa_m.count(')') and kisa_m.rfind('(') > 0:   # 'İtfaiye Eri (İtfaiyecilik, …)' virgülden kesilince parantez açık kalıyordu
        kisa_m = kisa_m[:kisa_m.rfind('(')].strip()
    parantezsiz = re.sub(r'\s*\([^)]*\)', '', kisa_m).strip() or kisa_m
    adaylar = [(kurum, manset)] + ([(kisa_k, manset)] if cekirdek != kisa_k or sade == manset else []) + [(kisa_k, sade), (kisa_k, kisa_m), (kisa_k, parantezsiz)]
    for y in (yil, ''):
        for k, m in adaylar:
            baslik = f'{k} {m}{ek(m)}{y}'
            if len(baslik) <= TITLE_SINIRI:
                return baslik
    meslek = _sonu_temiz_kes(re.sub(r'\b(Uzmanı|Mühendisi|Personeli|Görevlisi|Memuru)\s+ve\s.*', r'\1', parantezsiz), 34)
    meslek += ek(meslek)
    return f'{_sonu_temiz_kes(kisa_k, TITLE_SINIRI - len(meslek) - 1)} {meslek}'.strip()


def _arama_metinleri(item, alanlar, end, kayit, yedek):
    """(title, description): Google'da aranan biçim — 'Kurum Unvan Alımı 2026', açıklamada son başvuru, yer, öğrenim, KPSS."""
    import kurum_sayfasi as ks
    import liste_verisi
    kurum = ks.kurum_adi(item.get('kurum')) if (item.get('kurum') or '').strip() else ''
    manset = liste_verisi.baslik_temiz(alanlar.get('manset') or '').strip()
    ilan_sozu = bool(re.search(r'al[ıi]m|ilan|s[ıi]nav|duyuru|temin', ks.kurum_anahtari(manset)))
    if not (kurum and manset):
        baslik = yedek
    else:
        yil = '' if re.search(r'\b20\d\d\b', manset) else f' {(end or datetime.now(TR)).astimezone(TR).year}'
        baslik = _ilan_basligi(kurum, manset, yil)
    parcalar = [f'{kurum + " " if kurum else ""}{manset or yedek}{"" if ilan_sozu or not manset else " alım ilanı"}'.strip()]
    if end:
        parcalar.append('Son başvuru: ' + _tarih_yazi(end))
    yer = ks.yer_metni(item, (kayit or {}).get('il') or '')
    if yer:
        parcalar.append('Yer: ' + yer)
    ogr = [ks.LEVELS[o] for o in ((kayit or {}).get('ogrenim') or item.get('ogrenim') or []) if o in ks.LEVELS]
    if ogr:
        parcalar.append('Öğrenim: ' + ', '.join(ogr))
    pt = (kayit or {}).get('puan_turleri') or liste_verisi.puan_turleri(item)
    if pt:
        parcalar.append('KPSS: ' + ', '.join(pt[:3]))
    elif (kayit or {}).get('kpss') == 'kpsssiz':
        parcalar.append('KPSS şartı yok')
    aciklama = '. '.join(parcalar) + '. Kadrolar, şartlar ve resmî başvuru bağlantısı.'
    return f'{baslik} | KPSS Tercihi', (aciklama if len(aciklama) <= 300 else aciklama[:297].rsplit(' ', 1)[0] + '…')


def _ld(veri):
    return ('<script type="application/ld+json">' + json.dumps(veri, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e')
            + '</script>')


def sayfa_ld(tur, base, canonical, baslik, aciklama, **ek):
    """İlan olmayan sabit sayfalar için JSON-LD: sayfanın kendisi + sayfadaki konum satırı (Ana sayfa / bu sayfa)."""
    return (_ld({'@context': 'https://schema.org', '@type': tur, 'url': canonical, 'name': baslik, 'description': aciklama, 'inLanguage': 'tr',
                 'isPartOf': {'@type': 'WebSite', 'name': 'KPSS Tercihi', 'url': base}, **ek})
            + _ld({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'Ana sayfa', 'item': base},
                {'@type': 'ListItem', 'position': 2, 'name': baslik, 'item': canonical}]}))


_GENEL_KADRO = re.compile(r'(?:Sözleşmeli )?(?:Bilişim )?Personel(?:i)?|Sözleşmeli Mühendis')
# Bu adlarda parantez içi ayrı bir iştir: 'Destek Personeli (Temizlik)' ile '(Şoför)', 'Mühendis (İnşaat)' ile '(Harita)'
_AYRI_IS = re.compile(r'(?i).*(?:(?:destek|büro|sözleşmeli|bilişim|teknik|hizmet|sağlık) personeli?|mühendis|tekniker(?:i)?|teknisyen(?:i)?|öğretim (?:üyesi|görevlisi|elemanı)|işçi(?:si)?)')


def tek_unvanli(item):
    """Google iş ilanı etiketini tek işlik sayfalar için ister: birden çok ünvan arayan ilanda etiket yazılmaz (23 Aralık 2026).
    Cinsiyet, sıra numarası, il ve mezuniyet bölümü ayrı ünvan sayılmaz ('Vergi Müfettiş Yardımcısı (Hukuk)' ile '(Mühendislik)' tek iştir);
    ünvanı okunamayan ilan olduğu gibi kalır."""
    import kurum_sayfasi as ks
    kadro = ks.kadrolar(item)

    def yalin(ad, parantez):
        ad = re.sub(r'\s+—\s+(?:Erkek|Kadın)\b.*$', '', ad)
        if parantez:
            ad = re.sub(r'\s*\(.*$', '', ad)
        return ks.kucuk(re.sub(r'[\s-]+\d{1,2}$', '', ad).strip())
    adlar = {yalin(ad, True) for _, ad in kadro}
    if len(adlar) > 1 or (adlar and _AYRI_IS.fullmatch(next(iter(adlar))) and len({yalin(ad, False) for _, ad in kadro}) > 1):
        return False
    if any(_GENEL_KADRO.fullmatch(ad) for _, ad in kadro):   # 'Sözleşmeli Bilişim Personeli': asıl ünvanlar kadro ayrıntısında
        return len(item.get('kadro_detay') or []) == 1 or kadro[0][0] == 1
    return True

def yapisal_veri(item, canonical, end, alanlar, kayit, gorsel, simdi, is_ilani, ad=None):
    """Kırıntı (BreadcrumbList) her ilanda; JobPosting yalnız başvurusu açık, son tarihi belli, tek ünvanlı esas kayıtta (Google İş İlanları).
    Süresi dolan ilan sayfası her derlemede yeniden yazıldığı için JobPosting kendiliğinden kalkar.
    ad: kırıntının son adımı (arama başlığı); verilmezse kaynaktaki ilan başlığı."""
    import kurum_sayfasi as ks
    # '#ilanlar' sayfa içi çapadır, ayrı bir sayfa değil: kırıntı Ana sayfa › Kurum › İlan (SEO denetimi, 15 Kasım 2026)
    kirinti = [{'@type': 'ListItem', 'position': 1, 'name': 'Ana sayfa', 'item': BASE}]
    kurum = ks.kurum_adi(item.get('kurum')) if (item.get('kurum') or '').strip() else ''
    if kurum:
        slug = (gorsel or {}).get('kurum_slug') or ks.kurum_slug(item['kurum'])
        kirinti.append({'@type': 'ListItem', 'position': 2, 'name': kurum, 'item': BASE + 'kurum/' + slug + '/'})
    kirinti.append({'@type': 'ListItem', 'position': len(kirinti) + 1, 'name': ad or item.get('baslik') or 'İlan', 'item': canonical})
    sonuc = _ld({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': kirinti})
    if not (is_ilani and kurum and end and end > simdi and tek_unvanli(item)):
        return sonuc
    metin = [item.get('kadro'), item.get('ozet'), item.get('basvuru_notu')]
    metin += [f'{s.get("kadro")}: {s.get("metin")}' for s in item.get('sartlar') or [] if isinstance(s, dict) and s.get('metin')][:5]
    aciklama = ''.join(f'<p>{esc(m)}</p>' for m in dict.fromkeys(m for m in metin if m))
    if len(aciklama) < 60:
        aciklama += f'<p>{esc(kurum)} tarafından yayımlanan kamu personel alım ilanı. Başvuru şartları ve kadrolar resmî ilandadır.</p>'
    yayim = item.get('baslangic_zaman') or item.get('ilk_gorulme') or simdi.isoformat()
    try:
        yayim = min(datetime.fromisoformat(yayim), simdi).astimezone(TR).date().isoformat()
    except ValueError:
        yayim = simdi.date().isoformat()
    # Search Console 'addressRegion/addressLocality eksik': il (Türkiye'de il = şehir) her iki alana; çok illi ilanda il başına bir yer
    iller = [i for i in dict.fromkeys(list((kayit or {}).get('iller') or []) + [(kayit or {}).get('il') or ''])
             if i and ks.kurum_anahtari(i) in ks.IL_ADI]
    import liste_verisi
    # Ülke geneli ilan (Türkiye geneli ya da çok sayıda il): tek tek il sayılırsa yarım liste yanıltır; yalnız addressCountry yazılır (18 Kasım 2026).
    ulke_geneli = ks.kurum_anahtari((kayit or {}).get('il') or '').startswith('turkiye geneli') or len(iller) > ULKE_GENELI_IL
    if ulke_geneli:
        iller = []
    elif not iller:   # il yazmayan ilanda kurumun merkezi ('Ankara Üniversitesi' -> Ankara, bakanlık -> Ankara, TMSF -> İstanbul)
        iller = [i for i in [liste_verisi.merkez_il(item)] if i]
    yerler = [{'@type': 'Place', 'address': {'@type': 'PostalAddress', 'addressCountry': 'TR', 'addressRegion': i, 'addressLocality': i}}
              for i in iller] or [{'@type': 'Place', 'address': {'@type': 'PostalAddress', 'addressCountry': 'TR'}}]
    unvan = re.sub(r'^\d+\s+', '', liste_verisi.baslik_temiz(alanlar.get('manset') or '')).strip()
    is_ = {'@context': 'https://schema.org', '@type': 'JobPosting', 'title': unvan or item.get('baslik'),
           'description': aciklama, 'datePosted': yayim, 'validThrough': end.isoformat(timespec='seconds'),
           'employmentType': 'FULL_TIME', 'directApply': False, 'url': canonical,
           'hiringOrganization': {'@type': 'Organization', 'name': kurum},
           'jobLocation': yerler[0] if len(yerler) == 1 else yerler,
           'identifier': {'@type': 'PropertyValue', 'name': kurum, 'value': item.get('id') or canonical}}   # Google: kimliği işveren verir
    if (gorsel or {}).get('logo'):
        is_['hiringOrganization']['logo'] = BASE + gorsel['logo']
    if alanlar.get('toplam'):
        is_['totalJobOpenings'] = alanlar['toplam']
    return sonuc + _ld(is_)


ULKE_GENELI_IL = 10   # bir ilanda bundan çok il varsa jobLocation yalnız ülkedir
ESKI_ILAN_GUN = 60   # son başvurusu bu kadar gün önce geçen ilan sayfası arama dizininden çıkar (sayfa açık kalır). 9 Kasım–23 Aralık 2026 arasında 0'dı (AdSense onayı için)


def dizinlenmez(item, simdi=None):
    """1 Kasım 2026 (AdSense ikinci ret): arama motoruna yalnız işe yarar ilan sayfaları gösterilir.
    noindex: iptal/düzeltme duyurusu, akademik ilan, son başvurusu ESKI_ILAN_GUN'den önce geçmiş ilan, kapanmış ve kadro/şart ayrıntısı olmayan ilan,
    kadro/şart/özet hiç okunamamış kayıt. Sayfalar açık kalır; yalnız dizinden ve site haritasından çıkar."""
    simdi = (simdi or datetime.now(TR)).astimezone(TR)
    if item.get('duyuru_turu') or item.get('iptal_edildi'):
        return True
    from siniflandir import saf_akademik
    if saf_akademik(item):
        return True
    son = _bitis(item)
    if son and son < simdi - timedelta(days=ESKI_ILAN_GUN):
        return True
    if son and son < simdi and not any(item.get(a) for a in ('kadro_detay', 'sartlar', 'yz_kadrolar')):
        return True   # kapanan ilan yalnız kadro ve şart ayrıntısıyla işe yarar (sonuç bekleyen, benzer ilan arayan aday)
    icerik = ('kadro', 'ozet', 'sartlar', 'kadro_detay', 'duyuru_cumlesi', 'basvuru_notu', 'belge_kopyasi')
    return not any(item.get(a) for a in icerik)


def _sonuc_duyurusu(key):
    """Kurumun yayımladığı sonuç duyurusu (docs/sonuclar.json, en yenisi) ya da None."""
    yol = ROOT / 'docs' / 'sonuclar.json'
    try:
        kayitlar = json.loads(yol.read_text(encoding='utf-8')).get('sonuclar') or []
    except (OSError, ValueError):
        return None
    uyan = [s for s in kayitlar if s.get('key') == key and str(s.get('adres') or '').startswith('https://')]
    return max(uyan, key=lambda s: str(s.get('ilk_gorulme') or '')) if uyan else None


def _kapandi_notu(item, key, kapali, kok='../../'):
    """Başvurusu biten ilanda sıradaki adım: varsa sonuç duyurusu, yoksa sonuçlar sayfası (bittiği üst kartta yazıyor)."""
    if not kapali or item.get('iptal_edildi') or item.get('duyuru_turu'):
        return ''
    s = _sonuc_duyurusu(key)
    sonuc = (f'<a class="yazi-link" href="{esc(s["adres"])}" target="_blank" rel="noopener noreferrer">Sonuç duyurusunu aç ↗</a>' if s
             else f'<a class="yazi-link" href="{kok}sonuclar/">Sınav sonuçları →</a>')
    return f'<p class="not kapandi-not">{sonuc}</p>'


def detail_page(item, gorsel=None, kayit=None, benzer=None, simdi=None, kopya=None):
    from siniflandir import akademik_ilan, saf_akademik
    if akademik_ilan(item) and not saf_akademik(item):
        return None  # kurum içi ilanlar sitede gösterilmez (akademik ilanlar 20 Ekim 2026'dan beri Akademik sekmesinde)
    url = urlparse(item.get('link', ''))
    key = parse_qs(url.query).get('i', [''])[0]
    import uuid
    try:
        key = str(uuid.UUID(key))
    except ValueError:
        key = item.get('id', '')
        if not re.fullmatch(r'(?:(?:sbb|iskur)-[a-f0-9]{24}|csb-\d{4,9})', key):
            return None
    if url.scheme != 'https' or url.hostname not in {'kariyerkapisi.gov.tr','kamuilan.sbb.gov.tr','www.iskur.gov.tr','iskur.gov.tr','yerelyonetimler.csb.gov.tr','www.ogm.gov.tr','pgm.ktb.gov.tr','pdb.marmara.edu.tr'} or url.username or url.password:
        return None
    import kurum_sayfasi as ks
    import liste_verisi
    item = liste_verisi.donem_tamamla(item)
    simdi = (simdi or datetime.now(TR)).astimezone(TR)
    canonical = BASE + 'ilan/' + key + '/'
    title = item.get('baslik', 'Kamu ilanı')
    deadline = item.get('son_zaman') or item.get('son_tarih')
    end = datetime.fromisoformat(deadline) if deadline else None
    if end and end.tzinfo is None:
        end = end.replace(tzinfo=TR, hour=23, minute=59, second=59)
    kapali = bool(end and end <= simdi)
    acik_ilan = not (item.get('iptal_edildi') or item.get('duyuru_turu') or kapali)
    date = end.astimezone(TR).strftime('%d.%m.%Y · %H:%M' if item.get('son_zaman') else '%d.%m.%Y') if end else 'Belirtilmemiş'
    if kayit is None:
        try:
            kayit = liste_verisi.kayit(item, gorsel, {}, simdi)
        except Exception:
            kayit = None
    gorsel = gorsel or {}
    alanlar = ks.kart_alanlari(item)
    h1 = liste_verisi.baslik_temiz(alanlar['manset'])
    kopya_ust, kopya_alt = _kopya_notlari(kopya)
    # --- içerik bölümleri
    sections = ''
    if item.get('iptal_edildi'):
        sections += '<p class="not uyari"><strong>İptal edildi.</strong> Bu ilan için resmî iptal duyurusu yayımlandı. Başvuru yapmadan önce resmî kaynağı kontrol et.</p>'
    duzeltme_kutusu = _duzeltme_kutusu(item, simdi)
    from sbb_detay import document_url
    pdf_satirlari = _pdf_kadrolari(item)
    kk_hepsi = [k for k in item.get('kadro_detay') or [] if isinstance(k, dict) and k.get('unvan')]
    if pdf_satirlari and not any(s.get('nitelik') for s in pdf_satirlari) and any(k.get('bolumler') or k.get('maddeler') for k in kk_hepsi):
        pdf_satirlari = ()   # SBB PDF tablosu koşulsuz (yalnız unvan/adet); Kariyer Kapısı kopyasının koşulları varsa onlar gösterilir
    kk_kadrolar = [] if pdf_satirlari else kk_hepsi
    sart_bolumleri = () if pdf_satirlari or kk_kadrolar else _pdf_sart_bolumleri(item)
    if item.get('yz_kadrolar'):   # Gemini'nin resmî belgeden okuduğu kadrolar ve kısa koşullar
        tablo = _yz_kadro_kartlari(item, document_url(item) or _silinen_csb_eki(item, simdi) or item.get('link'))
    elif pdf_satirlari:
        tablo = _kadro_kartlari(item, pdf_satirlari, document_url(item))
    elif kk_kadrolar:
        tablo = _kk_kadro_kartlari(kk_kadrolar, document_url(item) or _silinen_csb_eki(item, simdi) or item.get('link'), item.get('kadro_ortak'))
    elif sart_bolumleri:
        tablo = _kadro_tablosu(item, kosulsuz=True) + _sart_bolumleri_html(sart_bolumleri, document_url(item))
    else:
        tablo = _kadro_tablosu(item)
    if (pdf_satirlari or kk_kadrolar) and item.get('ozet'):  # kartlar özetin üstünde: "koşullar aşağıda gösterilmiştir" cümlesi yanıltır
        item = dict(item, ozet=item['ozet'].replace(' Kadroya göre değişen eğitim ve deneyim koşulları aşağıda ayrı olarak gösterilmiştir.', ''))
    bolum = bakis = ''
    try:   # 20 Ekim 2026: en üstte yalnız bilinmesi gerekenler, anahtar kelimelerle; ayrıntı aşağıda
        import ilan_bakis
        bakis = ilan_bakis.bolum_html(item, alanlar.get('toplam'), simdi)
    except Exception as hata:
        print(f'Uyarı: bir bakışta bölümü üretilemedi ({item.get("id")}): {hata}')
    if tablo:
        bolum += tablo
    elif item.get('kadro'):
        bolum += f'<h2>Kadro ve kontenjan</h2><p>{esc(item["kadro"])}</p>'
    try:   # geçmiş KPSS taban puanları: resmî ilanda olmayan, siteye özgü bilgi
        import ilan_taban
        bolum += ilan_taban.bolum_html(item, ROOT / 'docs')
    except Exception as hata:
        print(f'Uyarı: taban puanı bölümü üretilemedi ({item.get("id")}): {hata}')
    rehber_sorular = []
    try:   # ilanın verisinden başvuru özeti + türüne göre açıklama ve rehber bağlantısı
        import ilan_rehber
        rehber_ad = re.sub(r' 20\d\d$', '', _arama_metinleri(item, alanlar, end, kayit, title)[0].removesuffix(' | KPSS Tercihi'))
        if not rehber_ad.endswith(' Alımı'):   # ham başlık ("…Açıktan Devlet Alım") soruda bozuk okunur: kurum adıyla sorulur
            import kurum_sayfasi as _ks
            rehber_ad = f'{_ks.kurum_adi(item.get("kurum"))} ilanı' if (item.get('kurum') or '').strip() else 'Bu ilan'
        rehber_toplam = alanlar.get('toplam')
        rehber_sorular = ilan_rehber.sorular(item, rehber_ad, rehber_toplam, simdi) if not (item.get('duyuru_turu') or item.get('iptal_edildi')) else []
        bolum += ilan_rehber.bolum_html(item, ad=rehber_ad, toplam=rehber_toplam, simdi=simdi)
    except Exception as hata:
        print(f'Uyarı: rehber bölümü üretilemedi ({item.get("id")}): {hata}')
    diger = ''
    from basvuru_penceresi import asama_yazisi
    if item.get('basvuru_asamalari') and asama_yazisi(item['basvuru_asamalari']):
        diger += f'<h3>Başvuru aşamaları</h3><p>{esc(asama_yazisi(item["basvuru_asamalari"]))}</p>'
    from metin_onar import onar
    gosterilen = []
    for heading, value in [('Duyuru metni', item.get('duyuru_cumlesi')), ('İlan özeti', None if item.get('ozet') == item.get('duyuru_cumlesi') else item.get('ozet')), ('Başvuru notu', item.get('basvuru_notu'))]:
        if not value:
            continue
        duzgun = onar(value)
        if duzgun is None:   # PDF'ten boşlukları kaybolmuş metin: bozuk hâlini göstermek yerine belgeye yönlendir
            if not gosterilen:
                diger += f'<h3>{heading}</h3><p class="muted">Bu bölüm ilan belgesinden düzgün okunamadı; ayrıntılar resmî ilan belgesinde.</p>'
                gosterilen.append('')
            continue
        duzgun = cumlede_bitir(duzgun)   # kaynakta yarım kesilmiş cümle sayfada yarım görünmesin
        if any(duzgun in g or g in duzgun for g in gosterilen if g):   # başvuru notu özetin içinde zaten geçiyorsa tekrar yazılmaz
            continue
        gosterilen.append(duzgun)
        diger += f'<h3>{heading}</h3><p>{esc(duzgun)}</p>'
    if not any(item.get(k) for k in ('kadro', 'duyuru_cumlesi', 'ozet', 'basvuru_notu', 'sartlar')):
        diger += '<p class="muted">Bu ilanın kadro, şart ve başvuru ayrıntıları henüz kaynaktan okunamadı. Tüm bilgiler için resmî ilan belgesini aç.</p>'
    for belge in item.get('belgeler', [])[:3]:
        if str(belge.get('ad') or '').lower().startswith('pusula'):   # ÇŞB'nin her duyuruya koyduğu genel dosya, ilanla ilgisi yok
            continue
        if str(belge.get('link', '')).startswith(('https://webdosya.csb.gov.tr/v2/yerelyonetimler/', BASE + 'belgeler/csb/')):
            diger += f'<p><a class="yazi-link" href="{esc(belge["link"])}" target="_blank" rel="noopener noreferrer">Duyuru eki: {esc(belge.get("ad"))} ↗</a></p>'
    ikincil = (kopya or {}).get('rol') in ('ikincil', 'duzeltme')
    if ikincil:   # başka kaynaktaki kopya ya da düzeltme duyurusu: Google tek sayfayı (esas kaydı) dizinler
        canonical = BASE + 'ilan/' + kopya['birincil'] + '/'
    title, description = _arama_metinleri(item, alanlar, end, kayit, title)
    og_gorsel = ''
    if gorsel.get('kart'):
        kart_url = esc(BASE + gorsel['kart'])
        og_gorsel = f'<meta property="og:image" content="{kart_url}"><meta property="og:image:width" content="{KART_GENISLIK}"><meta property="og:image:height" content="{gorsel.get("kart_yukseklik", 900)}"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{kart_url}">'
    kurum_kirinti = _kurum_bloklari(item, gorsel, '')[1]
    from sbb_detay import document_url
    document = document_url(item)
    csb_eki = None if document else _silinen_csb_eki(item, simdi)
    target = document or csb_eki or item['link']
    # 23 Aralık 2026: başvuru açıkken ana düğme yapılacak işi söyler (ÖSYM'den tercih yap…); resmî ilan/belge ikinci düğmedir.
    from basvuru_yolu import basvuru_yolu
    basladi = not item.get('baslangic_zaman') or datetime.fromisoformat(item['baslangic_zaman']).astimezone(TR) <= simdi
    yol = basvuru_yolu(item) if acik_ilan and not (kayit or {}).get('kurum_ici') else None
    basvur = yol if yol and yol['url'] and basladi else None
    button = 'İlan belgesini aç (PDF) ↗' if document else f'İlan belgesini aç ({"PDF" if csb_eki.lower().endswith(".pdf") else "Word"}) ↗' if csb_eki else 'Resmî ilana git · Başvur ↗' if acik_ilan and basladi and not yol else 'Resmî duyuruyu aç ↗' if item.get('duyuru_turu') else 'Resmî ilanı aç ↗'
    if document:
        diger += f'<p class="muted">{esc(item.get("belge_aciklamasi"))}</p>'
    kurum_ici_not = '<p class="not kopya-not"><strong>Kurum içi yeterlik sınavı;</strong> açıktan başvuruya açık değil.</p>' if (kayit or {}).get('kurum_ici') else ''
    kayit_id = esc(item.get('id') or key)
    ikincil_veri = f' data-ikincil="{esc(",".join((kopya or {}).get("ikincil_idler") or []))}"' if (kopya or {}).get('ikincil_idler') else ''
    from kurum_sayfasi import BOOKMARK
    dugmeler = [(target, button, 'ilan')]
    if basvur:
        dugmeler = [(basvur['url'], f'{basvur["yazi"]} ↗', 'basvur')] + ([] if basvur['url'] == target else dugmeler)
    cta = ('<div class="d-cta">' + ''.join(
               f'<a class="btn {"btn-ikinci" if n else "btn-ana"} btn-buyuk" href="{esc(adres)}" target="_blank" rel="noopener noreferrer" data-a="resmi_ilan" data-a-h="{esc(key)}" data-a-x="{tur}">{esc(yazi)}</a>'
               for n, (adres, yazi, tur) in enumerate(dugmeler)) +
           f'<button type="button" class="btn btn-ikinci btn-buyuk" id="kaydet-btn" data-kaydet="{kayit_id}"{ikincil_veri} data-ad="{esc(h1)}" aria-pressed="false">{BOOKMARK}<span data-yazi>Kaydet</span></button>'
           f'<a class="btn btn-ikinci btn-buyuk fr-cta" href="#tartisma" data-a="forum_cta">{SOHBET_IKON}<span data-fr-cta>Soru sor</span></a></div>')
    benzer_html = ''
    if benzer:
        benzer_html = ('<section class="benzer"><div class="bolum-bas"><h2>Benzer ilanlar</h2></div><div class="liste">'
                       + ''.join(ks.satir_html(k, simdi, '../../') for k in benzer[:5]) + '</div></section>')
    kok = '../../'
    # Tartışma (forum, Kasım 2026): kopya/düzeltme sayfası esas ilanın başlığını kullanır; içerik forum.js ile gelir.
    tartisma_anahtari = kopya['birincil'] if ikincil else key
    tartisma = (f'<section class="d-bolum tartisma" id="tartisma" data-ilan="{esc(tartisma_anahtari)}" data-ad="{esc(h1)}"'
                f' data-acik="{1 if acik_ilan else 0}" aria-label="İlan hakkında konuşma"></section>'
                f'<script src="{kok}forum.js?v={FORUM_SURUM}" defer></script>')
    og_gorsel += (f'<link rel="stylesheet" href="{kok}forum.css?v={FORUM_SURUM}">'
                  f'<link rel="stylesheet" href="{kok}forum-sohbet.css?v={FORUM_SURUM}">')
    # JobPosting yalnız dizinlenen, başvurusu süren esas sayfada: noindex sayfada şema Google'a yarar sağlamaz, kapalı ilanda hiç yok (18 Kasım 2026)
    is_ilani = acik_ilan and not ikincil and not (kayit or {}).get('kurum_ici') and not dizinlenmez(item, simdi)
    og_gorsel += yapisal_veri(item, canonical, end, alanlar, kayit, gorsel, simdi, is_ilani, ad=title.removesuffix(' | KPSS Tercihi'))
    if dizinlenmez(item, simdi) and not ikincil:   # kopya sayfa esas kayda canonical verir; noindex ile birlikte çelişkili sinyal olur
        og_gorsel += '<meta name="robots" content="noindex,follow">'
    if len(rehber_sorular) >= 2 and not ikincil and not dizinlenmez(item, simdi):
        og_gorsel += ilan_rehber.faq_jsonld(rehber_sorular)
    dizinli = 'noindex' not in og_gorsel   # reklam betiği yoksa alan da yok (sayfa_basi ile aynı ölçüt)
    rk1 = reklam_alani(REKLAM_SLOT_SAYFA, 'kadro-alti') if dizinli else ''
    rk2 = reklam_alani(REKLAM_SLOT_SAYFA, 'benzer-ustu') if dizinli and benzer_html else ''
    govde = (f'<main id="icerik" class="wrap"><article class="d-bas"><nav class="crumbs" aria-label="Konum"><a href="{kok}">Ana sayfa</a><span aria-hidden="true">/</span><a href="{kok}#ilanlar">İlanlar</a>{kurum_kirinti}</nav>'
             f'{hero_html(item, gorsel, kayit, simdi)}{kurum_ici_not}{duzeltme_kutusu}{kopya_ust}{_kapandi_notu(item, key, kapali)}{cta}{kopya_alt}</article>'
             f'<div class="d-ana"><section class="d-bolum">{sections}{bakis}</section>{KANAL_KUTUSU}<section class="d-bolum">{bolum}{diger}</section>{rk1}{tartisma}{rk2}{benzer_html}</div></main>')
    return key, (sayfa_basi(title, description, canonical, kok, 'article', og_gorsel, og_baslik=title)
                 + f'<body class="detail-page"><a class="skip" href="#icerik">İçeriğe geç</a>{ust_html(kok)}{govde}{alt_html(kok)}</body></html>')


RSS_N = 50


def rss_xml(gorunen, sayfali, noindex, simdi):
    """Başvurusu açık, sayfası dizinlenen ilanlar; en yeni eklenen önce (RSS 2.0)."""
    from email.utils import format_datetime
    import statik_icerik as si
    bugun = simdi.astimezone(TR).date().isoformat()
    ilanlar = [k for k in si.uygun_ilanlar(gorunen)
               if k.get('key') in sayfali and k.get('key') not in noindex and (k.get('son_tarih') or '') >= bugun]

    def zaman(k):
        try:
            z = datetime.fromisoformat(str(k.get('ilk_gorulme') or ''))
            return z if z.tzinfo else z.replace(tzinfo=TR)
        except ValueError:
            return None
    ilanlar.sort(key=lambda k: (zaman(k) or simdi - timedelta(days=3650)), reverse=True)
    ogeler = ''
    for k in ilanlar[:RSS_N]:
        url = BASE + 'ilan/' + k['key'] + '/'
        kurum = k.get('kurum') or ''
        baslik = f'{kurum}: {k.get("manset") or "Kamu ilanı"}' if kurum else (k.get('manset') or 'Kamu ilanı')
        ozet = ' · '.join(x for x in (k.get('il'), ' / '.join(si.LEVELS[o] for o in (k.get('ogrenim') or []) if o in si.LEVELS),
                                      f'Son başvuru: {si._tarih_yazi(k["son_tarih"])}' if k.get('son_tarih') else '') if x)
        z = zaman(k)
        ogeler += (f'<item><title>{esc(baslik)}</title><link>{esc(url)}</link><guid isPermaLink="true">{esc(url)}</guid>'
                   + (f'<pubDate>{format_datetime(z)}</pubDate>' if z else '') + f'<description>{esc(ozet)}</description></item>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f'<title>KPSS Tercihi: yeni kamu ilanları</title><link>{BASE}</link>'
            '<description>Başvurusu açık kamu personel alım ilanları; resmî kaynaklardan derlenir.</description><language>tr</language>'
            f'<atom:link href="{BASE}rss.xml" rel="self" type="application/rss+xml"/><lastBuildDate>{format_datetime(simdi)}</lastBuildDate>'
            + ogeler + '</channel></rss>\n')


def kurum_ici_sayfasi(item):
    """Kanalda zaten paylaşılmış kurum içi ilanın bağlantısı 404 vermesin: kısa, aranamaz (noindex) sayfa. (anahtar, html)."""
    from ilan_baglanti import ilan_anahtari
    key = ilan_anahtari(item)
    kok = '../../'
    baslik = 'Kurum içi ilan'
    govde = (f'<main id="icerik" class="wrap"><article class="d-bas"><h1>{esc(baslik)}</h1>'
             '<p class="not kopya-not"><strong>Bu ilan yalnız kurum personeline yöneliktir.</strong> Açıktan başvuruya açık değildir; sitede listelenmez.</p>'
             f'<p><a class="yazi-link" href="{kok}">Ana sayfaya dön →</a></p></article></main>')
    return key, (sayfa_basi(baslik + ' | KPSS Tercihi', 'Bu ilan yalnız kurum personeline yöneliktir.', BASE + 'ilan/' + key + '/', kok,
                            ek_head='<meta name="robots" content="noindex,nofollow">')
                 + f'<body class="detail-page"><a class="skip" href="#icerik">İçeriğe geç</a>{ust_html(kok)}{govde}{alt_html(kok)}</body></html>')


def kucuk_ad(metin):
    from siniflandir import kucuk
    return kucuk(' '.join(str(metin or '').split()))


AKRONIMLER = {'BDDK', 'SPK', 'SEDDK', 'İETT', 'TGA', 'VHKİ', 'TKGM', 'GSB', 'TTK', 'MSB', 'MEB', 'SGK', 'DSİ', 'TÜBİTAK', 'TÜİK', 'AFAD', 'DMKA', 'TİBU', 'EGO', 'İSKİ', 'TRT', 'KPSS', 'ALES', 'YDS'}

# Baş harfe çevrilince bozulan ve Türkçede başka anlamı olmayan kısaltmalar: kaynak küçük yazmış olsa da düzeltilir (23 Aralık 2026).
YAZIM = {'Ösym': 'ÖSYM', 'Tcdd': 'TCDD', 'Tüba': 'TÜBA', 'Tika': 'TİKA', 'Segbis': 'SEGBİS', 'Sbf': 'SBF', 'İibf': 'İİBF', 'Iibf': 'İİBF', 'Ales': 'ALES', 'Yds': 'YDS',
         'Cbs': 'CBS', 'Tmy': 'TMY', 'Devops': 'DevOps', 'Iı': 'II', 'Iıı': 'III', 'Iv': 'IV', 'Vı': 'VI', 'Vıı': 'VII', 'Vııı': 'VIII', 'Ix': 'IX', '(Kg)': '(KG)'}
_YAZIM_RE = re.compile(r'\(Kg\)|(?<![\w’\'])(?:' + '|'.join(sorted((k for k in YAZIM if k[0] != '('), key=len, reverse=True)) + r')(?!\w)')


def _duzgun(metin):
    """portal.js proper(): Türkçe kurallarıyla küçült, kelime başlarını büyüt."""
    import re
    kucuk = str(metin or '').replace('I', 'ı').replace('İ', 'i').lower()
    buyut = lambda h: 'İ' if h == 'i' else 'I' if h == 'ı' else h.upper()
    sonuc = re.sub(r'(^|[\s(/-])([a-zçğıöşü])', lambda m: m.group(1) + buyut(m.group(2)), kucuk)
    sonuc = re.sub(r'(?<=\S )(Ve|İle|Veya)(?= )', lambda m: 'ile' if m.group(1) == 'İle' else m.group(1).lower(), sonuc)
    # Büyük harfle yazılmış bilinen kısaltmalar korunur (BDDK, SPK, İETT…)
    ilk = {w for w in re.findall(r'[\wçğıöşüÇĞİÖŞÜ]+', str(metin or '')) if w in AKRONIMLER}
    if ilk:
        kat = lambda s: s.replace('I', 'ı').replace('İ', 'i').lower()
        harita = {kat(w): w for w in ilk}
        sonuc = re.sub(r'[\wçğıöşüÇĞİÖŞÜ]+', lambda m: harita.get(kat(m.group()), m.group()), sonuc)
    sonuc = re.sub(r'\bT\.c\b', 'T.C', _YAZIM_RE.sub(lambda m: YAZIM[m.group()], sonuc))
    return re.sub(r'\b4/b\b', '4/B', re.sub(r'\bkpss\b', 'KPSS', sonuc, flags=re.I), flags=re.I)


def _gorunen_baslik(item):
    """portal.js title(): baştaki kurum adını at, düzgün yaz."""
    import re
    baslik, kurum = str(item.get('baslik') or 'Kamu ilanı'), str(item.get('kurum') or '')
    if kurum and _duzgun(baslik).startswith(_duzgun(kurum)) and len(baslik) > len(kurum):
        baslik = re.sub(r'^\s*[-–:]\s*', '', baslik[len(kurum):])
    return _duzgun(baslik)


def _ton(kurum):
    """portal.js hue() ile aynı: kurum adından sabit renk tonu."""
    h = 0
    for c in str(kurum or ''):
        h = (h * 31 + ord(c)) & 0xFFFFFFFF
    return h % 360


def _bas_harfler(kurum):
    kelimeler = [k for k in str(kurum or '').split() if k[:1].isalpha()][:2]
    return ''.join(k[0] for k in kelimeler).replace('i', 'İ').upper() or 'K'


def _bitis(item):
    deadline = item.get('son_zaman') or item.get('son_tarih')
    if not deadline:
        return None
    try:
        end = datetime.fromisoformat(deadline)
    except ValueError:
        return None
    if end.tzinfo is None:
        end = end.replace(tzinfo=TR, hour=23, minute=59, second=59)
    return end


def _en_az_puan(item):
    """Kadroların en düşük taban puanı; her kadroda 1-100 arası sayı yoksa None (kimse dışlanamaz)."""
    kadrolar = item.get('yz_kadrolar')
    if not isinstance(kadrolar, list) or not kadrolar:
        return None
    puanlar = []
    for k in kadrolar:
        p = k.get('en_dusuk_puan') if isinstance(k, dict) else None
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not 1 <= p <= 100:
            return None
        puanlar.append(p)
    return min(puanlar)


def bot_ilani(item):
    """Kişisel bildirim botu için ilanın kısa kaydı."""
    from siniflandir import kucuk
    kimlik = item.get('id')
    kimlikler = sorted({k for k in [*item.get('kaynak_kimlikleri', []), kimlik] if k})
    sayfa = detail_page(item)
    parcalar = [item.get('baslik'), item.get('kurum'), item.get('kadro'), item.get('ozet'), item.get('duyuru_cumlesi')]
    parcalar +=[str(s.get(alan) or '') for s in item.get('sartlar', []) for alan in ('kadro', 'metin')]
    metin = kucuk(' '.join(str(p) for p in parcalar if p))[:1500]
    en_az = _en_az_puan(item)
    return {
        'id': kimlik, 'kimlikler': kimlikler, 'baslik': item.get('baslik'), 'kurum': item.get('kurum'),
        'son_tarih': item.get('son_tarih'), 'son_zaman': item.get('son_zaman'),
        'ogrenim': item.get('ogrenim', []), 'iller': item.get('iller', []),
        'kategori': item.get('kategori'), 'kpss': item.get('kpss'), 'duyuru_turu': item.get('duyuru_turu'),
        'sayfa': BASE + 'ilan/' + sayfa[0] + '/' if sayfa else item.get('link'), 'metin': metin,
        'en_az_puan': en_az,
    }


def bot_ilanlari(ilanlar, simdi=None):
    """Süresi geçmemiş (ya da tarihsiz) ilanların bot kayıtları."""
    simdi = simdi or datetime.now(TR)
    sonuc = []
    from siniflandir import akademik_ilan
    for item in ilanlar:
        if akademik_ilan(item) or item.get('iptal_edildi'):
            continue
        bitis = _bitis(item)
        if bitis and bitis <= simdi:
            continue
        sonuc.append(bot_ilani(item))
    return {'guncelleme': simdi.isoformat(timespec='seconds'), 'ilanlar': sonuc}


GUVENLI_KIMLIK = r'(?:(?:sbb|iskur)-[a-f0-9]{24}|csb-\d{4,9})'


def _sayfa_anahtari(kimlik):
    """Kimliğin ilan/<anahtar>/ adresi: Kariyer Kapısı bağlantısında UUID, diğer kaynaklarda kimliğin kendisi; güvensizse None."""
    import uuid
    if re.fullmatch(GUVENLI_KIMLIK, kimlik or ''):
        return kimlik
    try:
        return str(uuid.UUID(parse_qs(urlparse(kimlik or '').query).get('i', [''])[0]))
    except ValueError:
        return None


def yonlendirme_sayfasi(hedef, ne='Bu ilan'):
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>{ne[3:].strip().capitalize()} taşındı — KPSS Tercihi</title>'
            f'<meta name="robots" content="noindex"><link rel="canonical" href="{esc(hedef)}">'
            f'<meta http-equiv="refresh" content="0;url={esc(hedef)}"></head>'
            f'<body><p>{ne} yeni adresine taşındı: <a href="{esc(hedef)}">{esc(hedef)}</a></p></body></html>')


def yonlendirmeleri_yaz(docs, ilanlar, sayfali, gizle=(), dizin_disi=()):
    """Kaynaklar birleşince kalıcı kimlik değişebilir (ÇŞB -> İŞKUR); eski kimliğin adresi Telegram'da paylaşılmış olabilir.
    Sayfası olan her ilanın takma adlarına, yeni sayfaya yönlendiren küçük bir sayfa yazılır (asıl sayfaların üzerine yazılmaz)."""
    n, yazilan = 0, set()
    for item in ilanlar:
        asil = _sayfa_anahtari(item.get('id'))
        if asil not in sayfali or item.get('id') in gizle:
            continue
        for kimlik in item.get('kaynak_kimlikleri') or []:
            eski = _sayfa_anahtari(kimlik)
            if not eski or eski == asil or eski in sayfali:
                continue
            (docs / 'ilan' / eski).mkdir(parents=True, exist_ok=True)
            (docs / 'ilan' / eski / 'index.html').write_text(yonlendirme_sayfasi(BASE + 'ilan/' + asil + '/'), encoding='utf-8')
            yazilan.add(eski)
            n += 1
    print(f'{n} eski ilan bağlantısı yönlendirildi.')
    return sayfasiz_yonlendir(docs, ilanlar, sayfali, yazilan, set(gizle), set(dizin_disi))


def sayfasiz_yonlendir(docs, ilanlar, sayfali, yazilan, gizle, dizin_disi):
    """4 Aralık 2026: sayfası kalkan ilan adresleri (Search Console'da 404) boşa düşmez.
    Elle gizlenen kopya aynı kurumun aynı son tarihli ilanına; eşi yoksa ya da kayıt başka nedenle sayfasızsa
    (kurum içi duyuru, bilgisi eksik) kurum sayfasına yönlenir. Dönen {kimlik: anahtar}: ilana yönlenen gizli kimlikler."""
    import kurum_sayfasi as ks

    def es(item):
        return ks.kurum_kanonik(item.get('kurum') or ''), str(item.get('son_tarih') or '')[:10]

    adaylar = {}
    for item in ilanlar:
        anahtar = _sayfa_anahtari(item.get('id'))
        if anahtar in sayfali and item.get('id') not in gizle:
            kurum, tarih = es(item)
            if kurum and tarih:
                adaylar.setdefault((kurum, tarih), []).append(anahtar)
    takma, n = {}, 0
    for item in ilanlar:
        eski = _sayfa_anahtari(item.get('id'))
        kurum, tarih = es(item)
        if not eski or eski in sayfali or eski in yazilan or not kurum:
            continue
        hedef = None
        if item.get('id') in gizle and tarih:
            # kurum adı kaynakta kısaltılmış ya da ilan başlığıyla uzatılmış olabilir ("Türkiye İş Kurumu" / "... Genel Müdürlüğü")
            secenek = sorted({a for (k, t), liste in adaylar.items() if t == tarih and (k.startswith(kurum) or kurum.startswith(k))
                              for a in liste}, key=lambda a: (a in dizin_disi, a))
            if secenek:
                hedef, takma[item['id']] = 'ilan/' + secenek[0] + '/', secenek[0]
        if not hedef:
            slug = ks.kurum_slug(item.get('kurum') or '')
            if slug and (docs / 'kurum' / slug / 'index.html').is_file():
                hedef = 'kurum/' + slug + '/'
        if hedef:
            (docs / 'ilan' / eski).mkdir(parents=True, exist_ok=True)
            (docs / 'ilan' / eski / 'index.html').write_text(yonlendirme_sayfasi(BASE + hedef), encoding='utf-8')
            yazilan.add(eski)
            n += 1
    print(f'{n} sayfası kalkan ilan adresi yönlendirildi.')
    return takma


def _sayfayi_kaldir(docs, item):
    """Önceden üretilmiş akademik ilan sayfasını siler (yalnız ilan/<kimlik>/ altında, güvenli kimliklerde)."""
    import re
    import shutil
    for kimlik in {item.get('id', ''), *item.get('kaynak_kimlikleri', [])}:
        if re.fullmatch(r'(?:(?:sbb|iskur)-[a-f0-9]{24}|csb-\d{4,9})', kimlik or ''):
            shutil.rmtree(docs / 'ilan' / kimlik, ignore_errors=True)
    kimlik = parse_qs(urlparse(item.get('link', '')).query).get('i', [''])[0]
    try:
        shutil.rmtree(docs / 'ilan' / str(__import__('uuid').UUID(kimlik)), ignore_errors=True)
    except ValueError:
        pass


def _kart_png(item, simdi, logo=None):
    from kart_tasarimlari import ilan_karti
    return ilan_karti(item, logo=logo, simdi=simdi)


LOGO_ONBELLEK_GUN = 30


def _onbellek_yolu(item):
    import hashlib
    from kurum_gorseli import kurum_anahtari
    return ROOT / '.cache' / 'logolar' / (hashlib.sha1(kurum_anahtari(item.get('kurum', '')).encode('utf-8')).hexdigest() + '.png')


def _onbellekte(item):
    try:
        import time
        yol = _onbellek_yolu(item)
        return yol.is_file() and time.time() - yol.stat().st_mtime < LOGO_ONBELLEK_GUN * 86400
    except Exception:
        return False


def _logo_adresi(item):
    """Ağdan indirilecek logo adresi; yoksa/hatalıysa None."""
    try:
        from kurum_gorseli import logo_adresi
        return logo_adresi(item)
    except Exception:
        return None


def _logo_png(item):
    from kurum_gorseli import kurum_logosu
    if _onbellekte(item):
        try:
            return _onbellek_yolu(item).read_bytes()
        except Exception:
            pass
    png = kurum_logosu(item)
    if png and not _logo_yerelde(item):
        try:
            yol = _onbellek_yolu(item)
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(png)
        except Exception:
            pass
    return png


def _logo_yerelde(item):
    """Logo yerel kütüphanede varsa ağ gerekmez."""
    try:
        from kurum_gorseli import LIBRARY, kurum_anahtari
        manifest = LIBRARY / 'kaynaklar.json'
        return manifest.exists() and kurum_anahtari(item.get('kurum', '')) in json.loads(manifest.read_text(encoding='utf-8'))
    except Exception:
        return False


def _webp_kare(png, boyut=LOGO_BOYUT):
    import io
    from PIL import Image
    with Image.open(io.BytesIO(png)) as im:
        im = im.convert('RGBA')
        im.thumbnail((boyut - 16, boyut - 16), Image.Resampling.LANCZOS)
        zemin = Image.new('RGBA', (boyut, boyut), (255, 255, 255, 255))
        zemin.alpha_composite(im, ((boyut - im.width) // 2, (boyut - im.height) // 2))
        cikti = io.BytesIO()
        zemin.convert('RGB').save(cikti, format='WEBP', quality=88, method=4)
        return cikti.getvalue()


def _kart_webp(png):
    import io
    from PIL import Image
    with Image.open(io.BytesIO(png)) as im:
        im = im.convert('RGB')
        yuk = round(im.height * KART_GENISLIK / im.width)
        im = im.resize((KART_GENISLIK, yuk), Image.Resampling.LANCZOS)
        for kalite in (82, 74, 66, 58):
            cikti = io.BytesIO()
            im.save(cikti, format='WEBP', quality=kalite, method=4)
            if cikti.tell() <= 120_000:
                break
        return cikti.getvalue(), yuk


def gorselleri_uret(ilanlar, docs, simdi=None, en_cok_indirme=EN_COK_LOGO_INDIRME):
    """Süresi geçmemiş her ilan için kart + kurum logosu WebP dosyalarını docs/ilan/{kart,logo}/ altına yazar.
    {anahtar: {'kart':…, 'logo':…, 'kart_yukseklik':…}} döndürür (olmayan alan yazılmaz). Hiçbir hata derlemeyi düşürmez."""
    import hashlib
    import shutil
    from kurum_gorseli import kurum_anahtari
    simdi = (simdi or datetime.now(TR)).astimezone(TR)
    kart_klasoru, logo_klasoru = docs / 'ilan' / 'kart', docs / 'ilan' / 'logo'
    for klasor in (kart_klasoru, logo_klasoru):
        shutil.rmtree(klasor, ignore_errors=True)
        klasor.mkdir(parents=True, exist_ok=True)
    sonuc, logolar, indirme, ardisik_hata = {}, {}, 0, 0
    for item in ilanlar:
        try:
            sayfa = detail_page(item)
            if not sayfa or item.get('iptal_edildi'):
                continue
            bitis = _bitis(item)
            if bitis and bitis <= simdi:
                continue
        except Exception:
            continue
        anahtar, girdi, png = sayfa[0], {}, None
        try:
            kurum = kurum_anahtari(item.get('kurum', ''))
            if kurum:
                if kurum not in logolar:
                    yerel = _logo_yerelde(item) or _onbellekte(item)
                    png = None
                    ag = not yerel and _logo_adresi(item) is not None  # yalnızca gerçek indirme denemesi sayılır
                    if yerel or (ag and indirme < en_cok_indirme and ardisik_hata < 8):
                        if ag:
                            indirme += 1
                        png = _logo_png(item)
                        if ag:
                            ardisik_hata = 0 if png else ardisik_hata + 1
                    ad = None
                    if png:
                        ad = hashlib.sha1(kurum.encode('utf-8')).hexdigest()[:12]
                        (logo_klasoru / f'{ad}.webp').write_bytes(_webp_kare(png))
                    logolar[kurum] = (png, f'ilan/logo/{ad}.webp' if ad else None)
                png, yol = logolar[kurum]
                if yol:
                    girdi['logo'] = yol
        except Exception as hata:
            png = None
            print(f'Uyarı: kurum logosu üretilemedi ({item.get("kurum")}): {hata}')
        try:
            kart, yuk = _kart_webp(_kart_png(item, simdi, png))
            (kart_klasoru / f'{anahtar}.webp').write_bytes(kart)
            girdi['kart'] = f'ilan/kart/{anahtar}.webp'
            girdi['kart_yukseklik'] = yuk
        except Exception as hata:
            print(f'Uyarı: ilan kartı üretilemedi ({item.get("id")}): {hata}')
        if girdi:
            sonuc[anahtar] = girdi
    return sonuc

def elle_kurallar():
    """config.json 'elle': {'gizle': [kimlik], 'alanlar': {kimlik: {alan: değer}}} — kullanıcının elle verdiği kararlar."""
    try:
        elle = json.loads((ROOT / 'config.json').read_text(encoding='utf-8')).get('elle') or {}
    except (OSError, ValueError):
        elle = {}
    return set(elle.get('gizle') or []), dict(elle.get('alanlar') or {})


def elle_uygula(ilanlar):
    """Elle gizlenen kayıtlar sitede hiç yer almaz; elle düzeltilen alanlar (örn. yanlış son tarih) kaydın üzerine yazılır."""
    gizle, alanlar = elle_kurallar()
    try:   # 19 Ekim 2026: Gemini'nin resmî belgeden okuduğu alanlar (denetim/yz.json); elle düzeltmeler yine üstte
        import yz_isle
        ilanlar = [yz_isle.uygula(i) for i in ilanlar]
    except Exception as hata:
        print(f'Uyarı: Gemini alanları uygulanamadı: {hata}')
    ilanlar = [dict(i, **alanlar.get(i.get('id'), {})) for i in ilanlar if i.get('id') not in gizle]
    # 23 Kasım 2026: bilgisi tamamlanmamış ilan sitede yer almaz (yayin_tamlik); tamamlanınca kendiliğinden girer.
    from yayin_tamlik import eksik
    for i in ilanlar:
        if eksik(i):
            print(f"Sitede yayınlanmadı ({eksik(i)}): {i.get('baslik', '')}")
    return [i for i in ilanlar if not eksik(i)]


def main():
    docs = ROOT / 'docs'
    data = json.loads((docs / 'ilanlar.json').read_text(encoding='utf-8'))
    try:
        import liste_verisi
        # Yeniden okunmamış kayıtlar için derleme zamanı düzeltmeleri (belge penceresi, SBB belge alanları); ilanlar.json'a yazılmaz.
        data['ilanlar'] = [liste_verisi.tamamla(i) for i in data.get('ilanlar', [])]
    except Exception as hata:
        print(f'Uyarı: kayıtlar derleme zamanında tamamlanamadı: {hata}')
    ham_ilanlar = data.get('ilanlar', [])   # elle gizlenenler dahil: adresleri yönlendirilir (sayfasiz_yonlendir)
    data['ilanlar'] = elle_uygula(ham_ilanlar)
    urls = [BASE]
    count = 0
    from siniflandir import akademik_ilan
    gorseller = {}
    kopyalar = {}
    try:
        import kopya
        kopyalar = kopya.kopya_bul(data.get('ilanlar', []))
        print(f'{len(kopyalar["kopya_of"])} kopya ilan (kaynaklar arası) birleştirildi.')
        data['ilanlar'] = kopya.birlestir(data.get('ilanlar', []), kopyalar)   # esas kaydın eksikleri kopyalardan
    except Exception as hata:
        print(f'Uyarı: kopya ilanlar bulunamadı: {hata}')
    kimlik_harita = {i.get('id'): i for i in data.get('ilanlar', [])}
    try:
        gorseller = gorselleri_uret(data.get('ilanlar', []), docs, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: ilan görselleri üretilemedi: {hata}')
    (docs / 'ilan').mkdir(parents=True, exist_ok=True)
    kurum_adresleri = []
    try:
        import kurum_sayfasi
        sonuc = kurum_sayfasi.kurum_sayfalarini_uret(data.get('ilanlar', []), docs, gorseller, datetime.now(TR), kopyalar, ROOT / 'denetim' / 'kurum-arsivi.json')
        kurum_adresleri = sonuc[2]
        for anahtar, alan in kurum_sayfasi.kart_meta(data.get('ilanlar', []), sonuc[3], kopyalar).items():
            gorseller.setdefault(anahtar, {}).update(alan)
    except Exception as hata:
        print(f'Uyarı: kurum sayfaları üretilemedi: {hata}')
    (docs / 'ilan' / 'gorseller.json').write_text(json.dumps(gorseller, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    liste = None
    try:
        import liste_verisi
        liste = liste_verisi.uret(data.get('ilanlar', []), gorseller, docs, datetime.now(TR), data.get('guncelleme'), kopyalar, data.get('kaynak_durumlari'))
    except Exception as hata:
        print(f'::warning::liste.json üretilemedi: {hata}')
    kayitlar = (liste or {}).get('ilanlar') or []
    paylasilan = set(data.get('telegram_gonderilen') or [])
    kayit_haritasi = {k['key']: k for k in kayitlar + ((liste or {}).get('akademik') or [])}
    gorunen = [k for k in kayitlar if not k.get('kopya_of')]
    sayfa_anahtarlari, degisim, haritada_olmayan = set(), {}, set()
    ilgili_bilgi = {}   # ilan anahtarı -> (kayıt, liste kaydı, görsel): 'İlgili sayfalar' satırı site haritası belli olunca eklenir
    for item in data.get('ilanlar', []):
        result = detail_page(item)
        if not result:
            if akademik_ilan(item):
                _sayfayi_kaldir(docs, item)
                from siniflandir import kurum_ici
                if kurum_ici(item) and {item.get('id'), *item.get('kaynak_kimlikleri', [])} & paylasilan:
                    try:
                        anahtar, icerik_ = kurum_ici_sayfasi(item)   # Telegram'da paylaşılmış bağlantı 404 vermesin
                        (docs / 'ilan' / anahtar).mkdir(parents=True, exist_ok=True)
                        (docs / 'ilan' / anahtar / 'index.html').write_text(icerik_, encoding='utf-8')
                    except Exception as hata:
                        print(f'Uyarı: kurum içi ilan sayfası yazılamadı ({item.get("id")}): {hata}')
            continue
        kayit = kayit_haritasi.get(result[0])
        try:
            benzer = benzer_ilanlar(kayit, gorunen)
        except Exception as hata:
            benzer = []
            print(f'Uyarı: benzer ilanlar bulunamadı ({result[0]}): {hata}')
        try:
            sayfa_kopya = kopya.sayfa_bilgisi(kopyalar, item, kimlik_harita)
        except Exception as hata:
            sayfa_kopya = None
            print(f'Uyarı: kopya notu yazılamadı ({result[0]}): {hata}')
        orijinal = kimlik_harita.get(item.get('duzeltme_of'))
        if orijinal is not None:   # düzeltme duyurusu ayrı ilan gibi dizinlenmez; orijinal (ya da onun esas kaydı) kanoniktir
            orijinal = kimlik_harita.get((kopyalar.get('kopya_of') or {}).get(orijinal.get('id')), orijinal)
            o_sayfa = detail_page(orijinal)
            if o_sayfa:
                sayfa_kopya = {'rol': 'duzeltme', 'birincil': o_sayfa[0]}
        result = detail_page(item, gorseller.get(result[0]), kayit, benzer, None, sayfa_kopya)
        key, content = result
        folder = docs / 'ilan' / key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'index.html').write_text(content, encoding='utf-8')
        sayfa_anahtarlari.add(key)
        ilgili_bilgi[key] = (item, kayit, gorseller.get(key))
        if (sayfa_kopya or {}).get('rol') not in ('ikincil', 'duzeltme') and not dizinlenmez(item):   # kopya/düzeltme ve zayıf sayfa haritaya girmez
            urls.append(BASE + 'ilan/' + key + '/')
            degisim[urls[-1]] = max(str(item.get(a) or '')[:10] for a in ('ilk_gorulme', 'detay_guncelleme', 'guncelleme'))
            if str(item.get('son_tarih') or '9') < datetime.now(TR).date().isoformat():
                degisim[urls[-1]] = max(degisim[urls[-1]], str(item['son_tarih'])[:10])   # kapanınca sayfa değişti: Google yeniden okusun
        else:
            haritada_olmayan.add(key)   # ana sayfadaki statik ilan satırlarına da girmez
        count += 1
    gizli_takma = {}
    try:
        gizli_takma = yonlendirmeleri_yaz(docs, ham_ilanlar, sayfa_anahtarlari, elle_kurallar()[0], haritada_olmayan)
    except Exception as hata:
        print(f'Uyarı: eski ilan bağlantıları yönlendirilemedi: {hata}')
    try:   # sosyal medya profillerindeki kısa adresler (kpsstercihi.com/ig/ ...): hangi platformdan gelindiği ölçülür
        import sosyal_baglanti
        sosyal_baglanti.bio_sayfalari_yaz(docs)
    except Exception as hata:
        print(f'Uyarı: profil yönlendirmeleri yazılamadı: {hata}')
    try:
        import eski_belgeler   # eski SBB belge adresleri: docs/404.html ilan sayfasına yönlendirir
        eski_belgeler.yaz(docs, ham_ilanlar, _sayfa_anahtari, sayfa_anahtarlari, takma=gizli_takma)
    except Exception as hata:
        print(f'Uyarı: eski belge adresleri yönlendirilemedi: {hata}')
    if (docs / 'kurum' / 'index.html').is_file():
        urls.append(BASE + 'kurum/')   # A-Z kurum listesi
    urls += kurum_adresleri
    try:
        from puan_sayfalari import puan_sayfalarini_uret
        urls += puan_sayfalarini_uret(docs, BASE, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR))   # kadro/düzey sayfalarında açık ilanlar
    except Exception as hata:
        print(f'Uyarı: taban puanı sayfaları üretilemedi: {hata}')
    if BASE + 'puanlar/' not in urls:
        urls.insert(1, BASE + 'puanlar/')   # tercih robotu sayfası haritada yoktu
    if BASE + 'katiplik/' not in urls:
        urls.insert(2, BASE + 'katiplik/')   # klavye sınavı simülasyonu
    for alt in ('oyunlar', 'antrenman', 'dersler'):   # katiplik alt sayfaları, katiplik/ adresinin hemen ardına
        if BASE + f'katiplik/{alt}/' not in urls:
            urls.insert(urls.index(BASE + 'katiplik/') + 1, BASE + f'katiplik/{alt}/')
    try:
        import katiplik_sayfalari   # resmî sınav metinleri, değerlendirme kriterleri, sınav rehberi (aramadan trafik)
        urls += katiplik_sayfalari.yaz(docs, BASE)
    except Exception as hata:
        print(f'Uyarı: katiplik sayfaları üretilemedi: {hata}')
    try:
        import akademik_sayfasi   # Akademik menüden çıktı; aramadan gelenler için taranabilir liste
        urls += akademik_sayfasi.yaz(docs, BASE, (liste or {}).get('akademik') or [], datetime.now(TR))
        degisim[BASE + 'akademik/'] = datetime.now(TR).date().isoformat()
    except Exception as hata:
        print(f'Uyarı: akademik sayfası üretilemedi: {hata}')
    for u in urls:   # katiplik simülasyonunda günün metni her gün değişir
        if u == BASE + 'katiplik/':
            degisim[u] = datetime.now(TR).date().isoformat()
    try:
        import arama_indeksi   # ilan belgelerinin kelime dizini: meslek yalnız PDF'te geçen ilanlar da aranabilsin
        arama_indeksi.yaz(data.get('ilanlar', []), docs)
    except Exception as hata:
        print(f'Uyarı: arama dizini üretilemedi: {hata}')
    try:
        import yz_gorunurluk   # yapay zekâ asistanları için düz metin özet (llms.txt) ve eski SSS adresi
        sss_html = yz_gorunurluk.sss_sayfasi(BASE)   # sorular Hakkımızda sayfasında; eski adres oraya yönlenir
        (docs / 'sss').mkdir(exist_ok=True)
        (docs / 'sss' / 'index.html').write_text(sss_html, encoding='utf-8')
        import bilgi_sayfalari   # gizlilik / hakkımızda: AdSense ve Google için ayrı, taranabilir adresler
        bilgi_adresleri = bilgi_sayfalari.yaz(docs, BASE)
        urls += bilgi_adresleri
        degisim.update({u: bilgi_sayfalari.GUNCELLEME for u in bilgi_adresleri})
        import sonuc_takip   # kurum sitelerinde yayımlanan sonuç duyuruları
        urls += sonuc_takip.yaz(docs, BASE)
        import rehberler   # özgün rehber yazıları (/rehber/)
        rehber_adresleri = rehberler.yaz(docs, BASE, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR))   # açık ilan blokları için statik ana sayfayla aynı veri
        urls += rehber_adresleri
        degisim.update({u: rehberler.GUNCELLEMELER.get(u.rstrip('/').rsplit('/', 1)[-1], rehberler.GUNCELLEME) for u in rehber_adresleri})
        sayfali = sayfa_anahtarlari
        import puan_sayfalari
        puan_bilgileri = puan_sayfalari.kisa_bilgiler(docs)
        (docs / 'llms.txt').write_text(yz_gorunurluk.llms_metni(gorunen, BASE, datetime.now(TR), sayfali, puan_bilgileri=puan_bilgileri), encoding='utf-8')
        (docs / 'llms-full.txt').write_text(yz_gorunurluk.llms_tam_metni(gorunen, BASE, datetime.now(TR), sayfali, puan_bilgileri), encoding='utf-8')
    except Exception as hata:
        print(f'Uyarı: llms.txt / SSS üretilemedi: {hata}')
    forum_adresleri = []
    try:   # forum soru/konu sayfaları (FORUM_DIZINLE kapalıyken hepsi noindex, haritada yok); API hatası derlemeyi düşürmez
        import forum_seo
        forum_adresleri = forum_seo.yaz(docs, BASE)
    except Exception as hata:
        print(f'Uyarı: forum SEO sayfaları üretilemedi: {hata}')
    try:   # forum kabuğu (içerik forum.js ile gelir; FORUM_DIZINLE kapalıyken noindex olduğundan site haritasına girmez)
        import forum_sayfasi
        _, forum_html = forum_sayfasi.forum_sayfasi(BASE)
        (docs / 'forum').mkdir(exist_ok=True)
        (docs / 'forum' / 'index.html').write_text(forum_html, encoding='utf-8')
    except Exception as hata:
        print(f'Uyarı: forum sayfası üretilemedi: {hata}')
    try:
        import analiz_sayfalari   # özgün veri analizleri (/analiz/): AdSense için siteye özgü içerik
        asil_ilanlar = [i for i in data.get('ilanlar', []) if i.get('id') not in (kopyalar.get('kopya_of') or {})]
        analiz_adresleri = analiz_sayfalari.yaz(docs, BASE, asil_ilanlar, datetime.now(TR))
        urls += analiz_adresleri
        degisim.update({u: datetime.now(TR).date().isoformat() for u in analiz_adresleri})   # sayfada da 'Güncelleme: bugün' yazar
    except Exception as hata:
        print(f'Uyarı: analiz sayfaları üretilemedi: {hata}')
    try:
        import il_sayfalari   # kalıcı il sayfaları (/il/): açık ilanlar + yerleştirme geçmişi; kurum ve taban puanı sayfalarından sonra (bağlantı denetimi)
        urls += il_sayfalari.yaz(docs, BASE, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR), data.get('ilanlar'), kopyalar)
    except Exception as hata:
        print(f'Uyarı: il sayfaları üretilemedi: {hata}')
    try:
        import meslek_sayfalari   # kalıcı meslek sayfaları (/meslek/): ilan bitse de adres yaşar; taban puanı sayfalarından sonra (bağlantı denetimi)
        urls += meslek_sayfalari.yaz(docs, BASE, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR), data.get('ilanlar'), kopyalar)
    except Exception as hata:
        print(f'Uyarı: meslek sayfaları üretilemedi: {hata}')
    try:
        import puan_sarti   # puan şartı metni kısa kayıtta yok: ham ilanlardan okunur
        puan_sarti.ham_kaydet(data.get('ilanlar', []), lambda i: _sayfa_anahtari(i.get('link')) or _sayfa_anahtari(i.get('id')))
    except Exception as hata:
        print(f'Uyarı: puan şartı verisi hazırlanamadı: {hata}')
    try:
        import alim_sayfalari   # kamu personel alımı liste sayfaları (/kamu-personel-alimi/): düzey, KPSS şartı ve ilan türüne göre açık ilanlar
        urls += alim_sayfalari.yaz(docs, BASE, gorunen, sayfa_anahtarlari, None, datetime.now(TR))   # noindex sayfalar da sayılır: ana sayfa 84, burası 81 diyordu
    except Exception as hata:
        print(f'Uyarı: kamu personel alımı sayfaları üretilemedi: {hata}')
    try:
        import puanla_sayfalari   # 'KPSS 60 puanla nereye girilir' (/kpss-puanla/): taban puan sayfalarından sonra (bağlantı denetimi)
        urls += puanla_sayfalari.yaz(docs, BASE, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: KPSS puanla sayfaları üretilemedi: {hata}')
    try:
        import acilan_kadrolar   # yeni tercih kılavuzunun kadroları (/kpss-2026-2-merkezi-atama/): puan, bölüm ve ile göre arama
        urls += acilan_kadrolar.yaz(docs, BASE, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: merkezi atama kadro sayfası üretilemedi: {hata}')
    try:
        import saglik_alimi   # Sağlık Bakanlığı KPSS alımı (/kpss-2026-3-saglik-bakanligi/): nitelik kodu sayfalarından önce (bağlantı denetimi)
        urls += saglik_alimi.yaz(docs, BASE, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: Sağlık Bakanlığı alımı sayfaları üretilemedi: {hata}')
    try:
        import nitelik_sayfalari   # nitelik kodu sayfaları (/nitelik-kodu/): bölüm ve kadro sayfalarından sonra (bağlantı denetimi)
        urls += nitelik_sayfalari.yaz(docs, BASE, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: nitelik kodu sayfaları üretilemedi: {hata}')
    try:   # kurum, il ve taban puanı sayfaları: içeriklerini en son değiştiren ilanın günü (ilan yoksa tarih yazılmaz)
        import kurum_sayfasi
        for u, gun in kurum_sayfasi.SON_DEGISIM.items():
            if gun:
                degisim.setdefault(u, gun)
    except Exception as hata:
        print(f'Uyarı: site haritası tarihleri okunamadı: {hata}')
    bugun = datetime.now(TR).date().isoformat()   # ana sayfa her gün değişir; Google'a tazelik sinyali
    degisim[BASE] = bugun
    try:   # ince şablon sayfaları (kurum/meslek/il/puan) noindex + reklamsız; AdSense 'düşük değer' (15 Kasım 2026)
        import ince_sayfa
        urls, ince = ince_sayfa.suz(docs, BASE, list(dict.fromkeys(urls)))
        print(f'İnce sayfa kalkanı: {len(ince)} sayfa haritadan çıktı')
    except Exception as hata:
        print(f'Uyarı: ince sayfa kalkanı çalışmadı: {hata}')
    try:   # trend taramasından çıkan kısa soru-cevaplar (sosyal/trend-icerik.json); ince sayfa kalkanından sonra
        import trend_icerik
        for yol, gun in trend_icerik.isle(docs, datetime.now(TR)).items():
            degisim[BASE + yol] = max(gun, degisim.get(BASE + yol) or '')
    except Exception as hata:
        print(f'Uyarı: trend metinleri sayfalara eklenemedi: {hata}')
    try:   # ilan sayfalarından dizinlenen meslek / il / kurum / taban puanı sayfalarına tek satır bağlantı (ince sayfa kalkanından sonra: noindex sayfaya bağlanmaz)
        import ilgili_sayfalar
        print(f'İlgili sayfalar satırı: {ilgili_sayfalar.uygula(docs, BASE, set(urls), ilgili_bilgi, datetime.now(TR))} ilan sayfasına eklendi')
    except Exception as hata:
        print(f'Uyarı: ilgili sayfalar satırı eklenemedi: {hata}')
    try:   # dizinlenebilir forum sayfaları (yalnız FORUM_DIZINLE açıksa dolu); ince sayfa kalkanından sonra
        import forum_seo
        urls += forum_adresleri
        degisim.update(forum_seo.SON_DEGISIM)
        if forum_seo.kabuk_dizinli():
            urls.append(BASE + 'forum/')
    except Exception as hata:
        print(f'Uyarı: forum adresleri haritaya eklenemedi: {hata}')
    (docs / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                      + ''.join('<url><loc>' + esc(u) + '</loc>'
                                                + (f'<lastmod>{degisim[u]}</lastmod>' if re.fullmatch(r'\d{4}-\d{2}-\d{2}', degisim.get(u, '')) else '')
                                                + '</url>' for u in dict.fromkeys(urls))
                                      + '</urlset>\n', encoding='utf-8')
    try:   # yeni ilan akışı (RSS): haber okuyucular, toplayıcılar ve yapay zekâ asistanları için
        (docs / 'rss.xml').write_text(rss_xml(gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR)), encoding='utf-8')
    except Exception as hata:
        print(f'Uyarı: RSS akışı üretilemedi: {hata}')
    try:   # 20 Kasım 2026: bölüm filtresi okunmuş/elle düzeltilmiş tam bölüm listelerini (yz_kadrolar) görsün
        (docs / 'bolum-veri.json').write_text(json.dumps({'ilanlar': data.get('ilanlar', [])}, ensure_ascii=False,
                                                         separators=(',', ':')), encoding='utf-8')
    except Exception as hata:
        print(f'Uyarı: bölüm verisi yazılamadı: {hata}')
    bot = bot_ilanlari(data.get('ilanlar', []))
    (docs / 'bot-ilanlar.json').write_text(json.dumps(bot, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    try:
        from sosyal_paylasim import uret
        uret(data.get('ilanlar', []), datetime.now(TR), docs, BASE)
    except Exception as hata:
        print(f'Uyarı: sosyal paylaşım içeriği üretilemedi: {hata}')
    try:
        import statik_icerik   # JavaScript kapalıyken de ana sayfada ve /puanlar/ sayfasında gerçek içerik
        statik_icerik.yaz(docs, gorunen, sayfa_anahtarlari, haritada_olmayan, datetime.now(TR))
    except Exception as hata:
        print(f'Uyarı: statik ana sayfa içeriği yazılamadı: {hata}')
    try:
        import tercih_haftasi   # tercih haftasında ana sayfa reklamsız, tercih yolunda sabit reklam yalnız altta
        print(f'Tercih haftası reklam düzeni: {tercih_haftasi.uygula(docs, datetime.now(TR))} sayfa değişti')
    except Exception as hata:
        print(f'Uyarı: tercih haftası reklam düzeni uygulanamadı: {hata}')
    print(f'{count} public detail pages and sitemap generated.')


if __name__ == '__main__':
    main()
