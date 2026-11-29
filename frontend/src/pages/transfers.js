import {el} from '../dom.js';
import {room} from '../banquet-api.js';
import {frameStatus, transferState, transferTiming} from '../custody-state.js';
import {action, body, input, mayWrite, picker} from '../forms.js';
import {status, titleBlock} from '../widgets.js';
import {pill} from '../components/pill.js';

export async function transfers(root, role) {
  const ledger = el('section', {class: 'ledger'});
  const panel = el('section', {class: 'action'});

  async function load(message) {
    const [moves, data] = await Promise.all([room.transfers(), room.layout()]);
    const caseOf = code => data.cases.find(item => item.code === code);
    const placeOf = code => data.placements.find(line => line.code === code);
    const optionText = line => {
      const item = caseOf(line.case_code);
      return line.code + ' / ' + item.code + ' ' + item.dish + ' / ' + line.table_code;
    };
    ledger.replaceChildren(...[
      el('h2', {}, '席间调盘账'),
      message ? status(message, 'ok') : null,
      ...(moves.length ? moves.map(move => el('details', {class: 'ticket'},
        el('summary', {}, move.code + ' · ' + move.quantity + ' 件 · ' + move.dish),
        pill(transferState, move.state), pill(transferTiming, move.timing),
        el('p', {class: 'callout'}, '调出 ' + move.from_case + '（' + move.from_table + '） → 调入 '
          + move.to_case + '（' + move.to_table + '）'),
        el('p', {class: 'mono'}, '调出方认账 ' + (move.from_ack_by || '—')
          + ' · 调入方认账 ' + (move.to_ack_by || '—')),
        move.reject_reason ? status('退回原因：' + move.reject_reason, 'error') : null,
        move.posted_at ? el('p', {class: 'mono'}, '入账 ' + move.posted_at) : null))
        : [status('暂无调盘凭证。匀盘须双方认账才入账。')]),
    ].filter(Boolean));

    panel.replaceChildren(el('h2', {}, '登记同场同款调盘'));
    if (!mayWrite(role)) {
      panel.append(status('只读过目调盘凭证与认账状态。'));
      return;
    }
    // 只列未结单的在台/锁箱交接，按同款分组供选择
    const usable = data.placements.filter(line =>
      caseOf(line.case_code)?.state !== 'closed');
    const options = usable.map(line => [line.code, optionText(line)]);
    panel.append(action('transfer-propose', [
      input('code', '调盘编号', {placeholder: 'TR-1124-01'}),
      input('idem_key', '幂等键（重试不变）', {value: 'idem-' + crypto.randomUUID()}),
      picker('from_placement', '调出箱交接', options),
      picker('to_placement', '调入箱交接', options),
      el('div', {class: 'fields'},
        input('quantity', '匀盘件数', {type: 'number', min: '1', max: '36', value: '2'}),
        picker('timing', '发生时点', Object.entries(transferTiming))),
    ], '发起调盘（待双方认账）', async form => {
      const values = body(form);
      if (values.from_placement === values.to_placement) throw new Error('调出箱与调入箱不能相同');
      await room.transfer({...values, quantity: Number(values.quantity)});
      await load(values.code + ' 已挂账，等待两箱各自认账。');
    }));

    const pending = moves.filter(move => move.state === 'pending');
    if (pending.length) {
      panel.append(el('h3', {}, '待认账调盘'));
      for (const move of pending) {
        for (const side of [['from_placement', '调出方'], ['to_placement', '调入方']]) {
          const [key, label] = side;
          const acked = key === 'from_placement' ? move.from_ack_by : move.to_ack_by;
          const card = el('div', {class: 'tray'},
            el('p', {}, move.code + ' · ' + label + ' ' + move[key]),
            acked ? status('已由 ' + acked + ' 认账', 'ok')
              : action('ack-' + move.code + '-' + key, [
                input('idem_key', '认账幂等键', {value: 'ack-' + crypto.randomUUID()}),
              ], label + '认账', async form => {
                await room.ack({code: move.code, idem_key: form.get('idem_key'),
                  placement: move[key]});
                await load(move.code + ' ' + label + '已认账。');
              }));
          panel.append(card);
        }
      }
    }
  }

  root.replaceChildren(titleBlock('曼禾 · 席间调盘', '同场同款匀盘与双方认账',
    '写明调盘发生在席间点数前还是后；双方认账才入账，重试不重复扣盘。任一箱先签清点票，整笔调盘退回。'),
    el('div', {class: 'split'}, ledger, panel));
  await load();
}
