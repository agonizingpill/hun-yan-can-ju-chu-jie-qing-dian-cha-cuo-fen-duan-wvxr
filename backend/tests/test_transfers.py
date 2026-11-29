import pytest
from sqlalchemy import select

from core.db import transaction
from domain import counting, transferring
from domain.evidence_tables import counts, transfers
from domain.forms import CountFrame, Signature, TransferAck, TransferProposal
from domain.labels import FrameStatus, TransferState, TransferTiming
from domain.manifest import banquet_tables, cases, placements


def _seed(conn):
    conn.execute(banquet_tables.insert(), [
        {'code': 'MH-A08', 'hall': '玉兰厅', 'party': '甄林婚宴', 'seats': 10,
         'course': '冷盘', 'runner': '何师傅'},
        {'code': 'MH-A10', 'hall': '玉兰厅', 'party': '甄林婚宴', 'seats': 8,
         'course': '席间加盘', 'runner': '吴师傅'},
    ])
    conn.execute(cases.insert(), [
        {'code': 'CASE-R08', 'dish': '金边盖盘', 'capacity': 12, 'lid_tag': 'LID-R08',
         'state': 'at_table'},
        {'code': 'CASE-R10', 'dish': '金边盖盘', 'capacity': 12, 'lid_tag': 'LID-R10',
         'state': 'at_table'},
        {'code': 'CASE-C01', 'dish': '甜羹碗', 'capacity': 8, 'lid_tag': 'LID-C01',
         'state': 'at_table'},
    ])
    conn.execute(placements.insert(), [
        {'code': 'P-A08', 'table_code': 'MH-A08', 'case_code': 'CASE-R08',
         'outbound_count': 12, 'counted_by': 'seed'},
        {'code': 'P-A10', 'table_code': 'MH-A10', 'case_code': 'CASE-R10',
         'outbound_count': 12, 'counted_by': 'seed'},
        {'code': 'P-C01', 'table_code': 'MH-A10', 'case_code': 'CASE-C01',
         'outbound_count': 8, 'counted_by': 'seed'},
    ])


@pytest.fixture(autouse=True)
def seeded(db):
    with transaction() as conn:
        _seed(conn)


def _proposal(code, frm, to, qty, timing, idem):
    return TransferProposal(code=code, idem_key=idem, from_placement=frm, to_placement=to,
                            quantity=qty, timing=timing)


def _count_form(placement, table, returned):
    return CountFrame(placement_code=placement, table_count=table, return_count=returned,
                      covered_ratio=.2, blur_share=.2, edge_overlap=.2, handoff_gap=.2)


def _sign(user, token):
    return counting.certify(Signature(token=token), user)


def test_reject_different_dish(db, operator):
    with pytest.raises(Exception) as exc:
        transferring.propose(_proposal('TR-0001', 'P-A08', 'P-C01', 2,
                                       TransferTiming.BEFORE_TABLE, 'idem-1'), operator)
    assert '同款' in str(exc.value.detail)


def test_double_ack_posts_once_and_is_idempotent(db, operator):
    transferring.propose(_proposal('TR-0002', 'P-A08', 'P-A10', 3,
                                   TransferTiming.BEFORE_TABLE, 'idem-2'), operator)
    ack = TransferAck(code='TR-0002', idem_key='ack-0002', placement='P-A08')
    first = transferring.acknowledge(ack, operator)
    assert first['state'] == TransferState.PENDING and first['from_ack_by']
    # 调出方重复认账：幂等回放，不重复处理
    again = transferring.acknowledge(ack, operator)
    assert again['state'] == TransferState.PENDING
    posted = transferring.acknowledge(
        TransferAck(code='TR-0002', idem_key='ack-0003', placement='P-A10'), operator)
    assert posted['state'] == TransferState.POSTED
    # 整笔已入账后再认账：回放终态，不重复扣盘
    replay = transferring.acknowledge(ack, operator)
    assert replay['state'] == TransferState.POSTED
    with transaction() as conn:
        assert conn.execute(select(transfers).where(transfers.c.code == 'TR-0002')) \
            .mappings().one()['quantity'] == 3


def test_proposal_retry_same_idem_returns_same_voucher(db, operator):
    form = _proposal('TR-0003', 'P-A08', 'P-A10', 2, TransferTiming.AFTER_TABLE, 'idem-3')
    first = transferring.propose(form, operator)
    second = transferring.propose(form, operator)
    assert first['code'] == second['code']
    with transaction() as conn:
        assert len(all_transfer(conn)) == 1


def all_transfer(conn):
    return [dict(r) for r in conn.execute(select(transfers)).mappings()]


