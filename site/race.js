// Plays back the measured runs with 1,000 people next to the same work done by hand.
const $ = id => document.getElementById(id);
const COLOURS = ['#2f9e62', '#8b9aa5', '#eda100', '#c0392b', '#c0392b'], EMPTY = '#e4e6e3', PEOPLE = 1000, PLAY_MS = 12000;
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const number = n => n.toLocaleString('en-GB');
const clock = s => { s = Math.floor(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return `${h ? `${h}:${String(m).padStart(2, '0')}` : m}:${String(s % 60).padStart(2, '0')}`; };
const words = exact => { const s = Math.round(exact), m = Math.round(s / 60), h = Math.floor(m / 60); return h ? `${h} ${h === 1 ? 'hour' : 'hours'}${m % 60 ? ` ${m % 60} min` : ''}` : `${Math.floor(s / 60)} min ${s % 60} s`; };
const runs = {}; let frame = 0, at = 0;

function grid(canvas, colour) {
  const across = canvas.clientWidth > 420 ? 50 : 40, down = PEOPLE / across, ratio = devicePixelRatio || 1;
  const width = Math.round(canvas.clientWidth * ratio), size = width / across, height = Math.round(size * down);
  // A new size makes a new picture in memory, so only set it when it has changed.
  if (canvas.width !== width || canvas.height !== height) { canvas.style.aspectRatio = `${across}/${down}`; canvas.width = width; canvas.height = height; }
  const pen = canvas.getContext('2d'), gap = Math.max(1, size * .16);
  pen.clearRect(0, 0, width, height);
  for (let n = 0; n < PEOPLE; n++) { pen.fillStyle = colour(n) ?? EMPTY; pen.fillRect((n % across) * size + gap / 2, Math.floor(n / across) * size + gap / 2, size - gap, size - gap); }
}
const pace = () => Number($('pace').value);
const run = () => runs[document.querySelector('[name=browsers]:checked').value];

// The clock shows whole seconds, so the count by hand must use the same ones.
const shown = seconds => seconds >= run().seconds ? Math.round(run().seconds) : Math.floor(seconds);
const byHand = seconds => Math.min(PEOPLE, Math.floor(shown(seconds) / pace()));

function draw(seconds) {
  at = seconds; const r = run(), finished = r.order.filter(t => t <= seconds + .05).length, hand = byHand(seconds);
  grid($('bot'), n => r.done[n][0] / 10 <= seconds + .05 ? COLOURS[r.done[n][1]] : null);
  grid($('hand'), n => n < hand ? COLOURS[0] : null);
  $('clock').textContent = clock(shown(seconds)); $('bot-count').textContent = `${number(finished)} of 1,000`; $('hand-count').textContent = `${number(hand)} of 1,000`;
}
function bars() {
  const all = [['By hand', PEOPLE * pace(), ''], ...[1, 8].map(b => [`The bot, ${b === 1 ? '1 browser' : `${b} browsers`}`, runs[b].seconds, 'bot'])], most = Math.max(...all.map(a => a[1]));
  $('bars').replaceChildren(...all.flatMap(([name, seconds, type]) => {
    const label = document.createElement('span'), row = document.createElement('div'), bar = document.createElement('i'); label.textContent = name; row.className = type;
    bar.style.width = `${seconds / most * 78}%`; row.append(bar, words(seconds)); return [label, row];
  }));
}
function end() {
  const r = run(), hand = byHand(r.seconds); draw(r.seconds);
  $('race-text').textContent = `When the bot was done with 1,000, a person had done ${number(hand)}. The rest would take another ${words(PEOPLE * pace() - r.seconds)}, without a break.`;
  $('again').textContent = 'Play again'; $('again').disabled = false; frame = 0;
}
function play() {
  cancelAnimationFrame(frame); const r = run(), start = performance.now();
  if (still) return end();
  $('race-text').textContent = `A recording of a real run in Chrome, played ${Math.round(r.seconds * 1000 / PLAY_MS)} times faster.`;
  $('again').disabled = true; $('again').textContent = 'Playing';
  const step = now => { const share = Math.max(0, now - start) / PLAY_MS; if (share >= 1) return end(); draw(share * r.seconds); frame = requestAnimationFrame(step); };
  frame = requestAnimationFrame(step);
}

try {
  for (const b of [1, 8]) {
    const answer = await fetch(`run-${b}.json`); if (!answer.ok) throw new Error(answer.status);
    const r = runs[b] = await answer.json(); r.order = r.done.map(d => d[0] / 10); r.seconds = Math.max(...r.order);
  }
  $('again').onclick = play;
  document.querySelectorAll('[name=browsers]').forEach(e => { e.onchange = play; });
  $('pace').oninput = () => { $('pace-text').textContent = `${pace()} seconds`; bars(); if (!frame) end(); };
  addEventListener('resize', () => draw(at));
  const r = runs[8]; $('measured').textContent = `It ran on my own PC on ${r.date}, against a made-up website that waits ${r.website_delay} seconds before each search result. ${number(r.count.registered)} were registered, ${r.count['already done'] ?? 0} were already done and ${r.count['needs review'] ?? 0} were left for a person. Afterwards, every registered person was checked in the website.`;
  bars(); play();
} catch (error) { console.error(error); $('race').hidden = true; }
