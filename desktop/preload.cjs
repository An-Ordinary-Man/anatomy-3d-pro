const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('atlasDesktop', {
  platform: process.platform,
  read: key => ipcRenderer.sendSync('atlas:read', key),
  save: (key, value) => ipcRenderer.send('atlas:save', key, value),
});
