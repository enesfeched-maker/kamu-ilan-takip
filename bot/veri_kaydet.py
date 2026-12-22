"""Persist the generated registry without publishing Git conflict markers."""
import json
import os
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

from eski_belgeler import isle as isle_eski_belgeler

PATH = 'docs/ilanlar.json'
ARSIV_PATH = 'denetim/kurum-arsivi.json'   # her sayfası olmuş kurumun adresi (bot/kurum_arsivi.py); yalnız büyür


def merge_reminders(values, aliases):
    result=set(values)
    for value in values:
        try:
            ident, deadline=json.loads(value)
            if ident in aliases:
                result.add(json.dumps([aliases[ident],deadline],ensure_ascii=False))
        except (ValueError,TypeError):
            continue
    return sorted(result)


def olu_bekleyeni_at(pending, kayitlar, yeni):
    """Taramanın sıradan düşürdüğü ilan birleştirmede geri gelmesin (20 Aralık 2026: süresi dolmuş ve yayından kalkmış 8 ilan
    sırada görünüyor, bekçi boşuna 'gönderim takıldı' diyordu). Yeni durumun hiç görmediği (araya giren taramanın eklediği) kayıt korunur."""
    bugun, sirada = str(yeni.get('guncelleme') or '')[:10], set(yeni.get('telegram_bekleyen') or [])
    canli, bilinen = set(yeni.get('canli_kimlikler') or []), {i['id'] for i in yeni.get('ilanlar') or []}
    def olu(x):
        kayit = kayitlar.get(x)
        if kayit and not kayit.get('duyuru_turu') and kayit.get('son_tarih') and kayit['son_tarih'] < bugun:
            return True
        return bool(canli) and x not in sirada and x not in canli and (kayit is None or x in bilinen)
    return {x for x in pending if not olu(x)}


def merge_registry(a, b):
    # Prefer the most recently checked detail per record; never forget a sent ID.
    version = max(int(a.get('telegram_yayin_surumu',1)), int(b.get('telegram_yayin_surumu',1)))
    histories = [s for s in (a,b) if int(s.get('telegram_yayin_surumu',1)) == version]
    merged = {}
    for state in sorted([a, b], key=lambda s: s.get('guncelleme') or ''):
        for item in state.get('ilanlar', []):
            old = merged.get(item['id'])
            # A cached PDF can be reprocessed with a corrected parser without
            # pretending that the original document was fetched more recently.
            # Preserve that upgrade when merging with an older parser's output.
            def detail_order(record):
                version=int(record.get('sbb_detay_surumu',0)) if record.get('kaynak_turu')=='sbb' else int(record.get('iskur_detay_surumu',0)) if record.get('kaynak_turu')=='iskur' else 0
                return version,record.get('detay_guncelleme') or ''
            if old and detail_order(old) > detail_order(item):
                item = {**item, **old}
            if old and old.get('iptal_edildi') and not item.get('iptal_edildi'):
                item={**item,'iptal_edildi':old['iptal_edildi']}  # iptal işareti hiçbir birleşmede kaybolmaz
            if old:
                item={**item,'kaynak_kimlikleri':sorted(set(old.get('kaynak_kimlikleri',[])+item.get('kaynak_kimlikleri',[])))}
                refs={s['link']:s for obj in (old,item) for s in obj.get('kaynaklar',[]) if s.get('link')}
                if refs:
                    item['kaynaklar']=list(refs.values())
                item=isle_eski_belgeler(dict(item), old)   # iki taraftaki eski belge özetleri birleşir
            merged[item['id']] = item
    sent = set().union(*(set(s.get('telegram_gonderilen',[])) for s in histories))
    aliases={alias:i['id'] for i in merged.values() for alias in i.get('kaynak_kimlikleri',[]) if alias!=i['id']}
    for alias,hedef in aliases.items():
        eski=merged.pop(alias,None)
        if eski and eski.get('iptal_edildi') and hedef in merged and not merged[hedef].get('iptal_edildi'):
            merged[hedef]['iptal_edildi']=eski['iptal_edildi']  # takma ada dönüşen orijinalin iptal işareti korunur
    sent.update(aliases[x] for x in list(sent) if x in aliases)
    pending = set().union(*(set(s.get('telegram_bekleyen',[])) for s in histories)) - sent
    pending={aliases.get(x,x) for x in pending}-sent
    pending=olu_bekleyeni_at(pending, merged, sorted([a, b], key=lambda s: s.get('guncelleme') or '')[-1])
    # Telegram message_id kayıtları gönderim geçmişi gibidir: asla silinmez, her iki durumun birleşimi alınır.
    mesajlar={}
    for state in sorted([a, b], key=lambda s: s.get('guncelleme') or ''):
        mesajlar.update({k:v for k,v in (state.get('telegram_mesajlari') or {}).items() if v})
    yanitlar={}
    for state in sorted([a, b], key=lambda s: s.get('guncelleme') or ''):
        for k,v in (state.get('telegram_duyuru_yanitlari') or {}).items():
            yanitlar[k]=max(str(v),yanitlar.get(k,''))
    return {'guncelleme': max(a.get('guncelleme') or '', b.get('guncelleme') or ''),
            'ilanlar': sorted(merged.values(), key=lambda i: i.get('son_tarih') or '9999'),
            'telegram_gonderilen': sorted(sent), 'telegram_bekleyen': sorted(pending),
            'telegram_yayin_surumu': version,
            'telegram_mesajlari': dict(sorted(mesajlar.items())),
            'telegram_duyuru_yanitlari': dict(sorted(yanitlar.items())),
            'telegram_toplu_hatirlatma_gunu': max([g for g in (a.get('telegram_toplu_hatirlatma_gunu'), b.get('telegram_toplu_hatirlatma_gunu')) if g] or [None]),
            # 12 Ekim 2026: bu anahtar birleştirmede düşüyordu; akşam kartı her turda yeniden gönderilebilirdi.
            'telegram_aksam_gunu': max([g for g in (a.get('telegram_aksam_gunu'), b.get('telegram_aksam_gunu')) if g] or [None]),
            # 22 Aralık 2026: bu anahtar da düşüyordu; iki ilan arasındaki bekleme (ilan_hakki) hiç uygulanmıyordu.
            'telegram_son_ilan': max([z for z in (a.get('telegram_son_ilan'), b.get('telegram_son_ilan')) if z] or [None]),
            'telegram_hatirlatilan': merge_reminders(set().union(*(set(s.get('telegram_hatirlatilan',[])) for s in histories)),aliases),
            'kaynak_baslangiclari': sorted(set(a.get('kaynak_baslangiclari',[])) | set(b.get('kaynak_baslangiclari',[]))),
            'canli_kimlikler': sorted({aliases.get(x,x) for x in sorted([a,b],key=lambda s:s.get('guncelleme') or '')[-1].get('canli_kimlikler',[])}),
            'kaynak_durumlari': {**a.get('kaynak_durumlari',{}), **b.get('kaynak_durumlari',{})}}


