// Build the package for one system, or all six: a .vsix that carries everything DIF runs on, so the only things a person
// brings are VS Code and the cloud sign-ins they already have.
//
//   node scripts/package.mjs [darwin-arm64|darwin-x64|linux-x64|linux-arm64|win32-x64|win32-arm64|all]
//
// It carries dif-engine and Report Builder (copied from the repos beside this one), Python (python-build-standalone,
// stripped) and the DuckDB CLI. Python and DuckDB are pinned by version and checked against the SHA-256 their release
// publishes; a download that doesn't match stops the build. Downloads are kept in build/cache, so a rebuild needs no network.
// Nothing is downloaded when the extension runs. Every package is built on one machine; only the one matching it is run here.
//
// Read 11-06 from the binaries themselves: Linux Python has libpython built in and needs glibc 2.17, Linux DuckDB glibc 2.25
// and libstdc++ (VS Code itself needs glibc 2.28); Windows Python carries its own Visual C++ runtime, and Windows DuckDB links
// only Windows' own DLLs. So nobody installs anything else.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmodSync, cpSync, existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gunzipSync } from 'node:zlib';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const PY = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18%2B20261026';
const DUCK = 'https://github.com/duckdb/duckdb/releases/download/v1.5.5';
// Each pin: where it comes from and the SHA-256 its release lists (GitHub's asset digest, read 2026-11-04 and 2026-11-06).
const PINS = {
  'darwin-arm64': {
    python: { url: `${PY}-aarch64-apple-darwin-install_only_stripped.tar.gz`, sha256: '8392b6ea51d94391befb2c31ebe75463f045d0b69dfcf5e1bb3234e1f5fa3405' },
    duckdb: { url: `${DUCK}/duckdb_cli-osx-arm64.gz`, sha256: '37144723eb43639a96b47207b44036e6dedc084f81afbf0c18625e7f3deac810' },
  },
  'darwin-x64': {
    python: { url: `${PY}-x86_64-apple-darwin-install_only_stripped.tar.gz`, sha256: '7412c19d896c99431b74a18a5643e110449a7f9590fbab179c3e5ab27b9aa9e3' },
    duckdb: { url: `${DUCK}/duckdb_cli-osx-amd64.gz`, sha256: '52ba07e03926b19454a627365761041faa2615eaed44afb42ce757d62f625f3d' },
  },
  'linux-x64': {
    python: { url: `${PY}-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz`, sha256: 'df15fe60d3ff55bf9dcf25824b5572756bb8816ff93865a273d3301d7066a8b7' },
    duckdb: { url: `${DUCK}/duckdb_cli-linux-amd64.gz`, sha256: 'c61f21485e6e41d3a0c28ce9904ea18346309cf427b4cf9479bc3564348dc885' },
  },
  'linux-arm64': {
    python: { url: `${PY}-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz`, sha256: '578d9da1983463ffb0c8c98ab0da2f18177f44069328eb0af847860c1eb05c3e' },
    duckdb: { url: `${DUCK}/duckdb_cli-linux-arm64.gz`, sha256: '50c719e603a4e599d435e5321542458edc1cfc5f7eed65979fe9bc5ae4e3ba23' },
  },
  'win32-x64': {
    python: { url: `${PY}-x86_64-pc-windows-msvc-install_only_stripped.tar.gz`, sha256: '7369f7a35f261222a6ac8b3a87c1c88eeebee8af945d85346202591a64038dd3' },
    duckdb: { url: `${DUCK}/duckdb_cli-windows-amd64.zip`, sha256: 'e1428b7114a841626b5054723731cbf45c6df91b42ae1a6c355f88fad1f6dc4c' },
  },
  'win32-arm64': {
    python: { url: `${PY}-aarch64-pc-windows-msvc-install_only_stripped.tar.gz`, sha256: 'bd3315abb8abb8ce5b19c2c2b709d318f983e0b8753d0830831df07c46474699' },
    duckdb: { url: `${DUCK}/duckdb_cli-windows-arm64.zip`, sha256: '9d0370d085684e1619ecc5efb2656cde930c50f1418380f0ae9d0379ddf06b12' },
  },
};
// Parts of Python DIF never imports or runs. Leaving them out keeps the package small; nothing DIF runs needs them.
const STDLIB_UNUSED = ['test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', 'pydoc_data', 'turtle.py', 'site-packages'];

const cache = join(root, 'build', 'cache');
mkdirSync(cache, { recursive: true });
const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;
const remove = (path) => rmSync(path, { recursive: true, force: true });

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
  remove(to);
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

// A .vsix is a zip: a symlink would arrive as a second whole copy, or not at all. Every one is gone before packaging.
function symlinks(path, found = []) {
  for (const name of readdirSync(path)) {
    const full = join(path, name);
    const s = lstatSync(full);
    if (s.isSymbolicLink()) found.push(full);
    else if (s.isDirectory()) symlinks(full, found);
  }
  return found;
}

