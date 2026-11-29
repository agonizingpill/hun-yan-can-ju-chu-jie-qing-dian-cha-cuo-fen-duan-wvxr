from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from domain.labels import Segment, TransferTiming

Code = Annotated[str,StringConstraints(strip_whitespace=True,pattern=r'^[A-Z0-9][A-Z0-9-]{2,21}$')]
Count = Annotated[int,Field(ge=0,le=36)]
Ratio = Annotated[float,Field(ge=0,le=1,allow_inf_nan=False)]
IdemKey = Annotated[str,StringConstraints(strip_whitespace=True,min_length=6,max_length=60)]


class Input(BaseModel):
    model_config=ConfigDict(extra='forbid')


class Place(Input):
    code: Code
    case_code: Code
    table_code: Code
    lid_tag: Code
    outbound_count: Count


class CountFrame(Input):
    placement_code: Code
    table_count: Count
    return_count: Count
    covered_ratio: Ratio
    blur_share: Ratio
    edge_overlap: Ratio
    handoff_gap: Ratio


class Signature(Input):
    token: Annotated[str,StringConstraints(pattern=r'^[0-9a-f]{32}$')]


class Custody(Input):
    segment: Segment
    person: Annotated[str,StringConstraints(strip_whitespace=True,min_length=2,max_length=48)]


class Inspection(Input):
    correctly_labeled_table: Code
    witnessed_tag: Code
    counted: Count


class TransferProposal(Input):
    code: Code
    idem_key: IdemKey
    from_placement: Code
    to_placement: Code
    quantity: Annotated[int,Field(ge=1,le=36)]
    timing: TransferTiming


class TransferAck(Input):
    code: Code
    # 重试时客户端重复提交同一认账请求，靠 idem_key 保证不重复处理
    idem_key: IdemKey
    placement: Code
