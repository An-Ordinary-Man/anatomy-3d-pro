import {Network} from 'lucide-react';
import {labels, channel, type Section, type Mode} from './organ-relations';

const refs: Record<string, string> = {
  M: '肌肉表',
  E: '眼外肌',
  O: '腹外斜肌',
  A: '腹壁',
  V: '脏器与血管',
  N: '神经表',
  T: '甲状腺',
  J: '局部解剖',
  L: '淋巴表',
  H: 'HRA 结构',
  B: '脑血供',
  FMA: 'FMA 5.1',
};

export function RelationCard({
  sections,
  mode,
  onPick,
  region,
  combined,
}: {
  sections: Section[];
  mode: Mode;
  onPick: (m: Mode) => void;
  region?: string;
  combined: boolean;
}) {
  if (!sections.length) return <div className="relation-card">该结构暂无可核对的独立关联记录。</div>;
  const count = sections.filter(s => s.ids.length).length;
  return (
    <div className="relation-card">
      <div className="relation-head">
        <Network size={15} />
        <strong>
          {region && region + ' · '}解剖关联
        </strong>
      </div>
      {combined && <small>当前为组合选择，点击下方类别可在 3D 模型中高亮显示。</small>}
      {count > 0 && <small>点击类别高亮可用 3D 模型；数字为可高亮网格数，未建模细支仅供文字参考。</small>}
      {count > 1 && (
        <button
          type="button"
          className={'rel-btn rel-all ' + (mode === 'all' ? 'active' : '')}
          aria-pressed={mode === 'all'}
          onClick={() => onPick('all')}
        >
          全部关联透视
        </button>
      )}
      {sections.map(s => (
        <div className="relation-entry" key={s.kind}>
          {s.ids.length ? (
            <button
              type="button"
              className={'rel-btn ' + (mode === s.kind ? 'active' : '')}
              aria-pressed={mode === s.kind}
              onClick={() => onPick(s.kind)}
            >
              <i className={'legend-dot ' + ({arteries: 'artery', nerves: 'nerve', context: 'bone'})[channel(s.kind)]} />
              {labels[s.kind]} · {s.ids.length}
            </button>
          ) : (
            <b>{labels[s.kind]} · 仅文字</b>
          )}
          {s.notes.length > 0 && <p>{s.notes.join('；')}</p>}
          {s.names.length > 0 && <p>{s.names.join('、')}</p>}
          <small>{s.refs.map(r => refs[r]).join(' / ')}</small>
        </div>
      ))}
      <a href={import.meta.env.BASE_URL + 'relations.html'} target="_blank" rel="noreferrer">
        资料来源与标注范围 ↗
      </a>
    </div>
  );
}
