// Starts the built page's own Python and runs the example list, so a broken build is never published.
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const site = resolve(process.argv[2] ?? '_site');
const { loadPyodide } = await import(pathToFileURL(`${site}/pyodide/pyodide.mjs`));
const python = await loadPyodide({ indexURL: `${site}/pyodide/` });
python.unpackArchive(new Uint8Array(await readFile(`${site}/program.zip`)), 'zip', { extractDir: '/app' });
python.runPython("import sys; sys.path.insert(0, '/app')\nfrom demo_site import playground");
const { results } = JSON.parse(python.runPython('playground.run(playground.example_list(), "lost")'));
const registered = results.filter(r => r.status === 'registered').length;
if (registered !== 10) throw new Error(`Expected 10 registered, got ${registered}`);
console.log('The demo works: 10 of 12 registered, also when an answer is lost');
