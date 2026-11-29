import {el} from '../dom.js';
import {room} from '../banquet-api.js';
import {desk, fields, frameStatus, segments} from '../custody-state.js';
import {action, input, mayWrite, picker} from '../forms.js';
import {status, titleBlock} from '../widgets.js';
import {pill} from '../components/pill.js';
import {portion} from '../components/portion.js';
import {probability} from '../components/probability.js';

function compareLine(frame) {
  return el('div', {class: 'compare'},
    el('div', {}, el('h4', {}, '实点'), portion([frame.outbound_count, frame.table_count, frame.return_count])),
    el('div', {}, el('h4', {}, '还原数（扣净调入）'),
      portion([frame.outbound_count, frame.restored_table, frame.restored_return])));
}

export async function counts(root, role) {
  const entry = el('section', {class: 'action'});
  const statement = el('section', {class: 'ledger'});
  async function load(message) {
    const [layout, records, allFrames] = await Promise.all(
      [room.layout(), room.counts(), room.drafts()]);
    const assignments = layout.placements.filter(line =>
      layout.cases.find(item => item.code === line.case_code)?.state === 'at_table');
    const blocked = allFrames.filter(item => item.status === 'blocked');
    entry.replaceChildren(...[el('h2', {}, '计数证据'),
      message ? status(message, 'ok') : null,
      // 持久结果区：load 重建表单时不丢失分段票比与签入按钮
      el('div', {id: 'count-result', class: 'result'})].filter(Boolean));
    const output = document.getElementById('count-result');
    const ledgerNodes = [
      el('h2', {}, '实点与还原数并排'),
      ...(records.length ? records.map(item => {
        const link = layout.placements.find(line => line.code === item.placement_code);
        return el('details', {class: 'ticket', open: ''},
          el('summary', {}, item.code + ' · ' + (link?.case_code || item.placement_code)
            + ' · ' + item.missing + ' 缺件'), pill(frameStatus, item.status),
          compareLine(item),
          el('p', {class: 'mono'}, '净调入 席间前 ' + item.net_in_before_table
            + ' / 回收前 ' + item.net_in_before_return),
          el('p', {class: 'mono'}, '分段缺件 席间 ' + item.table_missing
            + ' · 回收 ' + item.return_missing),
          pill(segments, item.model_segment), probability(item.votes));
      }) : [status('清点签入后，在此并排看实点与还原数。')]),
      blocked.length ? el('div', {}, el('h3', {}, '被阻断的旧票'),
        ...blocked.map(item => el('p', {class: 'tray'}, item.code + ' · ' + item.placement_code
          + ' · 调盘先入账或已重新复核，旧票签不了'))) : null,
    ].filter(Boolean);
    statement.replaceChildren(...ledgerNodes);
    if (!mayWrite(role) || !assignments.length) {
      entry.append(status('可清点的箱须先签收且没有差错锁。'));
      return;
    }
    entry.append(action('count-frame', [
      picker('placement_code', '宴台箱交接',
        assignments.map(line => [line.code, line.code + ' / ' + line.case_code]), desk.placement),
      el('div', {class: 'fields'}, input('table_count', '席间实数', {type: 'number', min: '0', max: '36', value: '8'}),
        input('return_count', '回收实数', {type: 'number', min: '0', max: '36', value: '7'})),
      el('div', {class: 'fields'}, Object.entries(fields).map(([name, label]) => input(name, label,
        {type: 'number', min: '0', max: '1', step: '.01', value: '.2'}))),
    ], '复核分段', async form => {
      const selected = assignments.find(line => line.code === form.get('placement_code'));
      const numbers = Object.fromEntries(['table_count', 'return_count', ...Object.keys(fields)]
        .map(name => [name, Number(form.get(name))]));
      const queued = await room.proposal({placement_code: selected.code, ...numbers});
      const review = await room.result(queued.token, item => {
        if (item.status === 'queued') output.replaceChildren(status('等候分段判别'));
      });
      if (review.status !== 'ready') throw new Error(review.detail);
      const prediction = review.result;
      output.replaceChildren(el('h3', {}, '分段票比'),
        portion([selected.outbound_count, numbers.table_count, numbers.return_count]),
        pill(segments, prediction.model_segment), probability(prediction.votes),
        el('p', {class: 'mono'}, prediction.model + ' · 留出 ' + prediction.holdout.holdout + ' 条'),
        action('sign-count', [], '签入清点单', async () => {
          const record = await room.sign({token: queued.token});
          if (record.missing) desk.issue = 'LOSS-' + record.code.slice(0, 21);
          await load(record.code + (record.missing ? ' 缺 ' + record.missing + ' 件，已锁箱。' : ' 已平衡结单。'));
        }));
    }));
  }
  root.replaceChildren(titleBlock('曼禾 · 分段清点', '按还原数复核',
    '席间和回收实点各扣掉此前净调入得到还原数；还原数逐段不增才拿来算分段票和缺件。'),
    el('div', {class: 'split reverse'}, entry, statement));
  await load();
}
