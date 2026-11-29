from sqlalchemy import CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table
from core.db import metadata

counts = Table(
    'count_frames',metadata,
    Column('code',String(22),primary_key=True),
    Column('placement_code',String(22),ForeignKey('table_case_placements.code'),nullable=False),
    Column('table_count',Integer,nullable=False),
    Column('return_count',Integer,nullable=False),
    Column('covered_ratio',Float,nullable=False),
    Column('blur_share',Float,nullable=False),
    Column('edge_overlap',Float,nullable=False),
    Column('handoff_gap',Float,nullable=False),
    Column('model_segment',String(18),nullable=False),
    Column('votes',JSON,nullable=False),
    Column('missing',Integer,nullable=False),
    Column('compute_token',String(32),nullable=False,unique=True),
    Column('signed_by',String(80)),
    # 调盘先入账后旧票签不了；同箱重新复核会把先前草票顶为 blocked
    Column('status',String(8),nullable=False,default='draft'),
    # 还原数 = 实点扣掉此前净调入；净调入为负表示净调出
    Column('net_in_before_table',Integer),
    Column('net_in_before_return',Integer),
    Column('restored_table',Integer),
    Column('restored_return',Integer),
    Column('table_missing',Integer),
    Column('return_missing',Integer),
    Column('monotonic_ok',Integer),
    CheckConstraint('table_count >= 0 AND return_count >= 0 AND missing >= 0'),
    CheckConstraint("status IN ('draft','signed','blocked')"),
    CheckConstraint('monotonic_ok IS NULL OR monotonic_ok IN (0,1)'),
)

issues = Table(
    'custody_discrepancies',metadata,
    Column('code',String(26),primary_key=True),
    Column('case_code',String(22),ForeignKey('lidded_cases.code'),nullable=False),
    Column('placement_code',String(22),ForeignKey('table_case_placements.code'),nullable=False),
    Column('frame_code',String(22),ForeignKey('count_frames.code'),unique=True),
    Column('conflicting_table',String(22),ForeignKey('banquet_tables.code')),
    Column('category',String(16),nullable=False),
    Column('state',String(16),nullable=False,default='open'),
    Column('responsible_segment',String(18)),
    Column('responsible_name',String(48)),
    Column('released_count',Integer),
    Column('resolved_by',String(80)),
    CheckConstraint("category IN ('label_conflict','count_loss')"),
    CheckConstraint("state IN ('open','assigned','resolved')"),
    CheckConstraint("(frame_code IS NULL AND conflicting_table IS NOT NULL) OR "
                    "(frame_code IS NOT NULL AND conflicting_table IS NULL)"),
)

# 席间匀盘：同场同款两箱之间的调盘凭证，双方认账才入账
transfers = Table(
    'tray_transfers',metadata,
    Column('code',String(22),primary_key=True),
    Column('idem_key',String(60),nullable=False,unique=True),
    Column('from_placement',String(22),ForeignKey('table_case_placements.code'),nullable=False),
    Column('to_placement',String(22),ForeignKey('table_case_placements.code'),nullable=False),
    Column('dish',String(52),nullable=False),
    Column('quantity',Integer,nullable=False),
    Column('timing',String(14),nullable=False),
    Column('state',String(10),nullable=False,default='pending'),
    Column('from_ack_by',String(80)),
    Column('to_ack_by',String(80)),
    Column('from_ack_idem',String(60)),
    Column('to_ack_idem',String(60)),
    Column('posted_by',String(80)),
    Column('reject_reason',String(120)),
    Column('created_at',String(40),nullable=False),
    Column('posted_at',String(40)),
    CheckConstraint('quantity > 0'),
    CheckConstraint("timing IN ('before_table','after_table')"),
    CheckConstraint("state IN ('pending','posted','rejected')"),
    CheckConstraint('from_placement <> to_placement'),
)
