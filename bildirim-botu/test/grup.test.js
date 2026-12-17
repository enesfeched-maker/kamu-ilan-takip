import test from 'node:test';
import assert from 'node:assert/strict';
import worker from '../src/index.js';
import { grupMesaji, izinliBaglanti, silmeNedeni, tcKimlikMi } from '../src/grup.js';

const GRUP = { id: -100777, type: 'supergroup', username: 'kpsstercihisohbet' };
const ENV = { BOT_TOKEN: 'TEST_TOKEN', WEBHOOK_SECRET: 'gizli', GRUP_ADI: 'kpsstercihisohbet' };
const mesaj = (text, ek = {}) => ({ message_id: 5, chat: GRUP, from: { id: 42 }, text, ...ek });

// getChatMember yanıtı ayarlanabilen küçük Telegram taklidi.
async function telegramla(durum, is) {
  const asil = globalThis.fetch;
  const cagrilar = [];
  globalThis.fetch = async (url, init) => {
    const method = String(url).split('/').pop();
    cagrilar.push({ method, params: JSON.parse(init.body) });
    const result = method === 'getChatMember' ? { status: durum } : method === 'sendMessage' ? { message_id: 90 } : true;
    return new Response(JSON.stringify({ ok: true, result }));
  };
  try {
    await is();
  } finally {
    globalThis.fetch = asil;
  }
  return cagrilar;
}
const beklemeden = async () => {};

test('bağlantı izni: resmî kurum ve kendi adreslerimiz', () => {
  for (const a of ['https://kpsstercihi.com/x', 'www.osym.gov.tr', 'https://ais.osym.gov.tr/', 't.me/kpsstercihi/752', 'https://t.me/kpsstercihisohbet']) {
    assert.equal(izinliBaglanti(a), true, a);
  }
  for (const a of ['https://ornek.com', 't.me/baskakanal', 't.me/+abc', 'https://gov.tr.ornek.com', 'https://sahtekpsstercihi.com', 'tg://resolve?domain=x']) {
    assert.equal(izinliBaglanti(a), false, a);
  }
});

test('silme nedeni: bağlantı, telefon, kimlik; olağan mesaj kalır', () => {
  assert.equal(silmeNedeni(mesaj('kanalıma gel t.me/baskakanal')), 'baglanti');
  assert.equal(silmeNedeni(mesaj('buradan bak', { entities: [{ type: 'text_link', offset: 0, length: 7, url: 'https://ornek.com' }] })), 'baglanti');
  assert.equal(silmeNedeni(mesaj('ornek.com güzel', { entities: [{ type: 'url', offset: 0, length: 9 }] })), 'baglanti');
  assert.equal(silmeNedeni({ message_id: 1, chat: GRUP, caption: 'https://ornek.com' }), 'baglanti');
  for (const t of ['0532 123 45 67', 'ara: 5321234567', '+90 532 123 45 67', '0(532) 123-45-67']) assert.equal(silmeNedeni(mesaj(t)), 'telefon', t);
  assert.equal(silmeNedeni({ message_id: 1, chat: GRUP, contact: { phone_number: '1' } }), 'telefon');
  assert.equal(silmeNedeni(mesaj('kimliğim 10000000146')), 'kimlik');
  for (const t of ['P3 78,54321 ile İstanbul olur mu?', '2026/2 için 2.180 kadro', 'kadro kodu 190110001', 'kılavuz: https://www.osym.gov.tr/TR,5321234567/x.html', 'ilk 05.12.2026 sonra 24.12.2026']) {
    assert.equal(silmeNedeni(mesaj(t)), null, t);
  }
});

test('T.C. kimlik sağlaması', () => {
  assert.equal(tcKimlikMi('10000000146'), true);
  assert.equal(tcKimlikMi('10000000147'), false);
  assert.equal(tcKimlikMi('00000000146'), false);
});

test('üyenin reklamı silinir, uyarı aynı odaya gider ve kaldırılır', async () => {
  const c = await telegramla('member', () => grupMesaji(ENV, mesaj('t.me/baskakanal', { is_topic_message: true, message_thread_id: 7 }), null, beklemeden));
  assert.deepEqual(c.map((x) => x.method), ['getChatMember', 'deleteMessage', 'sendMessage', 'deleteMessage']);
  assert.equal(c[1].params.message_id, 5);
  assert.equal(c[2].params.message_thread_id, 7);
  assert.equal(c[3].params.message_id, 90);
});

test('Genel odada uyarı oda numarası taşımaz', async () => {
  const c = await telegramla('member', () => grupMesaji(ENV, mesaj('t.me/baskakanal'), null, beklemeden));
  assert.equal('message_thread_id' in c[2].params, false);
});

test('yönetici ve anonim yönetici mesajına dokunulmaz', async () => {
  for (const d of ['administrator', 'creator']) {
    const c = await telegramla(d, () => grupMesaji(ENV, mesaj('https://ornek.com'), null, beklemeden));
    assert.deepEqual(c.map((x) => x.method), ['getChatMember']);
  }
  assert.deepEqual(await telegramla('member', () => grupMesaji(ENV, mesaj('https://ornek.com', { sender_chat: { id: GRUP.id } }), null, beklemeden)), []);
});

test('kanal kimliğiyle yazılan reklam da silinir', async () => {
  const c = await telegramla('member', () => grupMesaji(ENV, mesaj('https://ornek.com', { sender_chat: { id: -100555 } }), null, beklemeden));
  assert.equal(c[0].method, 'deleteMessage');
});

test('başka grupta ve ayar boşken hiçbir şey yapılmaz', async () => {
  const baska = mesaj('https://ornek.com', { chat: { id: -1, type: 'supergroup', username: 'baska' } });
  assert.deepEqual(await telegramla('member', () => grupMesaji(ENV, baska, null, beklemeden)), []);
  assert.deepEqual(await telegramla('member', () => grupMesaji({ ...ENV, GRUP_ADI: '' }, mesaj('https://ornek.com'), null, beklemeden)), []);
});

test('webhook gruptan gelen reklamı siler, komutlara karışmaz', async () => {
  const istek = (m) => new Request('https://x/webhook', {
    method: 'POST', headers: { 'X-Telegram-Bot-Api-Secret-Token': 'gizli' }, body: JSON.stringify({ update_id: 1, message: m }),
  });
  const ctx = { waitUntil() {} };
  const c = await telegramla('member', async () => {
    assert.equal((await worker.fetch(istek(mesaj('https://ornek.com')), ENV, ctx)).status, 200);
    assert.equal((await worker.fetch(istek(mesaj('/yardim')), ENV, ctx)).status, 200);
  });
  assert.equal(c.filter((x) => x.method === 'deleteMessage').length, 1);
  assert.equal(c.filter((x) => x.method === 'sendMessage').length, 1);
});
