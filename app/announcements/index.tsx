import {useCallback, useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {ExternalLink, Mail, Megaphone, Pin, Sparkles, X} from 'lucide-react';
import './announcements.css';

import {canNotify, compare, download, feed, fetchNews, releases, targetRelease, type Platform, type News} from './feed';

declare const __BUNDLED_NEWS__: unknown;
declare const __ATLAS_VERSION__: string;
declare const __ATLAS_WEB_VERSION__: string;
declare global {
  interface Window {
    atlasDesktop?: {platform:string;read:(key:string)=>string|null;save:(key:string,value:string)=>void};
    Capacitor?: {getPlatform?:()=>string};
  }
}
const local=feed.parse(__BUNDLED_NEWS__);
const desktop=window.atlasDesktop;
const platform:Platform=desktop?.platform==='darwin'||desktop?.platform==='win32' ? desktop.platform :
  window.Capacitor?.getPlatform?.()==='android' ? 'android' : 'web';
const installed=platform!=='web';
const version=installed ? __ATLAS_VERSION__ : __ATLAS_WEB_VERSION__;
const keyName=(key:string)=>key==='read'?'anatomy-pro-read-announcement-id':'atlas-update-'+key;
function read(key:string){
  try{return desktop?desktop.read(key):localStorage.getItem(keyName(key))}catch{return null}
}
function save(key:string,value:string){
  try{if(desktop)desktop.save(key,value);else localStorage.setItem(keyName(key),value)}catch{/* Storage disabled. */}
}
function initial():News{
  try{
    const cached=feed.parse(JSON.parse(read('news')||'null'));
    const cv=targetRelease(cached,platform);
    const lv=targetRelease(local,platform);
    if(compare(cv,version)>=0 && compare(cv,lv)>=0 && cached.updatedAt>=local.updatedAt && (cached.updatedAt>local.updatedAt || cached.latestId===local.latestId)) {
      return cached;
    }
  }catch{/* Missing or incomplete cache. */}
  return local;
}
async function reloadFreshWeb(){
  try{
    if('serviceWorker' in navigator){
      const regs=await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map(r=>r.unregister()));
    }
    if('caches' in window){
      const keys=await caches.keys();
      await Promise.all(keys.filter(k=>k.startsWith('anatomy-pro-shell-')||k.startsWith('anatomy-pro-sup-')).map(k=>caches.delete(k)));
    }
  }catch{/* Fallback to reload */}
  window.location.reload();
}

