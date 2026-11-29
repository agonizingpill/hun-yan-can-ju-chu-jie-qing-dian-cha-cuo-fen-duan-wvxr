import json
from uuid import uuid4

from fastapi import HTTPException

from core.config import BROKER_INPROC, REDIS_URL
from domain.learning import calculate

QUEUE = 'compute_requests'

if BROKER_INPROC:
    class _InprocBroker:
        def __init__(self):
            self.store = {}

        def set(self, key, value, ex=None):
            self.store[key] = value

        def get(self, key):
            return self.store.get(key)

        def ping(self):
            return True

    broker = _InprocBroker()
else:
    from redis import Redis

    broker = Redis.from_url(REDIS_URL, decode_responses=True)


def submit(user, payload):
    token = uuid4().hex
    if BROKER_INPROC:
        try:
            result = calculate(payload)
            record = {'status': 'ready', 'input': payload, 'result': result}
        except ValueError as exc:
            record = {'status': 'rejected', 'input': payload, 'detail': str(exc)}
        broker.set(f'compute:{token}', json.dumps({'owner': user['sub'], **record}, allow_nan=False), ex=86400)
        return {'token': token, 'status': record['status']}
    item = {'token': token, 'owner': user['sub'], 'input': payload}
    with broker.pipeline() as pipe:
        pipe.set(f'compute:{token}', json.dumps({'owner': user['sub'], 'status': 'queued'}), ex=86400)
        pipe.rpush(QUEUE, json.dumps(item))
        pipe.execute()
    return {'token': token, 'status': 'queued'}


def view(user, token):
    raw = broker.get(f'compute:{token}')
    if raw is None:
        raise HTTPException(404, detail='计算任务不存在或已过期')
    record = json.loads(raw)
    if record['owner'] != user['sub'] and user['role'] != 'reviewer':
        raise HTTPException(403, detail='仅提交人和复核员可查看计算')
    return {k: v for k, v in record.items() if k != 'owner'}


def result(user, token):
    data = view(user, token)
    if data['status'] != 'ready':
        raise HTTPException(409, detail='等待计算完成后再提交')
    return data
