from fastapi import APIRouter, Depends
from core.auth import actor, allow
from core.roles import REVIEW, WRITE
from domain import counting, disposition, placement, readback, transferring
from domain.forms import (CountFrame, Custody, Inspection, Place, Signature,
                          TransferAck, TransferProposal)

room = APIRouter(prefix='/room')
frame = APIRouter(prefix='/counts')
claims = APIRouter(prefix='/custody')
movement = APIRouter(prefix='/transfers')
routers = (room, frame, claims, movement)


@room.get('')
def floor(user=Depends(actor)):
    return readback.layout()


@room.post('/placement', status_code=201)
def place(form: Place, user=Depends(actor)):
    allow(user, WRITE)
    return placement.put_at_table(form, user)


@room.post('/{code}/clear')
def clear(code: str, user=Depends(actor)):
    allow(user, REVIEW)
    return disposition.clear_table(code, user)


@frame.get('')
def frames(user=Depends(actor)):
    # 清点页并排看实点和还原数：只回已签入的有效票
    return readback.frame_ledger()


@frame.get('/drafts')
def drafts(user=Depends(actor)):
    return readback.frames()


@frame.post('/review', status_code=202)
def propose(form: CountFrame, user=Depends(actor)):
    allow(user, WRITE)
    return counting.probe(form, user)


@frame.post('/sign', status_code=201)
def sign(form: Signature, user=Depends(actor)):
    allow(user, WRITE)
    return counting.certify(form, user)


@claims.get('')
def cases(user=Depends(actor)):
    return readback.exceptions()


@claims.post('/{code}/assign')
def assign(code: str, form: Custody, user=Depends(actor)):
    allow(user, REVIEW)
    return disposition.attribute(code, form, user)


@claims.post('/{code}/resolve')
def resolve(code: str, form: Inspection, user=Depends(actor)):
    allow(user, REVIEW)
    return disposition.resolve(code, form, user)


@movement.get('')
def transfer_ledger(user=Depends(actor)):
    return readback.transfer_ledger()


@movement.post('', status_code=201)
def transfer_propose(form: TransferProposal, user=Depends(actor)):
    allow(user, WRITE)
    return transferring.propose(form, user)


@movement.post('/ack', status_code=200)
def transfer_ack(form: TransferAck, user=Depends(actor)):
    allow(user, WRITE)
    return transferring.acknowledge(form, user)
