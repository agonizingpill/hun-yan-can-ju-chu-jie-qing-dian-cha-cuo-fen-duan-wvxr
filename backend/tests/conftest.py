import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# 每个测试用独立 SQLite 文件 + 进程内计算，不依赖 Postgres / Redis
_DB_PATH = Path('/tmp/banquet-test.db')
if _DB_PATH.exists():
    _DB_PATH.unlink()
os.environ['DATABASE_URL'] = f'sqlite:///{_DB_PATH}'
os.environ['REDIS_URL'] = ''
os.environ['BROKER_INPROC'] = 'true'
os.environ['JWT_SECRET'] = 'test-secret'
os.environ['SEED_DEMO'] = 'false'


@pytest.fixture()
def db():
    from core.db import engine, metadata
    metadata.drop_all(engine)
    metadata.create_all(engine)
    yield engine
    metadata.drop_all(engine)


@pytest.fixture()
def operator():
    return {'sub': 'operator@demo.test', 'role': 'operator'}


@pytest.fixture()
def reviewer():
    return {'sub': 'reviewer@demo.test', 'role': 'reviewer'}
