// Soru metninden puan ve mezuniyet (docs/forum.js sorudanOku); işlev dosyadan ayıklanıp tek başına çalıştırılır.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const kod = readFileSync(new URL('../../docs/forum.js', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const parca = kod.slice(kod.indexOf('  function sorudanOku('), kod.indexOf('  function uygunAdres('));
const oku = (m) => JSON.parse(JSON.stringify(vm.runInNewContext(`${parca}; sorudanOku(${JSON.stringify(m)})`)));

test('puan ve mezuniyet okunur', () => {
  assert.deepEqual(oku('Önlisans 72 puanla nereye başvurabilirim?'), { puan: 72, duzey: 'onlisans' });
  assert.deepEqual(oku('LİSANS mezunuyum, KPSS 81,45 aldım'), { puan: 81.45, duzey: 'lisans' });
  assert.deepEqual(oku('lise mezunuyum puanım 68.5'), { puan: 68.5, duzey: 'ortaogretim' });
  assert.deepEqual(oku('P93 70,1 ön lisans muhasebe'), { puan: 70.1, duzey: 'onlisans' });
  assert.deepEqual(oku('Ortaöğretim 90 puan yeter mi'), { puan: 90, duzey: 'ortaogretim' });
});
test('emin olunmayan durumda boş kalır', () => {
  assert.deepEqual(oku('Lise mezunuyum, önlisans okuyorum'), { puan: null, duzey: '' });
  assert.deepEqual(oku('35 yaşındayım, 2026 KPSS sonuçları ne zaman'), { puan: null, duzey: '' });
  assert.deepEqual(oku('Yüksek lisans yapıyorum'), { puan: null, duzey: '' });
  assert.deepEqual(oku('15 puan eksik, 657 sayılı kanun'), { puan: null, duzey: '' });
  assert.deepEqual(oku(''), { puan: null, duzey: '' });
});