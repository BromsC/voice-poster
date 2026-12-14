// Lists every bound control (data-p) of docs/v14-stack.html from the live DOM: panel (fieldset legend), sub-panel
// (nearest ancestor div with an id), label, type, range, default.   node inventory.mjs > inv.json
import { loadPlaywright } from '../../../tools/shape/browser.mjs';
const { chromium } = loadPlaywright();
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const file = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'docs', 'v14-stack.html');   // the v14 tool (index.html is v15)
const b = await chromium.launch(), pg = await b.newPage();
await pg.route(/^https?:/, r => r.abort());   // no network needed for the DOM
await pg.goto('file://' + file, { waitUntil: 'domcontentloaded' });
const rows = await pg.evaluate(() => [...document.querySelectorAll('[data-p]')].map(el => {
  const fs = el.closest('fieldset'), leg = fs ? fs.querySelector('legend').textContent.trim() : '';
  let sub = '', d = el.parentElement; while (d && d !== fs) { if (d.id) { sub = d.id; break; } d = d.parentElement; }
  let lab = el.closest('label'), text = '';
  if (lab) text = lab.textContent; else { let p = el.previousElementSibling; while (p && p.tagName !== 'LABEL') p = p.previousElementSibling; text = p ? p.textContent : ''; }
  const type = el.tagName === 'SELECT' ? 'select' : el.tagName === 'TEXTAREA' ? 'text' : el.type;
  return { p: el.dataset.p, panel: leg, sub, label: text.replace(/\s+/g, ' ').trim(), type,
    min: el.min || null, max: el.max || null, step: el.step || null, value: type === 'checkbox' ? el.defaultChecked : el.tagName === 'SELECT' ? (el.querySelector('option[selected]') || el.options[0] || {}).value : el.defaultValue,
    opts: el.tagName === 'SELECT' ? [...el.options].map(o => o.value) : null };
}));
console.log(JSON.stringify(rows));
await b.close();
