import { loadPyodide } from './pyodide/pyodide.mjs';

const $ = id => document.getElementById(id);
const make = (tag, text, className) => { const e = document.createElement(tag); if (text) e.textContent = text; if (className) e.className = className; return e; };
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const TRICKS = {
  'Misspell a name': { line: 2, field: 'name', value: 'Ella Fiktive' },
  'Write a date in another order': { line: 3, field: 'end_date', value: '13.11.2026' },
  'End a job before it started': { line: 5, field: 'end_date', value: '2020-05-31' },
  'List someone twice': { line: 9, field: 'employee_no', value: '1015' },
};
const CLASS = { registered: 'registered', 'already done': 'already', 'needs review': 'review', failed: 'failed', 'not tried': 'not' };
const FIELDS = { employee_no: 'Employee number', name: 'Name', end_date: 'End date' };

let original = [], rows = [], boxes = [], python, running = false, skip = null;

// ---------- The list ----------
function drawList() {
  boxes = rows.map((row, n) => {
    const box = make('div', '', 'row');
    for (const field of Object.keys(FIELDS)) {
      const input = make('input'); input.value = row[field]; input.spellcheck = false; input.maxLength = 40;
      input.setAttribute('aria-label', `${FIELDS[field]}, row ${n + 1}`);
      input.oninput = () => { row[field] = input.value; clearResults(); marks(); };
      input.dataset.field = field; box.append(input);
    }
    return box;
  });
  $('rows').replaceChildren(...boxes); marks();
}
const isChanged = n => Object.keys(FIELDS).some(f => rows[n][f] !== original[n][f]);
function marks() {
  boxes.forEach((box, n) => box.querySelectorAll('input').forEach(i => i.classList.toggle('changed', rows[n][i.dataset.field] !== original[n][i.dataset.field])));
  for (const button of $('tricks').children) { const t = TRICKS[button.textContent]; button.setAttribute('aria-pressed', rows[t.line][t.field] === t.value); }
  $('reset').hidden = running || !rows.some((_, n) => isChanged(n));
}
function clearResults() {
  for (const box of boxes) { box.classList.remove('active'); box.querySelectorAll('.status,.reason').forEach(e => e.remove()); }
  $('verdict').hidden = true;
}
function result(n, r) {
  const box = boxes[n]; box.classList.remove('active');
  box.append(make('span', r.status === 'needs review' ? 'for a person' : r.status, `status ${CLASS[r.status]}`));
  const detail = r.detail.replace(', read back and checked', '');
  if (detail && detail !== 'Ended') box.append(make('p', detail[0].toUpperCase() + detail.slice(1), 'reason'));
}
for (const name of Object.keys(TRICKS)) {
  const button = make('button', name); button.type = 'button'; button.disabled = true; // until the list is ready
  button.onclick = () => { const t = TRICKS[name], on = rows[t.line][t.field] === t.value; rows[t.line][t.field] = on ? original[t.line][t.field] : t.value; clearResults(); drawList(); };
  $('tricks').append(button);
}
$('reset').onclick = () => { rows = structuredClone(original); clearResults(); drawList(); };

// ---------- The HR website ----------
const wait = ms => new Promise(done => { if (skip === true) return done(); const t = setTimeout(end, still ? Math.min(ms, 60) : ms); function end() { clearTimeout(t); waiting.delete(end); done(); } waiting.add(end); });
const waiting = new Set();
const say = text => { $('now').textContent = text; };
function search(text = '', message) {
  const field = make('span', text, 'field' + (text ? ' use' : ''));
  const list = make('dl'); const dd = make('dd'); dd.style.padding = 0; dd.append(field); list.append(make('dt', 'Employee no.'), dd);
  $('hr').replaceChildren(make('h3', 'Find an employee'), list, ...(message ? [make('p', message, 'message lost')] : []));
}
function form(e, use, value, message) {
  const list = make('dl');
  const line = (name, field, text) => { const dd = make('dd', value && use === field ? value : text, use === field ? 'use' : ''); list.append(make('dt', name), dd); };
  line('Name', 'name', e.name); line('Company', 'company', e.company); line('Start date', 'start', e.start_date || 'Not set');
  line('Salary', 'salary', e.monthly_salary ? 'Registered' : 'No salary is registered');
  if (e.monthly_salary) line('End date', 'end_date', e.end_date || 'Not set');
  line('Status', 'contract_status', e.contract_status);
  $('hr').replaceChildren(make('h3', `Employee ${e.employee_no}`), list, ...(message ? [make('p', message[0], `message ${message[1]}`)] : []));
}
async function type(no) { for (let i = 1; i <= no.length; i++) { search(no.slice(0, i)); await wait(70); } }

