// Runs Codewalk's Python code in the visitor's browser, away from the page so that the page stays responsive.
const PYODIDE = 'https://cdn.jsdelivr.net/npm/pyodide@314.0.8/';
const MODULES = ['__init__', 'model', 'words', 'scan', 'source', 'parse_python', 'parse_braces', 'link', 'guide', 'ai', 'pipeline', 'render', 'browser'];
const say = text => postMessage({ say: text });
class Problem extends Error {}

const ready = (async () => {
  const { loadPyodide } = await import(PYODIDE + 'pyodide.mjs');
  const python = await loadPyodide({ indexURL: PYODIDE });
  const files = [...MODULES.map(m => `codewalk/${m}.py`), 'codewalk/templates/guide.html'];
  python.FS.mkdirTree('/app/codewalk/templates');
  await Promise.all(files.map(async path => {
    const reply = await fetch(path, { cache: 'no-cache' });
    if (!reply.ok) throw new Error(`Missing ${path}`);
    python.FS.writeFile(`/app/${path}`, await reply.text());
  }));
  python.runPython('import sys; sys.path.insert(0, "/app"); from codewalk import browser');
  return python;
})();
ready.catch(() => {});

// Calls a Python function and turns the answer into plain JavaScript
function call(python, name, ...values) {
  const fn = python.globals.get('browser')[name], args = values.map(v => python.toPy(v));
  const answer = fn(...args);
  return answer?.toJs ? answer.toJs({ dict_converter: Object.fromEntries }) : answer;
}

async function github(path) {
  let reply;
  try { reply = await fetch(`https://api.github.com/${path}`); } catch { throw new Problem('GitHub could not be reached. Check your internet connection and try again.'); }
  if (reply.ok) return reply.json();
  if (reply.status === 403 || reply.status === 429) throw new Problem('GitHub allows about 60 of these requests an hour, and this network has used them. Try again later, or download the project as a .zip and choose it here.');
  if (reply.status === 409) throw new Problem('This repository is empty.');
  throw new Problem('This repository was not found. Check the link. If it is private, download it as a .zip and choose it here.');
}

async function fromLink(python, link) {
  const found = call(python, 'read_link', link);
  if (!found) throw new Problem('Paste a link like https://github.com/owner/repository');
  const [owner, repo, branch] = found, home = `/work/${repo}`;
  say(`Looking at ${owner}/${repo}`);
  const { sha, tree, truncated } = await github(`repos/${owner}/${repo}/git/trees/${encodeURIComponent(branch || 'HEAD')}?recursive=1`);
  const [paths, notes] = call(python, 'choose', tree.map(({ path, size, type, mode }) => ({ path, size: size || 0, type, mode })));
  if (truncated) notes.push('This project is very large, so GitHub listed only some of its files.');
  if (!paths.length) throw new Problem('No code files were found in this repository.');
  python.FS.mkdirTree(home);
  let next = 0, done = 0, failed = 0;
  const base = `https://raw.githubusercontent.com/${owner}/${repo}/${encodeURIComponent(branch || 'HEAD')}/`;
  await Promise.all(Array.from({ length: 16 }, async () => {
    while (next < paths.length) {
      const path = paths[next++];
      try {
        const reply = await fetch(base + path.split('/').map(encodeURIComponent).join('/'));
        if (!reply.ok) throw 0;
        const bytes = new Uint8Array(await reply.arrayBuffer());
        python.FS.mkdirTree(`${home}/${path}`.replace(/\/[^/]*$/, ''));
        python.FS.writeFile(`${home}/${path}`, bytes);
      } catch { failed++; }
      if (++done % 10 === 0 || done === paths.length) say(`Reading ${done} of ${paths.length} files`);
    }
  }));
  if (failed === paths.length) throw new Problem('The files could not be downloaded. Try again, or use a .zip of the project.');
  if (failed) notes.push(`${failed} file(s) could not be downloaded.`);
  return { source: home, notes, name: `${owner}/${repo}`, link: branch ? `${owner}/${repo}/tree/${branch}` : `${owner}/${repo}` };
}

async function fromZip(python, file) {
  if (file.size > 100 * 1024 * 1024) throw new Problem('This file is larger than 100 MB. Remove folders such as node_modules and try again.');
  const name = file.name.replace(/\.zip$/i, '').replace(/[^\w .-]/g, '_') || 'project', path = `/work/${name}.zip`;
  python.FS.mkdirTree('/work');
  python.FS.writeFile(path, new Uint8Array(await file.arrayBuffer()));
  return { source: path, notes: [], name };
}

onmessage = async ({ data }) => {
  try {
    say('Starting Codewalk. The first time takes a little longer.');
    let python;
    try { python = await ready; } catch { throw new Problem('Codewalk could not start in this browser. Reload the page, or try a current version of Chrome, Edge, Firefox or Safari.'); }
    const project = data.file ? await fromZip(python, data.file) : await fromLink(python, data.link);
    say('Drawing the map and writing the guide');
    const html = call(python, 'make', project.source, project.notes);
    postMessage({ html, name: project.name, link: project.link });
  } catch (error) {
    const written = String(error.message || error).match(/SourceError: (.+)/);
    if (!(error instanceof Problem) && !written) console.error(error);
    postMessage({ problem: error instanceof Problem ? error.message : written ? written[1] : 'This project could not be explained. Try another one, or install Codewalk and run it on your computer.' });
  }
};
