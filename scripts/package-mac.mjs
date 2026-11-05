// Build the Mac package: one .vsix that carries everything DIF runs on, so the only things a person brings are VS Code
// and the cloud sign-ins they already have.
//
//   node scripts/package-mac.mjs [darwin-arm64|darwin-x64]
//
// It carries dif-engine and Report Builder (copied from the repos beside this one), Python (python-build-standalone,
// stripped) and the DuckDB CLI. Python and DuckDB are pinned by version and checked against the SHA-256 their release
// publishes; a download that doesn't match stops the build. Downloads are kept in build/cache, so a rebuild needs no network.
// Nothing is downloaded when the extension runs.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmodSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gunzipSync } from 'node:zlib';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const target = process.argv[2] || 'darwin-arm64';
const PYTHON = '3.13.18+20261026';
const DUCKDB = 'v1.5.5';
// Each pin: where it comes from and the SHA-256 its release lists (GitHub's asset digest, read 2026-11-04).
const PINS = {
  'darwin-arm64': {
    python: { url: `https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18%2B20261026-aarch64-apple-darwin-install_only_stripped.tar.gz`,
      sha256: '8392b6ea51d94391befb2c31ebe75463f045d0b69dfcf5e1bb3234e1f5fa3405' },
    duckdb: { url: `https://github.com/duckdb/duckdb/releases/download/${DUCKDB}/duckdb_cli-osx-arm64.gz`,
      sha256: '37144723eb43639a96b47207b44036e6dedc084f81afbf0c18625e7f3deac810' },
  },
  'darwin-x64': {
    python: { url: `https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18%2B20261026-x86_64-apple-darwin-install_only_stripped.tar.gz`,
      sha256: '7412c19d896c99431b74a18a5643e110449a7f9590fbab179c3e5ab27b9aa9e3' },
    duckdb: { url: `https://github.com/duckdb/duckdb/releases/download/${DUCKDB}/duckdb_cli-osx-amd64.gz`,
      sha256: '52ba07e03926b19454a627365761041faa2615eaed44afb42ce757d62f625f3d' },
  },
};
// Parts of Python DIF never imports or runs. Leaving them out keeps the package small; nothing DIF runs needs them.
const PYTHON_UNUSED = ['test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', 'pydoc_data', 'turtle.py', 'site-packages',
  'config-3.13-darwin'];
// Outside the standard library: Tcl/Tk, headers and pip. A .vsix copies a symlink as a whole file, so bin/ keeps one real
// binary, named python3, and nothing else.
const PYTHON_UNUSED_TOP = ['include', 'share', 'lib/pkgconfig'];

const pins = PINS[target];
if (!pins) { console.error(`unknown target ${target}. Use ${Object.keys(PINS).join(' or ')}`); process.exit(2); }
const cache = join(root, 'build', 'cache');
mkdirSync(cache, { recursive: true });

async function fetchPinned({ url, sha256 }) {
  const file = join(cache, decodeURIComponent(url.split('/').pop()));
  if (!existsSync(file)) {
    console.log(`downloading ${url}`);
    const response = await fetch(url, { redirect: 'follow' });
    if (!response.ok) throw new Error(`${url}: ${response.status}`);
    writeFileSync(file, Buffer.from(await response.arrayBuffer()));
  }
  const got = createHash('sha256').update(readFileSync(file)).digest('hex');
  if (got !== sha256) {
    rmSync(file);
    throw new Error(`${file} doesn't match its published SHA-256 (got ${got}). Removed; nothing was packaged.`);
  }
  return file;
}

function copyRepo(from, to, keep) {
  rmSync(to, { recursive: true, force: true });
  for (const item of keep) {
    const source = join(from, item);
    if (!existsSync(source)) throw new Error(`${source} is missing`);
    cpSync(source, join(to, item), { recursive: true, filter: (p) => !p.includes('__pycache__') && !p.endsWith('.pyc') });
  }
}

function size(path) {
  if (!existsSync(path)) return 0;
  const s = statSync(path);
  return s.isDirectory() ? readdirSync(path).reduce((n, f) => n + size(join(path, f)), 0) : s.size;
}
const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;

const sibling = (name) => join(dirname(root), name);
copyRepo(sibling('dif-engine'), join(root, 'engine'), ['dif.py', 'dif_engine', 'schema', 'LICENSE']);
copyRepo(sibling('dif-report-builder'), join(root, 'report-builder'), ['report.py', 'dif_report', 'LICENSE']);

const runtime = join(root, 'runtime');
rmSync(runtime, { recursive: true, force: true });
mkdirSync(join(runtime, 'bin'), { recursive: true });
const pythonArchive = await fetchPinned(pins.python);
execFileSync('tar', ['-xzf', pythonArchive, '-C', runtime]);          // unpacks to runtime/python
const lib = join(runtime, 'python', 'lib', 'python3.13');
for (const unused of PYTHON_UNUSED) rmSync(join(lib, unused), { recursive: true, force: true });
for (const unused of PYTHON_UNUSED_TOP) rmSync(join(runtime, 'python', unused), { recursive: true, force: true });
for (const name of readdirSync(join(runtime, 'python', 'lib'))) {
  if (/^(tcl|tk|itcl|thread|libtcl|libtk)/.test(name)) rmSync(join(runtime, 'python', 'lib', name), { recursive: true, force: true });
}
for (const name of readdirSync(join(lib, 'lib-dynload'))) if (name.startsWith('_tkinter')) rmSync(join(lib, 'lib-dynload', name));
const bin = join(runtime, 'python', 'bin');
for (const name of readdirSync(bin)) if (name !== 'python3.13') rmSync(join(bin, name));
renameSync(join(bin, 'python3.13'), join(bin, 'python3'));
const duckdb = join(runtime, 'bin', 'duckdb');
writeFileSync(duckdb, gunzipSync(readFileSync(await fetchPinned(pins.duckdb))));
chmodSync(duckdb, 0o755);

// The carried Python must run the carried engine, and the carried DuckDB must answer, before anything is packaged.
const python = join(runtime, 'python', 'bin', 'python3');
const env = { PATH: `${join(runtime, 'bin')}:/usr/bin:/bin`, HOME: process.env.HOME };
console.log(execFileSync(python, [join(root, 'engine', 'dif.py'), 'doctor'], { env, encoding: 'utf8' }).split('\n').slice(0, 2).join('\n'));

const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const out = `dif-devtools-${pkg.version}-${target}.vsix`;
console.log(`carried: engine ${mb(size(join(root, 'engine')))}, report-builder ${mb(size(join(root, 'report-builder')))}, ` +
  `python ${mb(size(join(runtime, 'python')))}, duckdb ${mb(size(duckdb))}`);
execFileSync('npx', ['--yes', '@vscode/vsce@3.6.0', 'package', '--allow-missing-repository', '--no-dependencies', '--target', target, '--out', out],
  { cwd: root, stdio: 'inherit' });
console.log(`wrote ${out}, ${mb(size(join(root, out)))}`);
