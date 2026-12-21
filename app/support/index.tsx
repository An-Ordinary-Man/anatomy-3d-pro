import {useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {Coffee, Copy, Download, X} from 'lucide-react';
import wechat from './wechat.jpg';
import alipay from './alipay.jpg';
import './support.css';

const methods = [
  {name: '微信', image: wechat, id: 'wechat'},
  {name: '支付宝', image: alipay, id: 'alipay'},
];

export function AuthorSupport() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preset, setPreset] = useState<number | null>(6);
  const [custom, setCustom] = useState('');
  const [method, setMethod] = useState(methods[0]);
  const [notice, setNotice] = useState('');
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
        onClose={() => { setNotice(''); setCustom(''); setPreset(6); }}>
        <section>
          <button className="dismiss" aria-label="关闭赞赏窗口" onClick={() => dialog.current?.close()}><X size={19}/></button>
          <h2 id="support-heading"><Coffee size={23}/>请作者喝杯咖啡</h2>
          <p>赞赏将用于服务器维护和模型完善。所有功能免费开放，是否赞赏由你决定。</p>
          <div className="amounts" role="group" aria-label="推荐金额">
            {[3,6,12,30].map(value =>
              <button key={value} aria-pressed={preset === value}
                onClick={() => { setPreset(value); setCustom(''); setNotice(''); }}>¥{value}</button>)}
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
            : notice || '扫码或保存后从相册识别，金额需在'+method.name+'中手动填写。'}</p>
        </section>
      </dialog>,document.body)}
  </>;
}
