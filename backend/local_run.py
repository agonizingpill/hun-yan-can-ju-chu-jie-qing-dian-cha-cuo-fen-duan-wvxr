"""本地无 Docker 时的启动入口：SQLite + 进程内同步计算。

生产仍使用 docker-compose 里的 PostgreSQL + Redis，本文件只覆盖环境变量后导入 app。
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('DATABASE_URL', f'sqlite:///{ROOT / "local" / "banquet.db"}')
os.environ.setdefault('REDIS_URL', '')
os.environ.setdefault('BROKER_INPROC', 'true')
os.environ.setdefault('JWT_SECRET', 'local-demo-secret-banquet-tableware')
os.environ.setdefault('SEED_DEMO', 'true')

import uvicorn  # noqa: E402

from core.app import app  # noqa: E402,F401

if __name__ == '__main__':
    uvicorn.run('local_run:app', host='127.0.0.1', port=19316, reload=False)