def git(*args, check=True, capture=False):
    return subprocess.run(['git', *args], check=check, text=True, encoding='utf-8',
                          stdout=subprocess.PIPE if capture else None,
                          env={**os.environ, 'GIT_EDITOR': 'true'})


def write(state):
    Path(PATH).write_text(json.dumps(state, ensure_ascii=False, indent=1)+'\n', encoding='utf-8')


# Her taramada değişen zaman damgaları; tek başına commit gerektirmez.
OYNAK_ALANLAR = {'detay_guncelleme', 'kontrol', 'yerel_kontrol'}
ZAMAN_YENILEME = timedelta(hours=3)


def anlamli(state):
    def temizle(obj):
        if isinstance(obj, dict):
            return {k: temizle(v) for k, v in obj.items() if k not in OYNAK_ALANLAR}
        if isinstance(obj, list):
            return [temizle(v) for v in obj]
        return obj
    return temizle({k: v for k, v in state.items() if k != 'guncelleme'})


def commit_gerekli(remote, state):
    """Gerçek veri değiştiyse ya da zaman damgaları 3 saatten eskiyse kaydet."""
    if anlamli(remote) != anlamli(state):
        return True
    try:
        eski = datetime.fromisoformat(remote['guncelleme'])
        yeni = datetime.fromisoformat(state['guncelleme'])
    except (KeyError, TypeError, ValueError):
        return True
    return yeni - eski >= ZAMAN_YENILEME


YZ_PATH = 'denetim/yz.json'
LOGO_DIR = 'docs/assets/kurum-logolari'


def _uzak_json(yol):
    sonuc = git('show', 'origin/main:' + yol, check=False, capture=True)
    try:
        return json.loads(sonuc.stdout) if sonuc.returncode == 0 else {}
    except ValueError:
        return {}


