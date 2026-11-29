from enum import StrEnum


class TableState(StrEnum):
    ARRANGED = 'arranged'
    CLEARED = 'cleared'


class CaseState(StrEnum):
    STAGED = 'staged'
    AT_TABLE = 'at_table'
    LOCKED = 'locked'
    CLOSED = 'closed'


class Segment(StrEnum):
    OUTBOUND = 'outbound'
    TABLE = 'table'
    COLLECTION = 'collection'
    BALANCED = 'balanced'


class IssueState(StrEnum):
    OPEN = 'open'
    ASSIGNED = 'assigned'
    RESOLVED = 'resolved'


class TransferTiming(StrEnum):
    # 席间点数之前调盘：两箱的席间票与回收票都受影响
    BEFORE_TABLE = 'before_table'
    # 席间点数之后、回收清点之前调盘：只影响两箱的回收票
    AFTER_TABLE = 'after_table'


class TransferState(StrEnum):
    PENDING = 'pending'
    POSTED = 'posted'
    REJECTED = 'rejected'


class FrameStatus(StrEnum):
    # 已提交分段复核、等待签入的草票
    DRAFT = 'draft'
    # 已签入、可用于分段票和缺件入账的有效票
    SIGNED = 'signed'
    # 调盘先入账或被同箱更新草票顶下，旧票不得再签
    BLOCKED = 'blocked'
