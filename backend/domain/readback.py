from fastapi import HTTPException
from sqlalchemy import select

from core.db import transaction
from domain.evidence_tables import counts, issues, transfers
from domain.labels import FrameStatus, IssueState
from domain.manifest import banquet_tables, cases, placements


def one(conn, table, code, lock=False):
    statement = select(table).where(table.c.code == code)
    row = conn.execute(statement.with_for_update() if lock else statement).mappings().first()
    if row is None:
        raise HTTPException(404, f'编号 {code} 不存在')
    return dict(row)


def all_rows(conn, table, *filters):
    query = select(table).where(*filters).order_by(table.c.code.desc()).limit(100)
    return [dict(row) for row in conn.execute(query).mappings()]


def placement_for(conn, case_code):
    rows = all_rows(conn, placements, placements.c.case_code == case_code)
    return rows[0] if rows else None


def has_lock(conn, case_code):
    return bool(all_rows(conn, issues, issues.c.case_code == case_code, issues.c.state != IssueState.RESOLVED))


def _frame_view(conn, frame):
    placement = one(conn, placements, frame['placement_code'])
    case = one(conn, cases, placement['case_code'])
    return {**frame, 'table_code': placement['table_code'], 'case_code': case['code'],
            'dish': case['dish'], 'outbound_count': placement['outbound_count']}


def layout():
    with transaction() as conn:
        return {'tables': all_rows(conn, banquet_tables), 'cases': all_rows(conn, cases),
                'placements': all_rows(conn, placements)}


def frames():
    with transaction() as conn:
        rows = all_rows(conn, counts)
        return [_frame_view(conn, frame) for frame in rows]


def frame_ledger():
    """清点页：并排看实点与还原数，只返回已签入的有效票。"""
    with transaction() as conn:
        rows = all_rows(conn, counts, counts.c.status == FrameStatus.SIGNED)
        return [_frame_view(conn, frame) for frame in rows]


def transfer_ledger():
    with transaction() as conn:
        rows = all_rows(conn, transfers)
        out = []
        for row in rows:
            source = one(conn, placements, row['from_placement'])
            target = one(conn, placements, row['to_placement'])
            out.append({**row,
                        'from_table': one(conn, banquet_tables, source['table_code'])['code'],
                        'to_table': one(conn, banquet_tables, target['table_code'])['code'],
                        'from_case': one(conn, cases, source['case_code'])['code'],
                        'to_case': one(conn, cases, target['case_code'])['code']})
        return out


def exceptions():
    with transaction() as conn:
        return all_rows(conn, issues)