export function AuthorAnnouncements() {
  const dialog = useRef<HTMLDialogElement>(null);
  const update = useRef<HTMLDialogElement>(null);
  const [data,setData]=useState(initial);
  const latest=useRef(data);
  const [seen,setSeen]=useState(()=>read('read'));
  const [status,setStatus]=useState('');
  const [busy,setBusy]=useState(false);
  const [available,setAvailable]=useState<News|null>(null);
  const pending=useRef<Promise<News>|null>(null);
  const run=useRef(0);
  const unread=seen!==data.latestId;
  const check=useCallback(async(reason:'start'|'manual'|'open'|'online')=>{
    const id=++run.current;
    setBusy(true);
    setStatus('正在检查更新…');
    if(!installed && reason==='manual' && 'serviceWorker' in navigator){
      void navigator.serviceWorker.getRegistration().then(r=>r?.update()).catch(()=>{});
    }
    try{
      const minVer=targetRelease(latest.current,platform);
      const news=await (pending.current??=fetchNews(minVer,platform,latest.current.updatedAt).finally(()=>{pending.current=null}));
      if(id!==run.current)return;
      const prevId=latest.current.latestId;
      latest.current=news;
      setData(news);
      save('news',JSON.stringify(news));
      if(dialog.current?.open){setSeen(news.latestId);save('read',news.latestId)}
      const remoteVer=targetRelease(news,platform);
      const newer=compare(remoteVer,version)>0;
      setStatus(newer?'有新版本 v'+remoteVer:(news.latestId!==prevId?'已是最新版本（公告已同步）':'已是最新版本'));
      if(newer && (reason==='manual' || (installed && reason!=='open' && canNotify(remoteVer,read('skip'),read('later'))))){
        setAvailable(news);
        if(!update.current?.open)update.current?.showModal();
      }
    }catch{
      if(id===run.current)setStatus('暂时无法联网检查，正在显示本地公告。');
    }finally{if(id===run.current)setBusy(false)}
  },[]);
  useEffect(()=>{
    void check('start');
    const online=()=>void check('online');
    window.addEventListener('online',online);
    return ()=>{run.current++;window.removeEventListener('online',online)};
  },[check]);
  const open=()=>{
    setSeen(data.latestId);save('read',data.latestId);
    dialog.current?.showModal();
    void check('open');
  };
  const close=()=>dialog.current?.close();
  function dismiss(skip=false){
    if(available){
      const remoteVer=targetRelease(available,platform);
      if(skip) save('skip',remoteVer);
      else save('later',remoteVer+'|'+(Date.now()+86400000));
    }
    update.current?.close();
  }
  const availableVer=available?targetRelease(available,platform):'';
  const details=available?.items.find(i=>i.version==='v'+availableVer);

  return (
    <>
      <button
        type="button"
        className="ann-trigger"
        onClick={open}
        title="查看作者更新公告"
        aria-label="作者公告"
      >
        <Megaphone size={15} />
        <span>公告</span>
        {unread && <span className="ann-dot" aria-label="有未读更新公告" />}
      </button>

      {createPortal(
        <dialog
          ref={dialog}
          className="ann-dialog"
          aria-labelledby="ann-title"
          onClose={e => e.currentTarget.querySelectorAll('details[open]').forEach(el => el.removeAttribute('open'))}
          onClick={e => {
            if (e.target === dialog.current) close();
          }}
        >
          <section>
            <button type="button" className="dismiss" onClick={close} aria-label="关闭公告栏">
              <X size={18} />
            </button>

            <h2 id="ann-title">
              <Megaphone size={20} /> 作者公告栏
            </h2>
            <p className="ann-sub">
              版本更新、模型补全与离线包发布都将第一时间在这里同步 · 最近更新 {data.updatedAt}
            </p>

            <div className="ann-version">
              <span>当前版本 v{version} · {{web:'网页',android:'Android',darwin:'macOS',win32:'Windows'}[platform]}</span>
              <button type="button" disabled={busy} onClick={()=>void check('manual')}>检查更新</button>
              <small role="status">{status}</small>
            </div>
            {data.authorNote && (
              <div className="ann-note">
                <Sparkles size={15} className="ann-note-icon" />
                <span>{data.authorNote}</span>
              </div>
            )}

            <div className="ann-list">
              {data.items.map(item => (
                <article key={item.id} className={`ann-card ${item.pinned ? 'pinned' : ''}`}>
                  <div className="ann-card-head">
                    <div className="ann-badges">
                      {item.pinned && (
                        <span className="ann-badge pin">
                          <Pin size={11} /> 置顶
                        </span>
                      )}
                      {item.version && <span className="ann-badge ver">{item.version}</span>}
                      {item.tag && <span className="ann-badge tag">{item.tag}</span>}
                    </div>
                    <time className="ann-date">{item.date}</time>
                  </div>

                  <h3 className="ann-card-title">{item.title}</h3>
                  <p className="ann-card-summary">{item.summary}</p>

                  {item.highlights && item.highlights.length > 0 && (
                    <ul className="ann-highlights">
                      {item.highlights.map((h, i) => (
                        <li key={i}>
                          <strong>{h.label}</strong>
                          <span>{h.detail}</span>
                        </li>
                      ))}
                    </ul>
                  )}

                  {item.links && item.links.length > 0 && (
                    <div className="ann-links">
                      {item.links.map((lk, i) => (
                        <a
                          key={i}
                          href={lk.url}
                          target="_blank"
                          rel="noreferrer"
                          className="ann-link-btn"
                        >
                          <ExternalLink size={13} />
                          <span>{lk.label}</span>
                        </a>
                      ))}
                    </div>
                  )}

                  {item.closing && <p className="ann-closing">{item.closing}</p>}
                  {item.aside && (
                    <details className="ann-aside">
                      <summary>开发者彩蛋 · 致 Gemini Neon（含粗口）</summary>
                      <h4>{item.aside.title}</h4>
                      <p>{item.aside.intro}</p>
                      <ul>{item.aside.jokes.map(line => <li key={line}>{line}</li>)}</ul>
                      <p>{item.aside.finding}</p>
                      <blockquote>{item.aside.quote}</blockquote>
                      {item.aside.closing.map(line => <p key={line}>{line}</p>)}
                      <footer>{item.aside.signature}</footer>
                    </details>
                  )}
                </article>
              ))}
            </div>

            {data.contact && (
              <div className="ann-footer">
                <Mail size={13} />
                <span>
                  问题反馈与结构许愿：
                  <a href={`mailto:${data.contact}`}>{data.contact}</a>
                </span>
              </div>
            )}
          </section>
        </dialog>,
        document.body,
      )}
      {createPortal(
        <dialog ref={update} className="ann-dialog app-update" aria-labelledby="update-title"
          onCancel={e=>{e.preventDefault();dismiss()}} onKeyDown={e=>e.stopPropagation()}>
          {available && <section>
            <h2 id="update-title"><Sparkles size={20}/>发现新版本 v{availableVer}</h2>
            <p className="ann-sub">当前版本 v{version}</p>
            <h3>{details?.title}</h3>
            <p>{details?.summary}</p>
            <ul>{details?.highlights?.slice(0,4).map(h=><li key={h.label}>{h.detail}</li>)}</ul>
            {installed ? <>
              <p>将通过浏览器下载{{android:' Android APK',darwin:' macOS Apple Silicon DMG',win32:' Windows x64 EXE',web:''}[platform]}，请在下载后手动安装。</p>
              <a className="update-cta" href={download(availableVer,platform)} target="_blank" rel="noopener noreferrer" onClick={()=>update.current?.close()}>立即更新</a>
              <a className="update-fallback" target="_blank" rel="noopener noreferrer" href={releases+'/tag/v'+availableVer}>查看发布页及校验文件 ↗</a>
            </> : <button className="update-cta" onClick={()=>void reloadFreshWeb()}>刷新网页获取新版</button>}
            <div className="update-choices">
              <button onClick={()=>dismiss()}>稍后提醒（24 小时）</button>
              <button onClick={()=>dismiss(true)}>跳过此版本</button>
            </div>
          </section>}
        </dialog>,document.body,
      )}
    </>
  );
}
