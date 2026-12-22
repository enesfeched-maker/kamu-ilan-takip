// İlan kaydı: sitedeki bot-ilanlar.json (30 dk bellekte tutulur).
const SURE_MS = 30 * 60 * 1000;
let onbellek = { zaman: 0, url: '', kayitlar: [] };

export function ilanOnbellekTemizle() { onbellek = { zaman: 0, url: '', kayitlar: [] }; }

export async function ilanKayitlari(env) {
  const url = `${env.SITE_URL || 'https://kpsstercihi.com/'}bot-ilanlar.json`;
  if (onbellek.url === url && Date.now() - onbellek.zaman < SURE_MS) return onbellek.kayitlar;
  try {
    const r = await fetch(url, { cf: { cacheTtl: 1800, cacheEverything: true } });
    if (!r.ok) return onbellek.url === url ? onbellek.kayitlar : [];
    const j = await r.json();
    const kayitlar = Array.isArray(j?.ilanlar) ? j.ilanlar : [];
    onbellek = { zaman: Date.now(), url, kayitlar };
    return kayitlar;
  } catch {
    return onbellek.url === url ? onbellek.kayitlar : [];
  }
}

// anahtar: ilan sayfası anahtarı (UUID, sbb-/iskur-/csb- kimliği).
export function ilanBul(kayitlar, anahtar) {
  const a = String(anahtar || '').toLowerCase();
  if (!a) return null;
  return kayitlar.find((r) => {
    if (String(r.id || '').toLowerCase() === a) return true;
    if ((r.kimlikler || []).some((k) => { k = String(k).toLowerCase(); return k === a || k.endsWith(`i=${a}`); })) return true;
    return String(r.sayfa || '').toLowerCase().endsWith(`/ilan/${a}/`);
  }) || null;
}

const VARLIK = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&#x27;': "'" };
// Listeden düşmüş (süresi geçmiş) ilanın sayfası sitede durur. { durum: 'var' | 'yok' | 'hata', baslik }: başlık sayfanın <title>'ıdır.
export async function ilanSayfasi(env, anahtar) {
  const url = `${env.SITE_URL || 'https://kpsstercihi.com/'}ilan/${encodeURIComponent(String(anahtar).toLowerCase())}/`;
  try {
    const r = await fetch(url, { cf: { cacheTtl: 1800, cacheEverything: true } });
    if (r.status === 404 || r.status === 410) return { durum: 'yok', baslik: '' };
    if (!r.ok) return { durum: 'hata', baslik: '' };
    const m = /<title>([^<]*)<\/title>/i.exec(await r.text());
    const baslik = (m ? m[1] : '').replace(/&(?:amp|lt|gt|quot|#39|#x27);/g, (v) => VARLIK[v]).replace(/\s*[|·]\s*KPSS Tercihi\s*$/i, '').replace(/\s+/g, ' ').trim();
    return { durum: 'var', baslik };
  } catch {
    return { durum: 'hata', baslik: '' };
  }
}

export async function ilanKaydiGetir(env, anahtar) {
  return ilanBul(await ilanKayitlari(env), anahtar);
}