function trimPosix(python) {
  const lib = join(python, 'lib', 'python3.13');
  for (const unused of STDLIB_UNUSED) remove(join(lib, unused));
  for (const name of readdirSync(lib)) if (name.startsWith('config-3.13')) remove(join(lib, name));
  for (const name of readdirSync(join(lib, 'lib-dynload'))) if (name.startsWith('_tkinter')) remove(join(lib, 'lib-dynload', name));
  // Outside the standard library: Tcl/Tk, headers, man pages and terminfo, pkg-config, and a shared libpython the binary
  // doesn't load (it has Python built in). bin/ keeps one real binary, named python3.
  for (const top of ['include', 'share']) remove(join(python, top));
  for (const name of readdirSync(join(python, 'lib'))) {
    if (name === 'python3.13') continue;
    remove(join(python, 'lib', name));
  }
  const bin = join(python, 'bin');
  for (const name of readdirSync(bin)) if (name !== 'python3.13') remove(join(bin, name));
  renameSync(join(bin, 'python3.13'), join(bin, 'python3'));
  chmodSync(join(bin, 'python3'), 0o755);
}

function trimWindows(python) {
  const lib = join(python, 'Lib');
  for (const unused of STDLIB_UNUSED) remove(join(lib, unused));
  // Tcl/Tk, headers, import libraries, pip's Scripts and the windowless python, none of which DIF runs. Kept: python.exe, its
  // DLLs and the Visual C++ runtime it ships with.
  for (const top of ['include', 'libs', 'Scripts', 'tcl', 'pythonw.exe']) remove(join(python, top));
  const dlls = join(python, 'DLLs');
  for (const name of readdirSync(dlls)) {
    if (/^(_tkinter\.pyd|tcl\d+t?\.dll|tk\d+t?\.dll|_test.*\.pyd|_ctypes_test\.pyd)$/i.test(name)) remove(join(dlls, name));
  }
}

const hostTarget = `${process.platform}-${process.arch}`;

async function build(target) {
  const pins = PINS[target];
  const windows = target.startsWith('win32');
  const runtime = join(root, 'runtime');
  remove(runtime);
  mkdirSync(join(runtime, 'bin'), { recursive: true });
  execFileSync('tar', ['-xzf', await fetchPinned(pins.python), '-C', runtime]);          // unpacks to runtime/python
  const python = join(runtime, 'python');
  if (windows) trimWindows(python); else trimPosix(python);

  const duckArchive = await fetchPinned(pins.duckdb);
  const duckdb = join(runtime, 'bin', windows ? 'duckdb.exe' : 'duckdb');
  if (duckArchive.endsWith('.zip')) writeFileSync(duckdb, execFileSync('unzip', ['-p', duckArchive, 'duckdb.exe'], { maxBuffer: 1 << 28 }));
  else writeFileSync(duckdb, gunzipSync(readFileSync(duckArchive)));
  if (!windows) chmodSync(duckdb, 0o755);

  const left = symlinks(runtime);
  if (left.length) throw new Error(`symlinks left in runtime/, which a .vsix can't hold: ${left.slice(0, 5).join(', ')}`);
  const pythonExe = windows ? join(python, 'python.exe') : join(python, 'bin', 'python3');
  if (!existsSync(pythonExe)) throw new Error(`${pythonExe} is missing after trimming`);

  // The carried Python must run the carried engine, and the carried DuckDB must answer, before anything is packaged. Only
  // the package for this machine can be run here; the others are run by CI on their own systems (.github/workflows).
  if (target === hostTarget) {
    const env = { PATH: `${join(runtime, 'bin')}:/usr/bin:/bin`, HOME: process.env.HOME };
    console.log(execFileSync(pythonExe, [join(root, 'engine', 'dif.py'), 'doctor'], { env, encoding: 'utf8' }).split('\n').slice(0, 2).join('\n'));
  } else {
    console.log(`${target}: built here, run by CI on ${target}`);
  }

  const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
  const out = `dif-devtools-${pkg.version}-${target}.vsix`;
  console.log(`carried: engine ${mb(size(join(root, 'engine')))}, report-builder ${mb(size(join(root, 'report-builder')))}, ` +
    `python ${mb(size(python))}, duckdb ${mb(size(duckdb))}`);
  execFileSync('npx', ['--yes', '@vscode/vsce@3.6.0', 'package', '--allow-missing-repository', '--no-dependencies', '--target', target, '--out', out],
    { cwd: root, stdio: 'inherit' });
  console.log(`wrote ${out}, ${mb(size(join(root, out)))}`);
  return out;
}

const wanted = process.argv[2] || hostTarget;
const targets = wanted === 'all' ? Object.keys(PINS) : [wanted];
for (const target of targets) {
  if (!PINS[target]) { console.error(`unknown target ${target}. Use ${Object.keys(PINS).join(', ')} or all`); process.exit(2); }
}
const sibling = (name) => join(dirname(root), name);
copyRepo(sibling('dif-engine'), join(root, 'engine'), ['dif.py', 'dif_engine', 'schema', 'LICENSE']);
copyRepo(sibling('dif-report-builder'), join(root, 'report-builder'), ['report.py', 'dif_report', 'LICENSE']);
const built = [];
for (const target of targets) built.push(await build(target));
if (built.length > 1) console.log(`built ${built.length}: ${built.join(', ')}`);