async function play(steps, slow) {
  const quick = slow ? .85 : .11; let e, finds = 0, saved = false, lost = '';
  for (const s of steps) {
    if (s.do === 'restart') { say('The bot was cut off here. It starts again, and skips everyone who is finished.'); await wait(2200); continue; }
    if (s.do === 'find') {
      finds++;
      if (!s.answered) { search(s.no, 'The website does not answer.'); say(finds > 1 ? 'Tried again. Still no answer.' : 'No answer. It tries once more.'); await wait(700); continue; }
      say(lost ? 'Did it save? Looks the person up again before trying again.' : saved ? 'Opens the person again, to check that it was stored.' : `Looks up ${s.no}.`);
      if (slow && !saved && !lost) await type(s.no); else search(s.no);
      await wait(350 * quick);
      if (!s.employee) { search(s.no, 'No employee found.'); await wait(700 * quick); continue; }
      e = { ...s.employee }; form(e); await wait(500 * quick);
      if (lost) { form(e, lost); say('It was saved. Nothing is sent twice.'); await wait(1700); lost = ''; }
      else if (saved) { form(e, 'contract_status', '', ['Everything is stored.', 'saved']); await wait(750 * quick); }
      else if (slow) { form(e, 'salary'); say(e.monthly_salary ? 'There is a salary, so this person has worked here.' : 'No salary, so this person never started. No end date.'); await wait(1100); }
    } else {
      const date = s.do === 'end_date';
      form(e, s.do, s.value); say(date ? 'Fills in the end date, and saves.' : `Sets the status to "${s.value}", and saves.`); await wait(750 * quick);
      e[s.do] = s.value; saved = true;
      if (s.answered) { form(e, s.do, s.value, [date ? 'End date saved' : 'Status saved', 'saved']); await wait(450 * quick); }
      else if (steps.some(other => other.do === 'restart')) { lost = s.do; form(e, s.do, s.value, ['The bot was cut off.', 'lost']); await wait(700); }
      else { lost = s.do; form(e, s.do, s.value, ['Internal error', 'lost']); say('The website answers with an error. Was it saved or not?'); await wait(1700); }
    }
  }
}

