from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from core.audit import record
from core.db import transaction
from domain.evidence_tables import counts, transfers
from domain.labels import CaseState, FrameStatus, TransferState
from domain.manifest import cases, placements
from domain.readback import all_rows, one


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _existing_idempotent(conn, idem_key):
    row = conn.execute(select(transfers).where(transfers.c.idem_key == idem_key)).mappings().first()
    return dict(row) if row else None


def _block_stale_frames(conn, placement_code):
    """调盘入账后，把尚未签入的旧草票全部置为 blocked。"""
    frames = all_rows(conn, counts, counts.c.placement_code == placement_code)
    for frame in frames:
        if frame['status'] != FrameStatus.DRAFT:
            continue
        # 草票同时带席间与回收两个读数；任一段受调盘影响，整张旧票都不能再签
        conn.execute(counts.update().where(counts.c.code == frame['code']).values(status=FrameStatus.BLOCKED))


def propose(form, user):
    raw = form.model_dump()
    with transaction() as conn:
        repeat = _existing_idempotent(conn, raw['idem_key'])
        if repeat is not None:
            # 网络重试：同一幂等键直接回放原凭证，不重复建单
            return repeat
        source = one(conn, placements, raw['from_placement'], lock=True)
        target = one(conn, placements, raw['to_placement'], lock=True)
        source_case = one(conn, cases, source['case_code'], lock=True)
        target_case = one(conn, cases, target['case_code'], lock=True)
        if source_case['code'] == target_case['code']:
            raise HTTPException(409, '调盘必须发生在两个不同的箱之间')
        if source_case['dish'] != target_case['dish']:
            raise HTTPException(409, '只登记同场同款餐盘的调盘，两款餐具不能互匀')
        # 锁箱/在台/已签都允许先挂调盘；能否入账由双方认账时的先签先赢统一裁决
        if raw['quantity'] > source_case['capacity']:
            raise HTTPException(409, '调盘数量不能超过整箱容量')
        pending = all_rows(conn, transfers, transfers.c.state == TransferState.PENDING)
        busy = {p['from_placement'] for p in pending} | {p['to_placement'] for p in pending}
        if source['code'] in busy or target['code'] in busy:
            raise HTTPException(409, '其中一箱还有待双方认账的调盘，先认账或退回')
        conn.execute(transfers.insert().values(
            code=raw['code'], idem_key=raw['idem_key'],
            from_placement=source['code'], to_placement=target['code'],
            dish=source_case['dish'], quantity=raw['quantity'], timing=raw['timing'],
            state=TransferState.PENDING, created_at=_now()))
        record(conn, user, f'transfer_propose:{raw["code"]}:{raw["timing"]}')
        return one(conn, transfers, raw['code'])


def acknowledge(form, user):
    raw = form.model_dump()
    with transaction() as conn:
        item = one(conn, transfers, raw['code'], lock=True)
        # 已入账/已退回后的认账重试：回放终态，不重复扣盘
        if item['state'] != TransferState.PENDING:
            return item
        if raw['placement'] not in (item['from_placement'], item['to_placement']):
            raise HTTPException(404, '该箱不是这笔调盘的当事箱')
        if raw['placement'] == item['from_placement']:
            if item['from_ack_idem'] == raw['idem_key'] or item['from_ack_by']:
                item = one(conn, transfers, item['code'])
            else:
                conn.execute(transfers.update().where(transfers.c.code == item['code'])
                             .values(from_ack_by=user['sub'], from_ack_idem=raw['idem_key']))
                record(conn, user, f'transfer_ack_from:{item["code"]}')
        else:
            if item['to_ack_idem'] == raw['idem_key'] or item['to_ack_by']:
                item = one(conn, transfers, item['code'])
            else:
                conn.execute(transfers.update().where(transfers.c.code == item['code'])
                             .values(to_ack_by=user['sub'], to_ack_idem=raw['idem_key']))
                record(conn, user, f'transfer_ack_to:{item["code"]}')
        item = one(conn, transfers, item['code'])
        if item['from_ack_by'] and item['to_ack_by']:
            _post(conn, item, user)
        return one(conn, transfers, item['code'])


def _post(conn, item, user):
    """双方认账齐了以后入账；任一箱先签了受影响段的票，整笔退回。"""
    source = one(conn, placements, item['from_placement'], lock=True)
    target = one(conn, placements, item['to_placement'], lock=True)
    # 先签先赢优先裁决：任一箱先签入受影响段的有效票，整笔调盘退回，不扣任何箱
    for placement_code in (source['code'], target['code']):
        frames = all_rows(conn, counts, counts.c.placement_code == placement_code,
                          counts.c.status == FrameStatus.SIGNED)
        if frames:
            conn.execute(transfers.update().where(transfers.c.code == item['code']).values(
                state=TransferState.REJECTED,
                reject_reason='当事箱已先签入受影响清点段票，整笔调盘退回'))
            record(conn, user, f'transfer_reject:{item["code"]}:signed_first')
            return
    for placement_code in (source['code'], target['code']):
        case = one(conn, cases, _case_of(conn, placement_code), lock=True)
        if case['state'] != CaseState.AT_TABLE:
            conn.execute(transfers.update().where(transfers.c.code == item['code']).values(
                state=TransferState.REJECTED, reject_reason='当事箱已锁箱或结单'))
            record(conn, user, f'transfer_reject:{item["code"]}:case_state')
            return
    # 入账：两箱的旧草票一律签不了
    _block_stale_frames(conn, source['code'])
    _block_stale_frames(conn, target['code'])
    conn.execute(transfers.update().where(transfers.c.code == item['code']).values(
        state=TransferState.POSTED, posted_by=user['sub'], posted_at=_now()))
    record(conn, user, f'transfer_post:{item["code"]}:{item["quantity"]}')


def _case_of(conn, placement_code):
    return one(conn, placements, placement_code)['case_code']
