"""Reviewed, source-linked practical guides; rendered on every site build."""
import json
from pathlib import Path

TARIH = '2026-10-24'
META_BAS = '<div class="guide-meta"><p>'   # künye bu satırın başına eklenir


# 23 Aralık 2026: aynı konuyu bölen üç rehber ana tercih rehberinde birleşti; eski adresler oraya yönlenir.
TASINANLAR = {'kpss-taban-puani-nasil-yorumlanir': 'kpss-tercih', 'kpss-tercih-listesi-nasil-siralanir': 'kpss-tercih', 'kpss-tercih-son-kontrol': 'kpss-tercih'}


def icerikler():
    return json.loads(Path(__file__).with_name('uygulamali_rehberler.json').read_text(encoding='utf-8'))


def yaz(docs, base):
    import site_uret as su
    urls = []
    for r in icerikler():
        url = base + 'rehber/' + r['slug'] + '/'
        schema = {'@context': 'https://schema.org', '@type': 'Article',
                  'headline': r['title'], 'description': r['description'], 'inLanguage': 'tr',
                  'datePublished': TARIH, 'dateModified': r.get('modified', TARIH), 'mainEntityOfPage': url,
                  'author': {'@type': 'Organization', 'name': 'KPSS Tercihi', 'url': base},
                  'publisher': {'@type': 'Organization', 'name': 'KPSS Tercihi', 'url': base}}
        extra = '<link rel="stylesheet" href="../../rehber.css?v=1"><script type="application/ld+json">' + json.dumps(schema, ensure_ascii=False).replace('</', '<\\/') + '</script>'
        head = su.sayfa_basi(r['title'] + ' | KPSS Tercihi', r['description'], su.esc(url), '../../', 'article', ek_head=su.varsayilan_gorsel(extra) + extra)
        body = ('<body class="kurum-page"><a class="skip" href="#icerik">İçeriğe geç</a>'
                + su.ust_html('../../') + r['body'].replace(META_BAS, META_BAS + f'<a href="/hakkimizda/">{su.EDITOR}</a> · ', 1)
                + su.alt_html('../../') + '</body></html>')
        dest = Path(docs)/'rehber'/r['slug']/'index.html'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(head + body, encoding='utf-8')
        urls.append(url)
    for eski, yeni in TASINANLAR.items():
        dest = Path(docs)/'rehber'/eski/'index.html'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(su.yonlendirme_sayfasi(f'{base}rehber/{yeni}/', 'Bu rehber'), encoding='utf-8')
    return urls
