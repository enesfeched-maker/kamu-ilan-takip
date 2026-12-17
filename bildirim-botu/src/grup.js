// Sohbet grubunun koruması (t.me/kpsstercihisohbet): dış bağlantı, cep telefonu ve T.C. kimlik numarası içeren
// üye mesajını siler, odaya kısa bir uyarı bırakıp onu da kaldırır. İçerik loglanmaz, saklanmaz.
import { tg } from './telegram.js';

const UYARI_SANIYE = 20;
const IZINLI_ALAN = /(^|\.)(kpsstercihi\.com|gov\.tr|edu\.tr|bel\.tr|pol\.tr)$/;
const IZINLI_TELEGRAM = /^(kpsstercihi|kpsstercihisohbet|kamuilanibot)$/i;
// Telegram'ın bağlantı saymadığı yazımlar için yedek (entity gelmezse).
const BAGLANTI = /(?:https?:\/\/|www\.|t\.me\/|telegram\.me\/|wa\.me\/|chat\.whatsapp\.com\/)\S+/gi;

const UYARI = {
  baglanti: 'Mesaj silindi: grupta yalnız resmî kurum (gov.tr) ve kpsstercihi.com bağlantıları paylaşılabilir.',
  telefon: 'Mesaj silindi: kendi güvenliğin için telefon numarası paylaşma.',
  kimlik: 'Mesaj silindi: kendi güvenliğin için T.C. kimlik numarası paylaşma.',
};

export function izinliBaglanti(adres) {
  let u;
  try {
    u = new URL(/^[a-z][a-z0-9+.-]*:/i.test(adres) ? adres : 'https://' + adres);
  } catch {
    return false;
  }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return false;
  const alan = u.hostname.toLowerCase().replace(/^www\./, '');
  if (alan === 't.me' || alan === 'telegram.me') return IZINLI_TELEGRAM.test(u.pathname.split('/')[1] || '');
  return IZINLI_ALAN.test(alan);
}

export function tcKimlikMi(s) {
  if (!/^[1-9]\d{10}$/.test(s)) return false;
  const d = [...s].map(Number);
  const tek = d[0] + d[2] + d[4] + d[6] + d[8];
  const cift = d[1] + d[3] + d[5] + d[7];
  return (((tek * 7 - cift) % 10) + 10) % 10 === d[9] && d.slice(0, 10).reduce((a, b) => a + b, 0) % 10 === d[10];
}

// Silme nedeni: 'baglanti' | 'telefon' | 'kimlik' | null
export function silmeNedeni(m) {
  const metin = m.text || m.caption || '';
  const isaretler = m.entities || m.caption_entities || [];
  const adresler = metin.match(BAGLANTI) || [];
  for (const i of isaretler) {
    if (i.type === 'text_link') adresler.push(i.url);
    if (i.type === 'url') adresler.push(metin.slice(i.offset, i.offset + i.length));
  }
  for (const satir of (m.reply_markup && m.reply_markup.inline_keyboard) || []) {
    for (const dugme of satir) if (dugme.url) adresler.push(dugme.url);
  }
  if (adresler.some((a) => !izinliBaglanti(a))) return 'baglanti';
  if (m.contact) return 'telefon';
  // İzinli bağlantının içindeki rakamlar (ilan numarası vb.) telefon/kimlik sanılmasın.
  const duz = adresler.reduce((t, a) => t.split(a).join(' '), metin);
  if ((duz.match(/(?<!\d)\d{11}(?!\d)/g) || []).some(tcKimlikMi)) return 'kimlik';
  if (/(?<!\d)(?:\+?90[\s.-]?|0)?\(?5\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}(?!\d)/.test(duz)) return 'telefon';
  return null;
}

async function yoneticiMi(env, m) {
  if (m.sender_chat) return m.sender_chat.id === m.chat.id; // anonim yönetici grup adına yazar
  if (!m.from) return false;
  const uye = await tg(env, 'getChatMember', { chat_id: m.chat.id, user_id: m.from.id });
  return uye.status === 'creator' || uye.status === 'administrator';
}

const bekle = (ms) => new Promise((r) => setTimeout(r, ms));

export async function grupMesaji(env, m, ctx, beklet = bekle) {
  const grup = String(env.GRUP_ADI || '').toLowerCase();
  if (!grup || !m || !m.chat || m.chat.type !== 'supergroup' || String(m.chat.username || '').toLowerCase() !== grup) return;
  const neden = silmeNedeni(m);
  if (!neden || (await yoneticiMi(env, m))) return;
  await tg(env, 'deleteMessage', { chat_id: m.chat.id, message_id: m.message_id });
  const params = { chat_id: m.chat.id, text: UYARI[neden], disable_notification: true };
  if (m.is_topic_message && m.message_thread_id) params.message_thread_id = m.message_thread_id;
  const uyari = await tg(env, 'sendMessage', params);
  const kaldir = async () => {
    await beklet(UYARI_SANIYE * 1000);
    try {
      await tg(env, 'deleteMessage', { chat_id: m.chat.id, message_id: uyari.message_id });
    } catch (e) {
      console.log('grup uyarısı silinemedi:', e && e.kod);
    }
  };
  if (ctx && ctx.waitUntil) ctx.waitUntil(kaldir());
  else await kaldir();
}
