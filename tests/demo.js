// A made-up household for the tests. Writes budget.json and mortgage.json into a folder.
const fs = require('fs');
const iso = d => new Date(Date.now() + d * 864e5).toISOString().slice(0, 10);
const item = (id, type, name, cat, amount, freq, start) => ({ id, name, type, cat, amount, spends: [], contract: '', start, method: '', freq, hold: 'auto', offset: 0 });
module.exports = dir => {
  const items = [];
  const bill = (...a) => items.push(item(items.length + 1, 'Bill', ...a));
  const fund = (...a) => items.push(item(items.length + 1, 'Fund', ...a));
  bill('Rent', 'House', 450, 'Weekly', iso(-5));
  bill('Swimming lessons', 'Leisure', 18, 'Weekly', iso(-3));
  ['Power', 'Water', 'Internet', 'Phones', 'Gym', 'Streaming'].forEach((n, k) => bill(n, 'House', 40 + k * 7, 'Monthly', iso(-30 + k * 4)));
  ['Car insurance', 'Contents insurance', 'Car registration', 'Dentist', 'Vet', 'Tax return', 'Passport', 'School fees'].forEach((n, k) => bill(n, 'Insurance', 120 + k * 35, 'Annually', iso(-300 + k * 20)));
  ['Groceries', 'Birthdays', 'Clothes', 'Holiday'].forEach((n, k) => fund(n, 'Family', 20 + k * 15, 'Weekly', iso(-60)));
  items.at(-4).spends.push({ a: 35.5, d: iso(-4), n: 'market' });
  const budget = { v: 2, currency: 'NZD', locale: 'en-NZ', account: 'Everyday account', useCard: true, buffer: true, view: 'W', mortgage: true, items,
    pays: [{ id: 1, name: 'Pay', amount: 2400, freq: 'Fortnightly', day2: 15, mode: 'even', start: iso(-6), weekly: 0, weekStart: iso(-6), carry: 0 }],
    holds: [], borrowed: [], revolving: 8000, cardLeft: 2500, cardLimit: 3000, billingDay: 3, balancesAt: iso(-1) };
  const loan = (id, name, rate, bal, pay, freq) => ({ id, name, kind: 'loan', on: true, rate, bal, orig: bal, pay, limit: 0, reduce: 0, freq, anchor: iso(-7), fixedUntil: iso(400), extra: 0, extraFrom: '', changes: [] });
  const mortgage = { asOf: iso(-1), roll: false, splits: [loan(1, 'Fixed', 5.5, 300000, 900, 'f'), loan(2, 'Floating', 6.5, 50000, 500, 'm')], lumps: [] };
  fs.mkdirSync(dir, { recursive: true });
  for (const [name, data] of Object.entries({ budget, mortgage })) fs.writeFileSync(`${dir}/${name}.json`, JSON.stringify({ rev: 1, savedAt: '', data }));
};
