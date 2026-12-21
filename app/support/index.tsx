import {useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {Coffee, Heart, Copy, Download, X} from 'lucide-react';
import wechat from './wechat.jpg';
import alipay from './alipay.jpg';
import './support.css';

const methods = [
  {name: '微信', image: wechat, id: 'wechat'},
  {name: '支付宝', image: alipay, id: 'alipay'},
];

const tiers = [
  [3, '请作者喝杯可乐'], [5, '请作者吃根烤肠'],
  [12, '请作者喝杯咖啡'], [30, '支持长期维护'],
] as const;

function Confetti() {
  const layer = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = layer.current!;
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !box.animate) return;
    const colors = ['#188473', '#f1ac31', '#ea6872', '#6496ef', '#ad76dd'];
    for (let i = 0; i < 76; i++) {
      const piece = document.createElement('i');
      const side = i % 2 ? 1 : -1;
      const x = side * box.clientWidth * (0.18 + Math.random() * 0.84);
      const up = 380 + Math.random() * 450;
      const spin = side * (300 + Math.random() * 660);
      piece.style.left = side === 1 ? '0' : '100%';
      piece.style.background = colors[i % colors.length];
      box.appendChild(piece);
      const frames = Array.from({length: 31}, (_, j) => {
        const t = j / 30;
        return {
          transform: `translate(${x*t*(2-t)}px,${(up+115)*t*t-up*t}px) rotate(${spin*t}deg) rotateY(${spin*t*2}deg)`,
          opacity: Math.min(1, (1-t)*5),
        };
      });
      piece.animate(frames, {duration: 1400 + Math.random()*500, delay: Math.random()*220})
        .onfinish = () => piece.remove();
    }
    return () => box.replaceChildren();
  }, []);
  return <div className="support-confetti" aria-hidden="true" ref={layer}/>;
}

export function AuthorSupport() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [thanks, setThanks] = useState(false);
  const [preset, setPreset] = useState<number | null>(5);
  const [custom, setCustom] = useState('');
  const [method, setMethod] = useState(methods[0]);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const onOpen = () => dialog.current?.showModal();
    window.addEventListener('open-author-support', onOpen);
    return () => window.removeEventListener('open-author-support', onOpen);
  }, []);
  const raw = custom.trim();
  const valid = /^\d{1,7}(\.\d{1,2})?$/.test(raw) && Number(raw) > 0;
  const amount = preset ?? (valid ? Number(raw) : null);

  async function copyAmount() {
    try {
      await navigator.clipboard.writeText(String(amount));
      setNotice('金额已复制，请在付款时粘贴。');
    } catch {
      setNotice('浏览器未允许复制，请手动输入金额。');
    }
  }

  return <>
    <button type="button" className="support-trigger" aria-label="支持作者" title="支持作者"
      aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
      <Coffee size={17}/><span>支持作者</span>
    </button>
    {createPortal(
      <dialog ref={dialog} className="author-support" aria-labelledby="support-heading"
        onKeyDown={e => e.stopPropagation()}
        onClick={e => { if (e.target === e.currentTarget) dialog.current?.close(); }}
        onClose={() => { setNotice(''); setCustom(''); setPreset(5); setThanks(false); }}>
        <section>
          <button className="dismiss" aria-label="关闭赞赏窗口" onClick={() => dialog.current?.close()}><X size={19}/></button>
          {thanks ? <div className="support-thanks">
            <Confetti/>
            <Heart size={44} fill="#d8f1e9" color="#216b62"/>
            <h2 id="support-heading" role="status">谢谢你的支持！</h2>
            <p>愿这份图谱陪你学好解剖，探索更多人体奥秘。</p>
            <button autoFocus onClick={() => dialog.current?.close()}>返回图谱</button>
          </div> : <>
          <h2 id="support-heading"><Coffee size={23}/>支持作者</h2>
          <p>赞赏将用于服务器维护和模型完善。所有功能免费开放，是否赞赏由你决定。</p>
          <div className="amounts" role="group" aria-label="推荐金额">
            {tiers.map(([value, label]) =>
              <button key={value} aria-pressed={preset === value}
                onClick={() => { setPreset(value); setCustom(''); setNotice(''); }}>¥{value}<small>{label}</small></button>)}
          </div>
          <label className="custom-amount">自定义金额
            <input inputMode="decimal" placeholder="输入金额" value={custom}
              aria-invalid={preset === null && !!raw && !valid} aria-describedby="amount-hint"
              onFocus={() => { setPreset(null); setNotice(''); }}
              onChange={e => { setCustom(e.target.value); setPreset(null); setNotice(''); }}/>元
          </label>
          <div className="methods" role="group" aria-label="支付方式">
            {methods.map(item => <button key={item.id} aria-pressed={item === method}
              onClick={() => { setMethod(item); setNotice(''); }}>{item.name}支付</button>)}
          </div>
          {amount !== null && <>
            <div className="code-frame" key={method.id}>
              <img loading="lazy" src={method.image} className={method.id} alt={method.name+'收款码'}/>
            </div>
            <div className="support-actions">
              <button onClick={copyAmount}><Copy size={15}/>复制金额 ¥{amount}</button>
              <a href={method.image} download={method.name+'收款码.jpg'}><Download size={15}/>保存收款码</a>
            </div>
          </>}
          <p role="status" id="amount-hint">{amount === null
            ? '请输入大于 0 的金额，整数最多 7 位，小数最多 2 位。'
            : notice || '扫码或保存后从相册识别，金额需在'+method.name+'中手动填写；备注昵称可登记至「集款」鸣谢榜。'}</p>
          {amount !== null && <button className="support-done" onClick={() => setThanks(true)}>
            <Heart size={16}/>我已打赏
          </button>}
          </>}
        </section>
      </dialog>,document.body)}
  </>;
}
