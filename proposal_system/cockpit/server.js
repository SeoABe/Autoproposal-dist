// PT_DESIGN proposal automation cockpit.
// No external dependencies: node server.js -> http://localhost:5710
const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const PORT = Number(process.env.PT_DESIGN_COCKPIT_PORT || 5710);
const ROOT = path.resolve(__dirname, '..');
const SCRIPT = path.join(ROOT, 'scripts', 'proposal_pipeline.py');
const CORE = path.join(ROOT, 'vendor', 'proposal_core');
const ORIGINAL_COCKPIT = path.join(ROOT, 'vendor', 'demo_cockpit');
const WORKSPACE = path.join(ROOT, 'workspace');
const PID_FILE = path.join(WORKSPACE, 'cockpit.pid');

fs.mkdirSync(WORKSPACE, { recursive: true });

function writePidFile() {
  fs.writeFileSync(PID_FILE, String(process.pid));
}

function removePidFile() {
  try {
    if (fs.existsSync(PID_FILE) && fs.readFileSync(PID_FILE, 'utf8').trim() === String(process.pid)) {
      fs.unlinkSync(PID_FILE);
    }
  } catch (_) {}
}

function sendJson(res, obj, code = 200) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(obj));
}

function runPython(args, onDone) {
  const child = spawn('python', [SCRIPT, ...args], {
    cwd: ROOT,
    env: { ...process.env, PYTHONUTF8: '1' }
  });
  let out = '';
  let err = '';
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  child.stdout.on('data', d => out += d);
  child.stderr.on('data', d => err += d);
  child.on('error', e => onDone(-1, out, err + e.message));
  child.on('close', code => onDone(code, out, err));
}

function streamPython(req, res, args) {
  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache',
    'Connection': 'keep-alive'
  });
  const send = (type, data) => res.write(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`);
  const child = spawn('python', [SCRIPT, ...args], {
    cwd: ROOT,
    env: { ...process.env, PYTHONUTF8: '1' }
  });
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  const feed = s => String(s).split(/\r?\n/).forEach(line => { if (line.trim()) send('line', line); });
  child.stdout.on('data', feed);
  child.stderr.on('data', feed);
  child.on('error', e => { send('line', '[ERROR] ' + e.message); send('done', { code: -1 }); res.end(); });
  child.on('close', code => { send('done', { code }); res.end(); });
  req.on('close', () => { try { child.kill(); } catch (_) {} });
}

function streamCommand(req, res, command, args, cwd, env = {}) {
  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache',
    'Connection': 'keep-alive'
  });
  const send = (type, data) => res.write(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`);
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, PYTHONUTF8: '1', ...env }
  });
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  const feed = s => String(s).split(/\r?\n/).forEach(line => { if (line.trim()) send('line', line); });
  child.stdout.on('data', feed);
  child.stderr.on('data', feed);
  child.on('error', e => { send('line', '[ERROR] ' + e.message); send('done', { code: -1 }); res.end(); });
  child.on('close', code => { send('done', { code }); res.end(); });
  req.on('close', () => { try { child.kill(); } catch (_) {} });
}

function runCorePython(args, onDone) {
  const child = spawn('python', args, {
    cwd: CORE,
    env: { ...process.env, PYTHONUTF8: '1' }
  });
  let out = '';
  let err = '';
  child.stdout.setEncoding('utf8');
  child.stderr.setEncoding('utf8');
  child.stdout.on('data', d => out += d);
  child.stderr.on('data', d => err += d);
  child.on('error', e => onDone(-1, out, err + e.message));
  child.on('close', code => onDone(code, out, err));
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  if (url.pathname === '/' || url.pathname === '/index.html') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(fs.readFileSync(path.join(__dirname, 'home.html'), 'utf8'));
    return;
  }
  if (url.pathname === '/stage5') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(fs.readFileSync(path.join(ORIGINAL_COCKPIT, 'index.html'), 'utf8'));
    return;
  }
  if (url.pathname === '/stage6') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(fs.readFileSync(path.join(__dirname, 'stage6.html'), 'utf8'));
    return;
  }
  if (url.pathname === '/api/status') {
    runPython(['status', '--json'], (code, out, err) => {
      try { sendJson(res, JSON.parse(out)); }
      catch (_) { sendJson(res, { error: err || out || 'status failed', code }, 500); }
    });
    return;
  }
  if (url.pathname === '/api/build-bundles') {
    runPython(['build-bundles', '--json'], (code, out, err) => {
      try { sendJson(res, JSON.parse(out)); }
      catch (_) { sendJson(res, { error: err || out || 'bundle failed', code }, 500); }
    });
    return;
  }
  if (url.pathname === '/api/run5') {
    const keyword = url.searchParams.get('keyword');
    const args = ['run5'];
    if (keyword) args.push('--keyword', keyword);
    streamPython(req, res, args);
    return;
  }
  // Original stage 1~5 cockpit compatibility endpoints.
  // vendor/demo_cockpit/index.html calls /search, /analyze, /run from root.
  if (url.pathname === '/search') {
    const keyword = (url.searchParams.get('keyword') || '').trim();
    const args = keyword ? ['collector.py', keyword, '--json'] : ['collector.py', '--json'];
    runCorePython(args, (code, out, err) => {
      const line = out.trim().split(/\r?\n/).filter(Boolean).pop() || '';
      if (!line) sendJson(res, { error: 'no output', code, stderr: err.slice(-500) }, 500);
      else {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(line);
      }
    });
    return;
  }
  if (url.pathname === '/analyze') {
    const bidNo = (url.searchParams.get('bidNo') || '').trim();
    if (!bidNo) {
      sendJson(res, { error: 'bidNo 없음' }, 400);
      return;
    }
    runCorePython(['analyzer.py', bidNo], (code, out, err) => {
      const safe = bidNo.replace(/\//g, '_');
      const pf = path.join(CORE, 'analysis', safe + '_프롬프트.txt');
      fs.readFile(pf, 'utf8', (e, txt) => {
        if (e) sendJson(res, { error: '프롬프트 생성 실패', code, stderr: err.slice(-500) }, 500);
        else sendJson(res, { bidNo, prompt: txt });
      });
    });
    return;
  }
  if (url.pathname === '/run') {
    const bat = path.join(CORE, 'run_all.bat');
    const outDir = path.join(ROOT, 'workspace', 'stage5_cockpit_drafts');
    fs.mkdirSync(outDir, { recursive: true });
    streamCommand(req, res, 'cmd.exe', ['/c', bat, 'nopause'], CORE, { DRAFT_OUT_DIR: outDir });
    return;
  }
  res.writeHead(404);
  res.end('not found');
});

server.on('error', err => {
  removePidFile();
  console.error(err.message || err);
  process.exit(1);
});

process.on('exit', removePidFile);
process.on('SIGINT', () => process.exit(0));
process.on('SIGTERM', () => process.exit(0));

server.listen(PORT, () => {
  writePidFile();
  console.log(`PT_DESIGN proposal cockpit -> http://localhost:${PORT}`);
});
