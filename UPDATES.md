# 版本检查与公告发布

安装版从 1.3.1 开始支持启动时、恢复联网时和手动检查。网页版在公告栏可手动刷新。提醒不会自行下载或执行安装程序。关闭更新框或选择稍后提醒会延后 24 小时，跳过仅对指定版本生效。手动检查忽略提醒设置。

应用优先读取打包时内置的公告与上次有效缓存，再请求主站和备用站的 announcements.json。只传递时间参数，不上传收藏、使用记录或设备标识。桌面版将已读状态、公告和提醒选择保存在 userData/atlas-updates.json，以免受本地服务随机端口影响。其他平台使用本地存储。

## 每次发版

1. 同步 package.json、package-lock.json、desktop/package.json 的版本以及 Android 原生 versionCode 和 versionName。public/announcements.json 的 release 只写稳定版数字，例如 1.3.1。items 必须包含 version 为 v1.3.1 的记录。latestId 对应一条有效公告。只发公告时保留 release 值。
2. 用 node --experimental-strip-types scripts/validate-updates.mjs 和 npm run check 验证。分别构建站点根目录、GitHub Pages 子目录和离线副本。桌面端将 desktop 目录复制到独立构建目录，放入 web-dist、同级 ../icons，使用 electron-builder --config build.json 打包。必须包含 preload.cjs。Android 使用原 Capacitor 工程及同一发布证书。
3. 在 Senki-zip/anatomy-3d-pro 的 GitHub Release 发布并核验 Anatomy3D-Pro-vX.Y.Z-Android.apk、Anatomy3D-Pro-vX.Y.Z-Windows-x64-Setup.exe、Anatomy3D-Pro-vX.Y.Z-macOS-arm64.dmg。下载链接由客户端按固定仓库和文件名构造。
4. 安装包可下载后再更新双站，检查跨域公告请求可用。仅创建 GitHub Release 不会触发旧客户端弹窗。不要把未发布的版本号写入线上 release。
