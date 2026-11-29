from domain.labels import TransferTiming
from domain.reconciliation import net_inbound, restored_counts, segment_tickets

ROWS = [
    {'from_placement': 'P-A', 'to_placement': 'P-B', 'quantity': 3, 'timing': TransferTiming.BEFORE_TABLE},
    {'from_placement': 'P-B', 'to_placement': 'P-A', 'quantity': 1, 'timing': TransferTiming.AFTER_TABLE},
]


def test_net_inbound_both_directions_and_timing():
    # 席间前：B 净调入 3；A 净调出 3
    assert net_inbound(ROWS, 'P-B', TransferTiming.BEFORE_TABLE) == 3
    assert net_inbound(ROWS, 'P-A', TransferTiming.BEFORE_TABLE) == -3
    # 回收前累计：B = +3 -1 = 2；A = -3 +1 = -2
    assert net_inbound(ROWS, 'P-B', TransferTiming.AFTER_TABLE) == 2
    assert net_inbound(ROWS, 'P-A', TransferTiming.AFTER_TABLE) == -2
    assert net_inbound(ROWS, 'P-B') == 2


def test_restored_deducts_net_inbound():
    # 出箱 12，席间实点 11（含调入 3），回收实点 10（含累计净调入 2）
    r = restored_counts(12, 11, 10, 3, 2)
    assert r['restored_table'] == 8
    assert r['restored_return'] == 8
    assert r['monotonic_ok'] is True
    tickets = segment_tickets(12, r['restored_table'], r['restored_return'], r['monotonic_ok'])
    assert tickets == {'outbound_missing': 0, 'table_missing': 4,
                       'return_missing': 0, 'total_missing': 4}


def test_non_monotonic_restored_rejects_tickets():
    # 还原数回升（10 -> 11），逐段不增被破坏，不给票
    r = restored_counts(12, 13, 13, 3, 2)
    assert r['restored_table'] == 10
    assert r['restored_return'] == 11
    assert r['monotonic_ok'] is False
    assert segment_tickets(12, r['restored_table'], r['restored_return'], False) is None


def test_negative_net_outbound_restores_higher_count():
    # 净调出箱：实点偏低，还原数加回
    r = restored_counts(12, 5, 4, -3, -2)
    assert r['restored_table'] == 8
    assert r['restored_return'] == 6
    tickets = segment_tickets(12, 8, 6, True)
    assert tickets['table_missing'] == 4 and tickets['return_missing'] == 2
    assert tickets['total_missing'] == 6
