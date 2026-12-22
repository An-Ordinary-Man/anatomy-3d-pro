const { app, BrowserWindow, shell, Menu, ipcMain } = require('electron');
const path = require('path');
const http = require('http');
const fs = require('fs');
const MIME = {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.webmanifest':'application/manifest+json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.glb':'model/gltf-binary','.bin':'application/octet-stream','.gz':'application/gzip','.md':'text/markdown; charset=utf-8'};
function startStaticServer(rootDir) {
  return new Promise(resolve => {
    const server = http.createServer((req, res) => {
      const reqPath = decodeURIComponent((req.url || '/').split('?')[0]);
      let filePath = path.join(rootDir, reqPath === '/' ? 'index.html' : reqPath);
      if (!filePath.startsWith(rootDir + path.sep)) { res.writeHead(403); res.end(); return; }
      if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) filePath = path.join(rootDir, 'index.html');
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream', 'Cache-Control': 'no-cache' });
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}
let staticServer = null;
const settingsFile = path.join(app.getPath('userData'), 'atlas-updates.json');
let saved = {};
try { saved = JSON.parse(fs.readFileSync(settingsFile,'utf8')); } catch {}
const keys = new Set(['news','read','skip','later']);
function localFrame(event) {
  return staticServer && event.senderFrame === event.sender.mainFrame &&
    new URL(event.senderFrame.url).origin === 'http://127.0.0.1:' + staticServer.port;
}
ipcMain.on('atlas:read', (event, key) => {
  event.returnValue = localFrame(event) && keys.has(key) ? saved[key] ?? null : null;
});
ipcMain.on('atlas:save', (event, key, value) => {
  if (!localFrame(event) || !keys.has(key) || typeof value !== 'string' || value.length > 262144) return;
  saved[key] = value;
  try {
    fs.writeFileSync(settingsFile + '.tmp', JSON.stringify(saved));
    fs.renameSync(settingsFile + '.tmp',settingsFile);
  } catch { /* Session-only on read-only volumes. */ }
});
async function createWindow() {
  const started = staticServer || await startStaticServer(path.join(__dirname, 'web-dist'));
  staticServer = started;
  const win = new BrowserWindow({
    width: 1380, height: 880, minWidth: 960, minHeight: 640,
    title: '人体图谱 PRO · 三维精密解剖', backgroundColor: '#f3f5f8',
    webPreferences: { preload: path.join(__dirname,"preload.cjs"), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.webContents.on('will-navigate', (event, url) => {
    if (new URL(url).origin !== 'http://127.0.0.1:' + started.port) event.preventDefault();
  });
  win.webContents.setWindowOpenHandler(({ url }) => {
    const target = new URL(url);
    if (target.origin === 'http://127.0.0.1:' + started.port) return { action: 'allow' };
    if (target.protocol === 'https:') shell.openExternal(url);
    return { action: 'deny' };
  });
  if (process.platform !== 'darwin') Menu.setApplicationMenu(null);
  await win.loadURL(`http://127.0.0.1:${started.port}/`);
}
app.whenReady().then(createWindow);
app.on('window-all-closed', () => { if (staticServer) staticServer.server.close(); staticServer = null; if (process.platform !== 'darwin') app.quit(); });
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