// ---------- A run ----------
function explain(results, trouble, steps) {
  const count = status => results.filter(r => r.status === status).length;
  const changed = results.map((r, n) => [r, n]).filter(([, n]) => isChanged(n));
  const through = changed.filter(([r]) => r.status === 'registered').map(([r]) => r.employee_no);
  const stopped = changed.filter(([r]) => r.status === 'needs review').length;
  const failed = count('failed'), review = count('needs review');
  const numbers = `${count('registered')}\u00a0registered, ${count('already done')}\u00a0already done, ${review}\u00a0for a person${failed ? `, ${failed}\u00a0failed` : ''}.`;
  const because = text => results.some(r => r.detail.includes(text));
  if (count('not tried')) return ['It stopped instead of going on.', `After three failures in a row, the website is probably down. ${plural(count('not tried'), 'row was', 'rows were')} not tried, and can be run again later.`];
  if (failed) return ['The website went down at the end.', `${plural(failed, 'row')} failed, and can be run again later. ${numbers}`];
  if (steps.some(s => s.do === 'restart')) return ['It was cut off halfway, and nobody was forgotten.', `The bot skipped the people who were finished. It looked up the one it was working on, and saved only what was missing. ${numbers}`];
  if (trouble === 'wrong' && because('different employee')) return ['The website opened the wrong person, and nothing was saved.', `The bot compares the number and the name before it saves. ${numbers}`];
  if (trouble === 'no-start' && because('start date in the system')) return ['A start date was missing, and nothing was saved.', `Without it, the bot cannot know if the end date is possible. ${numbers}`];
  if (trouble === 'lost' && steps.some(s => !s.answered)) return ['An answer got lost, and nothing was saved twice.', `The bot looked the person up before trying again, and saw that the change was there. ${numbers}`];
  if (through.length) return [`You got ${through.join(', ').replace(/, (?=[^,]*$)/, ' and ')} through.`, `What you wrote is possible, and it fits what the HR website says. Only a person could know that it is wrong. ${numbers}`];
  if (stopped) return [stopped === 1 ? 'It did not fall for it.' : `It stopped all ${stopped}.`, `The reason is in the list. It never guesses what you meant, and leaves the row to a person. ${numbers}`];
  if (!review) return ['Nothing was left for a person.', `Every row fits what the HR website says. ${numbers}`];
  return [`${results.length} people, and one question for a person.`, `${numbers} One already had another end date, and the bot does not choose between them.`];
}
$('run').onclick = async () => {
  if (running) { skip = true; for (const end of [...waiting]) end(); return; }
  const trouble = document.querySelector('[name=trouble]:checked').value;
  const { results, steps } = JSON.parse(python.run(JSON.stringify(rows), trouble, '/tmp'));
  running = true; skip = null; clearResults(); lock(true); $('run').textContent = 'Show the result';
  if (innerWidth <= 900) $('browser').scrollIntoView({ behavior: still ? 'auto' : 'smooth' });
  let shown = 0;
  for (const [n, r] of results.entries()) {
    const mine = r.status === 'not tried' ? [] : steps.filter(s => s.no === rows[n].employee_no.trim());
    boxes[n].classList.add('active');
    const unusual = mine.some(s => !s.answered);
    if (!mine.length) { say(r.status === 'not tried' ? 'Stopped after three failures in a row.' : `Row ${n + 1} is stopped before the website is opened.`); await wait(r.status === 'not tried' ? 120 : 800); }
    else { await play(mine, shown < 2 || unusual); if (r.status === 'needs review') { say('Something does not fit. This one is for a person.'); await wait(900); } shown++; }
    result(n, r);
  }
  running = false; lock(false); marks(); $('run').textContent = 'Run it again'; say('Done. The website is reset before the next run.');
  const [headline, why] = explain(results, trouble, steps);
  $('headline').textContent = headline; $('why').textContent = why; $('verdict').hidden = false;
  $('verdict').scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'nearest' });
};
function lock(on) { $('controls').classList.toggle('running', on); document.querySelectorAll('#rows input,#tricks button,[name=trouble]').forEach(e => { e.disabled = on; }); $('reset').hidden = on || $('reset').hidden; }

// ---------- Start ----------
search();
function failed() { $('run').textContent = 'Python could not start'; say('Reload the page to try again, or see the code on GitHub.'); }
const slow = setTimeout(failed, 30000); // a slow connection can still finish after this
try {
  const program = fetch('program.zip').then(answer => { if (!answer.ok) throw new Error(answer.status); return answer.arrayBuffer(); });
  const [archive, engine] = await Promise.all([program, loadPyodide({ indexURL: new URL('pyodide/', import.meta.url).href })]);
  engine.unpackArchive(archive, 'zip', { extractDir: '/app' });
  python = engine.runPython("import sys; sys.path.insert(0, '/app')\nfrom demo_site import playground\nplayground");
  original = JSON.parse(python.example_list()); rows = structuredClone(original); drawList();
  clearTimeout(slow); say('The bot is ready.'); $('run').textContent = 'Run the bot'; $('run').disabled = false;
  for (const button of $('tricks').children) button.disabled = false;
} catch (error) { console.error(error); clearTimeout(slow); failed(); }