def ek_dosyalari_birlestir(state=None):
    """Gemini sonuçları (kayıt başına en yeni okuma) ve logo arşivi (kurum anahtarı birleşimi) uzak main ile birleştirilir;
    değişen yollar döner. 19 Ekim 2026: yapay zekâ adımı aynı tarama içinde çalışır, sonuçları bu commit'le kalıcı olur."""
    yollar = []
    if Path(YZ_PATH).exists():
        yerel = json.loads(Path(YZ_PATH).read_text(encoding='utf-8'))
        uzak = _uzak_json(YZ_PATH)
        birlesik = dict(uzak)
        for k, v in yerel.items():
            if str(v.get('zaman') or '') >= str((uzak.get(k) or {}).get('zaman') or ''):
                birlesik[k] = v
        Path(YZ_PATH).write_text(json.dumps(dict(sorted(birlesik.items())), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        if birlesik != uzak:
            yollar.append(YZ_PATH)
    manifest = Path(LOGO_DIR) / 'kaynaklar.json'
    if manifest.exists():
        yerel = json.loads(manifest.read_text(encoding='utf-8'))
        uzak = _uzak_json(f'{LOGO_DIR}/kaynaklar.json')
        yeni = {k: v for k, v in yerel.items() if k not in uzak}
        if yeni:
            birlesik = {**uzak, **yeni}   # eklenme sırası korunur
            manifest.write_text(json.dumps(birlesik, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            yollar += [str(manifest)] + [f'{LOGO_DIR}/{v["dosya"]}' for v in yeni.values() if v.get('dosya')]
    if state:   # kurum adresleri arşivi: kayıt silinse de kurum sayfasının adresi 404 vermesin (18 Kasım 2026)
        try:
            import kurum_arsivi
            uzak = kurum_arsivi.birlestir(kurum_arsivi.coz(_uzak_json(ARSIV_PATH)))
            birlesik = kurum_arsivi.birlestir(uzak, kurum_arsivi.oku(ARSIV_PATH), kurum_arsivi.ilanlardan(state.get('ilanlar') or []))
            if birlesik != uzak:
                kurum_arsivi.yaz(birlesik, ARSIV_PATH)
                yollar.append(ARSIV_PATH)
        except Exception as hata:   # arşiv tarama kaydını asla düşürmez
            print(f'Uyarı: kurum arşivi güncellenemedi: {hata}')
        try:   # 2 Aralık 2026: Claude okuma rutini saatle değil, bu dosyanın değişmesiyle uyanır (okuma_istegi.istek_guncelle)
            import okuma_istegi
            veri = json.loads(Path(YZ_PATH).read_text(encoding='utf-8')) if Path(YZ_PATH).exists() else _uzak_json(YZ_PATH)
            istek = okuma_istegi.istek_guncelle(state, veri, _uzak_json(okuma_istegi.ISTEK))
            if istek:
                Path(okuma_istegi.ISTEK).write_text(json.dumps(istek, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
                yollar.append(okuma_istegi.ISTEK)
                print(f'Claude okuma isteği: {len(istek["yeni"])} yeni ilan; rutin uyandırılıyor.')
        except Exception as hata:   # istek tarama kaydını asla düşürmez
            print(f'Uyarı: Claude okuma isteği yazılamadı: {hata}')
    return yollar


def main():
    state = json.loads(Path(PATH).read_text(encoding='utf-8'))
    git('config', 'user.name', 'ilan-bot')
    git('config', 'user.email', 'ilan-bot@users.noreply.github.com')
    for deneme in range(3):
        if git('fetch', 'origin', 'main', check=deneme == 2).returncode:   # geçici ağ hatası taramayı düşürmesin
            time.sleep(10)
            continue
        remote = json.loads(git('show', 'origin/main:'+PATH, capture=True).stdout)
        state = merge_registry(remote, state)
        write(state)
        ekler = ek_dosyalari_birlestir(state)
        if not commit_gerekli(remote, state) and not ekler:
            print('Yalnızca zaman damgaları değişti; commit atlanıyor.')
            return
        # Dizini uzak main'e eşitle: tek commit, rebase çakışması yok.
        git('reset', '--mixed', '--quiet', 'origin/main')
        git('add', PATH, *ekler)
        git('commit', '--quiet', '-m', 'ilanlar güncellendi')
        if git('push', 'origin', 'HEAD:main', check=False).returncode == 0:
            print('Registry saved; sent and pending histories preserved.')
            return
    raise RuntimeError('Registry push failed after three attempts; valid local data retained.')


if __name__ == '__main__':
    main()
