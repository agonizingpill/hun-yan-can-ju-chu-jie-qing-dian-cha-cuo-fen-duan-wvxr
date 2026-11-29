from fastapi import HTTPException
from sqlalchemy import select

from core.audit import record
from core.db import transaction
from core.queueing import result, submit
from domain.evidence_tables import counts, issues, transfers
from domain.labels import CaseState, FrameStatus, IssueState, TransferState, TransferTiming
from domain.learning import FEATURES
from domain.manifest import cases, placements
from domain.readback import all_rows, one
from domain.reconciliation import net_inbound, restored_counts, segment_tickets


def _check_state(item):
    if item['state'] != CaseState.AT_TABLE:
        raise HTTPException(409, '独占箱码尚未交台、撞码锁定或已经结单')


def probe(form, user):
    with transaction() as conn:
        placement = one(conn, placements, form.placement_code)
        item = one(conn, cases, placement['case_code'], lock=True)
        _check_state(item)
        raw = form.model_dump()
        # 有调盘时实点可能高于出箱数（调入）或回收高于席间（席间后调入），
        # 逐段不增不在实点上卡，签入时按“还原数”统一裁决
        if raw['table_count'] < 0 or raw['return_count'] < 0:
            raise HTTPException(409, '清点读数不能为负')
        # 同箱重新复核：先前草票顶为 blocked，只有最新草票可签
        prior = all_rows(conn, counts, counts.c.placement_code == placement['code'],
                         counts.c.status == FrameStatus.DRAFT)
        for old in prior:
            conn.execute(counts.update().where(counts.c.code == old['code'])
                         .values(status=FrameStatus.BLOCKED))
        out = placement['outbound_count']
        capacity = item['capacity']
        inputs = {'outbound_delta': (capacity - out) / capacity,
                  'table_delta': (out - form.table_count) / capacity,
                  'return_delta': (form.table_count - form.return_count) / capacity,
                  **{name: raw[name] for name in FEATURES[3:]}}
        queued = submit(user, {'counts': raw, 'features': inputs})
        # 草票先落库：调盘若在签入前入账，会把它置为 blocked，旧票即签不了
        conn.execute(counts.insert().values(
            code=queued['token'][:22], placement_code=placement['code'],
            table_count=raw['table_count'], return_count=raw['return_count'],
            covered_ratio=raw['covered_ratio'], blur_share=raw['blur_share'],
            edge_overlap=raw['edge_overlap'], handoff_gap=raw['handoff_gap'],
            model_segment='pending', votes={}, missing=0,
            compute_token=queued['token'], status=FrameStatus.DRAFT))
        record(conn, user, f'count_propose:{queued["token"][:22]}')
        return queued


def _posted_transfers(conn, placement_code):
    rows = all_rows(conn, transfers, transfers.c.state == TransferState.POSTED)
    return [r for r in rows
            if r['from_placement'] == placement_code or r['to_placement'] == placement_code]


def certify(form, user):
    job = result(user, form.token)
    raw = job['input']['counts']
    label = job['result']
    with transaction() as conn:
        frame = conn.execute(select(counts).where(counts.c.compute_token == form.token)) \
            .mappings().first()
        if frame is None:
            raise HTTPException(404, '清点草票不存在或已被清理')
        frame = dict(frame)
        placement = one(conn, placements, raw['placement_code'], lock=True)
        item = one(conn, cases, placement['case_code'], lock=True)
        _check_state(item)
        if frame['status'] == FrameStatus.BLOCKED:
            raise HTTPException(409, '该清点票已被调盘入账或更新复核顶下，旧票签不了，请按最新实点重新复核')
        if frame['status'] == FrameStatus.SIGNED:
            raise HTTPException(409, '该清点票已签入，不能重复签入')

        posted = _posted_transfers(conn, placement['code'])
        # 席间点数前净调入：只算 before_table；回收前净调入：两档都算
        net_before_table = net_inbound(posted, placement['code'], TransferTiming.BEFORE_TABLE)
        net_before_return = net_inbound(posted, placement['code'], TransferTiming.AFTER_TABLE)
        restore = restored_counts(placement['outbound_count'], raw['table_count'],
                                  raw['return_count'], net_before_table, net_before_return)
        tickets = segment_tickets(placement['outbound_count'],
                                  restore['restored_table'], restore['restored_return'],
                                  restore['monotonic_ok'])
        if tickets is None:
            raise HTTPException(409, '还原数未能逐段不增，调盘与实点对不上，不能拿来算分段票和缺件')

        missing = tickets['total_missing']
        conn.execute(counts.update().where(counts.c.code == frame['code']).values(
            model_segment=label['model_segment'], votes=label['votes'], missing=missing,
            signed_by=user['sub'], status=FrameStatus.SIGNED,
            net_in_before_table=net_before_table, net_in_before_return=net_before_return,
            restored_table=restore['restored_table'], restored_return=restore['restored_return'],
            table_missing=tickets['table_missing'], return_missing=tickets['return_missing'],
            monotonic_ok=1))
        if missing:
            code = 'LOSS-' + frame['code'][:21]
            conn.execute(issues.insert().values(
                code=code, case_code=item['code'], placement_code=placement['code'],
                frame_code=frame['code'], category='count_loss', state=IssueState.OPEN))
            state = CaseState.LOCKED
        else:
            state = CaseState.CLOSED
        conn.execute(cases.update().where(cases.c.code == item['code']).values(state=state))
        record(conn, user, f'capture:{frame["code"]}:{missing}')
        return one(conn, counts, frame['code'])
