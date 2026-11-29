import os

DATABASE_URL = os.environ['DATABASE_URL']
REDIS_URL = os.getenv('REDIS_URL', '')
JWT_SECRET = os.environ['JWT_SECRET']
SEED_DEMO = os.getenv('SEED_DEMO', 'false').lower() == 'true'
# 本地/测试环境没有 Redis 时启用进程内同步计算，接口契约保持不变。
BROKER_INPROC = os.getenv('BROKER_INPROC', 'false').lower() == 'true' or not REDIS_URL
