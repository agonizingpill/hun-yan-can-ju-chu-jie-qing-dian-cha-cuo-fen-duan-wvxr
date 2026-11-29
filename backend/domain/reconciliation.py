"""调盘还原与分段票核算。

口径（对应业务约定）：
- 席间实点扣掉“席间点数前”的净调入，得到席间还原数。
- 回收实点扣掉“此前全部净调入”（席间前 + 席间后回收前），得到回收还原数。
- 还原数逐段不增（出箱 >= 席间还原 >= 回收还原 >= 0）才拿来算分段票和缺件。
"""

from domain.labels import TransferTiming


def net_inbound(rows, placement, timing=None):
    """某箱在指定时点前的净调入件数；净调出为负。

    rows 为已入账（posted）调盘记录，每行含 from_placement/to_placement/quantity/timing。
    timing=None 统计全部调盘；否则只统计不晚于该时点的调盘。
    """
    total = 0
    for row in rows:
        if timing is not None and row['timing'] not in _UP_TO[timing]:
            continue
        if row['to_placement'] == placement:
            total += row['quantity']
        elif row['from_placement'] == placement:
            total -= row['quantity']
    return total


_UP_TO = {
    TransferTiming.BEFORE_TABLE: (TransferTiming.BEFORE_TABLE,),
    TransferTiming.AFTER_TABLE: (TransferTiming.BEFORE_TABLE, TransferTiming.AFTER_TABLE),
}


def restored_counts(outbound, table_count, return_count, net_before_table, net_before_return):
    """把两档净调入从实点中扣掉，还原成“视同没有调盘”的逐段读数。"""
    restored_table = table_count - net_before_table
    restored_return = return_count - net_before_return
    monotonic_ok = outbound >= restored_table >= restored_return >= 0
    return {
        'restored_table': restored_table,
        'restored_return': restored_return,
        'monotonic_ok': monotonic_ok,
    }


def segment_tickets(outbound, restored_table, restored_return, monotonic_ok):
    """逐段不增时给出三段票（每段少掉的件数），否则不给票。"""
    if not monotonic_ok:
        return None
    return {
        'outbound_missing': 0,
        'table_missing': outbound - restored_table,
        'return_missing': restored_table - restored_return,
        'total_missing': outbound - restored_return,
    }