def test_signed_count_first_rejects_whole_transfer(db, operator):
    # A08 先签入清点票
    queued = counting.probe(_count_form('P-A08', 12, 12), operator)
    signed = _sign(operator, queued['token'])
    assert signed['status'] == FrameStatus.SIGNED
    # 再发席间前调盘，双方认账时整笔退回
    transferring.propose(_proposal('TR-0004', 'P-A08', 'P-A10', 2,
                                   TransferTiming.BEFORE_TABLE, 'idem-4'), operator)
    transferring.acknowledge(TransferAck(code='TR-0004', idem_key='ack-0004a', placement='P-A08'), operator)
    outcome = transferring.acknowledge(
        TransferAck(code='TR-0004', idem_key='ack-0005a', placement='P-A10'), operator)
    assert outcome['state'] == TransferState.REJECTED
    assert '先签' in outcome['reject_reason']


def test_transfer_first_blocks_old_draft_tickets(db, operator):
    # 先复核出草票但不签
    queued = counting.probe(_count_form('P-A08', 12, 11), operator)
    # 调盘先入账
    transferring.propose(_proposal('TR-0005', 'P-A08', 'P-A10', 3,
                                   TransferTiming.BEFORE_TABLE, 'idem-5'), operator)
    transferring.acknowledge(TransferAck(code='TR-0005', idem_key='ack-0006b', placement='P-A08'), operator)
    transferring.acknowledge(TransferAck(code='TR-0005', idem_key='ack-0007b', placement='P-A10'), operator)
    # 旧草票已被阻断，签不了
    with pytest.raises(Exception) as exc:
        _sign(operator, queued['token'])
    assert '旧票签不了' in str(exc.value.detail)
    with transaction() as conn:
        frame = conn.execute(select(counts).where(counts.c.compute_token == queued['token'])) \
            .mappings().one()
        assert frame['status'] == FrameStatus.BLOCKED


def test_restored_counts_compute_segment_missing(db, operator):
    # A08 匀 3 盘给 A10（席间前），双方认账入账
    transferring.propose(_proposal('TR-0006', 'P-A08', 'P-A10', 3,
                                   TransferTiming.BEFORE_TABLE, 'idem-6'), operator)
    transferring.acknowledge(TransferAck(code='TR-0006', idem_key='ack-0008c', placement='P-A08'), operator)
    transferring.acknowledge(TransferAck(code='TR-0006', idem_key='ack-0009c', placement='P-A10'), operator)
    # 调入箱 A10：实点 11/10，净调入 +3 → 还原 8/7，出箱 12，缺 5
    q_in = counting.probe(_count_form('P-A10', 11, 10), operator)
    frame_in = _sign(operator, q_in['token'])
    assert frame_in['net_in_before_table'] == 3
    assert frame_in['restored_table'] == 8 and frame_in['restored_return'] == 7
    assert frame_in['missing'] == 5
    assert frame_in['table_missing'] == 4 and frame_in['return_missing'] == 1
    # 调出箱 A08：实点 9/8，净调入 -3 → 还原 12/11，缺 1
    q_out = counting.probe(_count_form('P-A08', 9, 8), operator)
    frame_out = _sign(operator, q_out['token'])
    assert frame_out['restored_table'] == 12 and frame_out['restored_return'] == 11
    assert frame_out['missing'] == 1


def test_after_table_transfer_only_touches_return_ticket(db, operator):
    transferring.propose(_proposal('TR-0007', 'P-A08', 'P-A10', 2,
                                   TransferTiming.AFTER_TABLE, 'idem-7'), operator)
    transferring.acknowledge(TransferAck(code='TR-0007', idem_key='ack-0010d', placement='P-A08'), operator)
    transferring.acknowledge(TransferAck(code='TR-0007', idem_key='ack-0011d', placement='P-A10'), operator)
    q_in = counting.probe(_count_form('P-A10', 12, 12), operator)
    frame = _sign(operator, q_in['token'])
    # 席间前净调入为 0，回收前净调入为 2
    assert frame['net_in_before_table'] == 0
    assert frame['net_in_before_return'] == 2
    assert frame['restored_table'] == 12 and frame['restored_return'] == 10
    assert frame['table_missing'] == 0 and frame['return_missing'] == 2


def test_non_monotonic_restored_blocks_certify(db, operator):
    # 调入 3 后却录入比还原口径还低且违反逐段不增的实点
    transferring.propose(_proposal('TR-0008', 'P-A08', 'P-A10', 3,
                                   TransferTiming.BEFORE_TABLE, 'idem-8'), operator)
    transferring.acknowledge(TransferAck(code='TR-0008', idem_key='ack-0012e', placement='P-A08'), operator)
    transferring.acknowledge(TransferAck(code='TR-0008', idem_key='ack-0013e', placement='P-A10'), operator)
    # 实点 2/2、净调入 +3 → 还原 -1/-1，还原数逐段不增（含非负）失败，签入被拦
    q = counting.probe(_count_form('P-A10', 2, 2), operator)
    with pytest.raises(Exception) as exc:
        _sign(operator, q['token'])
    assert '逐段不增' in str(exc.value.detail)
