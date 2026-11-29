// 用 jsdom 驱动真实前端页面模块（ES modules），后端为本地 FastAPI（进程内计算）。
import {JSDOM} from '/tmp/fe-test/node_modules/jsdom/lib/api.js';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', {
  url: 'http://localhost:18316/', pretendToBeVisual: true,
});
globalThis.window = dom.window;
globalThis.document = dom.window.document;
globalThis.HTMLElement = dom.window.HTMLElement;
globalThis.FormData = dom.window.FormData;
globalThis.sessionStorage = dom.window.sessionStorage;
if (!globalThis.crypto?.randomUUID) globalThis.crypto = dom.window.crypto;

const BASE = 'http://127.0.0.1:19316';
let AUTH = null;
const rawFetch = globalThis.fetch;
globalThis.fetch = (input, init = {}) => {
  let url = typeof input === 'string' ? input : input.url;
  if (url.startsWith('/api')) url = BASE + url.slice(4);
  else if (url.startsWith('http://localhost')) url = BASE + new URL(url).pathname;
  const headers = {...(init.headers || {})};
  if (AUTH && !headers.Authorization) headers.Authorization = 'Bearer ' + AUTH;
  return rawFetch(url, {...init, headers});
};
const api = async (p, body) => {
  const r = await fetch(BASE + p, body === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
  return data;
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitFor(predicate, label, timeout = 4000) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    if (predicate()) return;
    await sleep(50);
  }
  throw new Error('等待超时：' + label);
}
const fill = (form, name, value) => {
  const node = form.elements[name] || form.querySelector(`[name="${name}"]`);
  node.value = value;
};
async function submitForm(form) {
  // 提交后表单可能被 load() 重建，只等一个事件循环周期让异步链启动；成功与否由后续 waitFor 断言
  form.requestSubmit();
  await sleep(120);
}

const {setSession} = await import(pathToFileURL(path.join('/workspace/frontend/src/store.js')).href);
AUTH = (await api('/auth/login',
  {email: 'operator@demo.test', password: 'DemoC0de!2026'})).token;
setSession({token: AUTH, role: 'operator'});

await api('/room/placement', {code: 'P-A08', case_code: 'CASE-R08', table_code: 'MH-A08',
  lid_tag: 'LID-R08', outbound_count: 12});
await api('/room/placement', {code: 'P-A09', case_code: 'CASE-R09', table_code: 'MH-A10',
  lid_tag: 'LID-R09', outbound_count: 10});

// ---- 调盘页：发起 + 双方认账 ----
const {transfers} = await import(pathToFileURL(path.join('/workspace/frontend/src/pages/transfers.js')).href);
const root = document.getElementById('app');
await transfers(root, 'operator');
const propose = document.forms['transfer-propose'];
fill(propose, 'code', 'TR-UI-01');
fill(propose, 'idem_key', 'ui-idem-0001');
fill(propose, 'from_placement', 'P-A08');
fill(propose, 'to_placement', 'P-A09');
fill(propose, 'quantity', '3');
fill(propose, 'timing', 'before_table');
await submitForm(propose);
await waitFor(() => !!document.forms['ack-TR-UI-01-from_placement'], '调出方认账表单出现');
await submitForm(document.forms['ack-TR-UI-01-from_placement']);
await waitFor(() => !!document.forms['ack-TR-UI-01-to_placement'], '调入方认账表单出现');
await submitForm(document.forms['ack-TR-UI-01-to_placement']);
await waitFor(() => document.querySelector('section.ledger').textContent.includes('已入账'), '台账显示已入账');
console.log('transfer propose + dual ack + posted ledger OK');

// ---- 清点页：调入箱 A09 实点 11/10 -> 还原 8/7，缺 3 ----
const {counts} = await import(pathToFileURL(path.join('/workspace/frontend/src/pages/counts.js')).href);
await counts(root, 'operator');
const cf = document.forms['count-frame'];
fill(cf, 'placement_code', 'P-A09');
fill(cf, 'table_count', '11');
fill(cf, 'return_count', '10');
await submitForm(cf);
await waitFor(() => !!document.forms['sign-count'], '签入表单出现');
await submitForm(document.forms['sign-count']);
await waitFor(() => document.querySelector('section.ledger').textContent.includes('还原数（扣净调入）'),
  '清点页并排还原数');
const statement = document.querySelector('section.ledger').textContent;
for (const expected of ['实点与还原数并排', '净调入 席间前 3', '3 缺件']) {
  if (!statement.includes(expected)) throw new Error('清点页缺少：' + expected);
}
if (document.querySelectorAll('.compare').length < 1) throw new Error('实点/还原数并排区缺失');
console.log('count page side-by-side restored view OK');

// ---- 再调盘：已签先赢，整笔退回 ----
await transfers(root, 'operator');
const p2 = document.forms['transfer-propose'];
fill(p2, 'code', 'TR-UI-02'); fill(p2, 'idem_key', 'ui-idem-0002');
fill(p2, 'from_placement', 'P-A08'); fill(p2, 'to_placement', 'P-A09');
fill(p2, 'quantity', '1'); fill(p2, 'timing', 'after_table');
await submitForm(p2);
await waitFor(() => !!document.forms['ack-TR-UI-02-from_placement'], '第二笔调出方认账出现');
await submitForm(document.forms['ack-TR-UI-02-from_placement']);
await waitFor(() => !!document.forms['ack-TR-UI-02-to_placement'], '第二笔调入方认账出现');
await submitForm(document.forms['ack-TR-UI-02-to_placement']);
await waitFor(() => document.querySelector('section.ledger').textContent.includes('整笔退回'), '台账显示整笔退回');
console.log('signed-first whole-transfer reject shown OK');

console.log('\nALL UI FLOW CHECKS PASSED');
