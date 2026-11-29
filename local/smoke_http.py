import json
import urllib.request

BASE = 'http://127.0.0.1:19316'


def call(method, path, body=None, token=None, expect=200):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={'Content-Type': 'application/json'})
    if token:
        req.add_header('Authorization', 'Bearer ' + token)
    try:
        with urllib.request.urlopen(req) as resp:
            payload = json.loads(resp.read())
            assert resp.status == expect, (path, resp.status, payload)
            return payload
    except urllib.error.HTTPError as exc:
        payload = json.loads(exc.read())
        assert exc.code == expect, (path, exc.code, payload)
        return payload


def login(role):
    return call('POST', '/auth/login',
                {'email': f'{role}@demo.test', 'password': 'DemoC0de!2026'})['token']


op = login('operator')
print('login ok')

# 两箱同款金边盖盘签收上台（A10 八席，出借下限为 min(容量,席数)=8）
for code, table, case, outbound in [('P-A08', 'MH-A08', 'CASE-R08', 12),
                                    ('P-A10', 'MH-A10', 'CASE-R09', 10)]:
    r = call('POST', '/room/placement',
             {'code': code, 'case_code': case, 'table_code': table,
              'lid_tag': 'LID-' + case[-3:], 'outbound_count': outbound}, op, 201)
    assert r['state'] == 'at_table', r
print('placements ok')

# 席间前 A08 匀 3 盘给 A10
tr = call('POST', '/transfers',
          {'code': 'TR-E2E-01', 'idem_key': 'e2e-transfer-01', 'from_placement': 'P-A08',
           'to_placement': 'P-A10', 'quantity': 3, 'timing': 'before_table'}, op, 201)
assert tr['state'] == 'pending'
# 幂等重试：同一 idem_key 不重复建单
tr_retry = call('POST', '/transfers',
                {'code': 'TR-E2E-01', 'idem_key': 'e2e-transfer-01', 'from_placement': 'P-A08',
                 'to_placement': 'P-A10', 'quantity': 3, 'timing': 'before_table'}, op, 201)
assert tr_retry['code'] == 'TR-E2E-01'
call('POST', '/transfers/ack',
     {'code': 'TR-E2E-01', 'idem_key': 'e2e-ack-01', 'placement': 'P-A08'}, op)
posted = call('POST', '/transfers/ack',
              {'code': 'TR-E2E-01', 'idem_key': 'e2e-ack-02', 'placement': 'P-A10'}, op)
assert posted['state'] == 'posted', posted
# 认账重试不重复扣盘
replay = call('POST', '/transfers/ack',
              {'code': 'TR-E2E-01', 'idem_key': 'e2e-ack-02', 'placement': 'P-A10'}, op)
assert replay['state'] == 'posted'
print('transfer posted + idempotent ok')

# 调入箱 A10：实点 11/10，净调入 +3 → 还原 8/7，出箱 10 → 缺 3
queued = call('POST', '/counts/review',
              {'placement_code': 'P-A10', 'table_count': 11, 'return_count': 10,
               'covered_ratio': .2, 'blur_share': .2, 'edge_overlap': .2,
               'handoff_gap': .2}, op, 202)
assert queued['status'] == 'ready', queued  # 进程内同步计算
ready = call('GET', '/compute/' + queued['token'], token=op)
assert ready['status'] == 'ready'
signed = call('POST', '/counts/sign', {'token': queued['token']}, op, 201)
assert signed['status'] == 'signed'
assert (signed['net_in_before_table'], signed['restored_table'],
        signed['restored_return'], signed['missing']) == (3, 8, 7, 3), signed
assert signed['table_missing'] == 2 and signed['return_missing'] == 1
# 重复签入被拒
again = call('POST', '/counts/sign', {'token': queued['token']}, op, 409)
print('count sign + restored + no double sign ok:', again['detail'])

# 已签票后的新调盘：先签先赢，整笔退回
call('POST', '/transfers',
     {'code': 'TR-E2E-02', 'idem_key': 'e2e-transfer-02', 'from_placement': 'P-A08',
      'to_placement': 'P-A10', 'quantity': 1, 'timing': 'after_table'}, op, 201)
call('POST', '/transfers/ack',
     {'code': 'TR-E2E-02', 'idem_key': 'e2e-ack-03', 'placement': 'P-A08'}, op)
out = call('POST', '/transfers/ack',
           {'code': 'TR-E2E-02', 'idem_key': 'e2e-ack-04', 'placement': 'P-A10'}, op)
assert out['state'] == 'rejected' and '先签' in out['reject_reason'], out
print('signed-first whole-transfer reject ok')

# 调盘先入账阻断旧草票：给 A08 出草票，再让另一笔调盘入账（A08 还没签票）
q2 = call('POST', '/counts/review',
          {'placement_code': 'P-A08', 'table_count': 9, 'return_count': 8,
           'covered_ratio': .2, 'blur_share': .2, 'edge_overlap': .2,
           'handoff_gap': .2}, op, 202)
# 先把甜羹碗 C01 签收上台，再验证不同款不能互匀
call('POST', '/room/placement',
     {'code': 'P-C01', 'case_code': 'CASE-C01', 'table_code': 'MH-C01',
      'lid_tag': 'LID-C01', 'outbound_count': 8}, op, 201)
bad = call('POST', '/transfers',
           {'code': 'TR-E2E-03', 'idem_key': 'e2e-transfer-03', 'from_placement': 'P-A08',
            'to_placement': 'P-C01', 'quantity': 1, 'timing': 'before_table'}, op, 409)
assert '同款' in bad['detail']
# 同箱重复核顶旧草票
q3 = call('POST', '/counts/review',
          {'placement_code': 'P-A08', 'table_count': 9, 'return_count': 7,
           'covered_ratio': .2, 'blur_share': .2, 'edge_overlap': .2,
           'handoff_gap': .2}, op, 202)
blocked = call('POST', '/counts/sign', {'token': q2['token']}, op, 409)
assert '旧票签不了' in blocked['detail'], blocked
signed2 = call('POST', '/counts/sign', {'token': q3['token']}, op, 201)
# A08 净调入 -3：实点 9/7 → 还原 12/10，缺 2
assert (signed2['restored_table'], signed2['restored_return'], signed2['missing']) == (12, 10, 2), signed2
print('draft blocked + re-review + outbound restore ok')

# 清点页只回已签票，并排实点/还原数
ledger = call('GET', '/counts', token=op)
assert {f['code'] for f in ledger} == {signed['code'], signed2['code']}
assert all('restored_table' in f and 'table_count' in f for f in ledger)
drafts = call('GET', '/counts/drafts', token=op)
assert any(f['status'] == 'blocked' for f in drafts)
moves = call('GET', '/transfers', token=op)
assert {m['state'] for m in moves} >= {'posted', 'rejected'}
print('readback ledgers ok')

# 权限：只读访客不能写
viewer = login('viewer')
denied = call('POST', '/transfers',
              {'code': 'TR-E2E-04', 'idem_key': 'e2e-transfer-04', 'from_placement': 'P-A08',
               'to_placement': 'P-A10', 'quantity': 1, 'timing': 'before_table'}, viewer, 403)
print('viewer write denied ok:', denied['detail'])
print('\nALL HTTP SMOKE CHECKS PASSED')
