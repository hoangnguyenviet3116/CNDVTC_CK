import hashlib
import json
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from models import (
    DisbursementRequest,
    DisbursementVote,
    FamilyMember,
    FamilyPoolTransaction,
)

GENESIS_HASH = "0" * 64


def compute_record_hash(
    block_index: int,
    prev_hash: str,
    actor_name: str,
    tx_type: str,
    amount_vnd: int,
    note: str,
    payment_method: str,
    tx_timestamp: str,
) -> str:
    """Compute canonical SHA-256 hash linking prev_hash -> record_hash."""
    payload = {
        "block_index": int(block_index),
        "prev_hash": str(prev_hash),
        "actor_name": str(actor_name),
        "tx_type": str(tx_type),
        "amount_vnd": int(amount_vnd),
        "note": str(note),
        "payment_method": str(payment_method),
        "tx_timestamp": str(tx_timestamp),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_tx_hash(record_hash: str, block_index: int) -> str:
    seed = f"MEDISAVE_POOL:{block_index}:{record_hash}".encode("utf-8")
    return "0x" + hashlib.sha256(seed).hexdigest()[:40]


def compute_signature_hash(request_code: str, voter_name: str, decision: str, timestamp_iso: str) -> str:
    seed = f"SIG:{request_code}:{voter_name}:{decision}:{timestamp_iso}".encode("utf-8")
    return "0x" + hashlib.sha256(seed).hexdigest()[:32]


def generate_vietqr_payload(actor_name: str, amount_vnd: int, note: str) -> Dict[str, Any]:
    """Generate dynamic VietQR metadata and image URL (VietQR standard quick link + SVG fallback data)."""
    bank_id = "970422"  # MB Bank demo escrow account
    account_no = "888866669999"
    account_name = "QUY MEDISAVE SILVER"
    clean_note = f"MEDISAVE {actor_name} {note}".strip()[:50]
    encoded_info = urllib.parse.quote(clean_note)
    encoded_name = urllib.parse.quote(account_name)
    qr_image_url = (
        f"https://img.vietqr.io/image/{bank_id}-{account_no}-compact2.png"
        f"?amount={int(amount_vnd)}&addInfo={encoded_info}&accountName={encoded_name}"
    )
    qr_text_payload = (
        f"VIETQR|BANK:{bank_id}|ACC:{account_no}|AMT:{int(amount_vnd)}|INFO:{clean_note}"
    )
    return {
        "bank_name": "MB Bank (Tài khoản Quỹ Gia đình Tách bạch)",
        "bank_bin": bank_id,
        "account_no": account_no,
        "account_name": account_name,
        "amount_vnd": int(amount_vnd),
        "transfer_content": clean_note,
        "qr_image_url": qr_image_url,
        "qr_text_payload": qr_text_payload,
    }


def verify_ledger_chain(db: Session) -> Dict[str, Any]:
    """Scan all FamilyPoolTransaction rows in order and verify SHA-256 hash chain integrity."""
    txs: List[FamilyPoolTransaction] = (
        db.query(FamilyPoolTransaction)
        .order_by(FamilyPoolTransaction.block_index.asc())
        .all()
    )
    if not txs:
        return {
            "is_valid": True,
            "total_blocks": 0,
            "broken_blocks": [],
            "message": "Sổ cái chưa có giao dịch.",
        }

    broken_blocks: List[Dict[str, Any]] = []
    expected_prev = GENESIS_HASH

    for expected_idx, tx in enumerate(txs, start=1):
        issues = []
        if tx.block_index != expected_idx:
            issues.append(f"Thứ tự block sai: kỳ vọng {expected_idx}, thực tế {tx.block_index}")
        if tx.prev_hash != expected_prev:
            issues.append("prev_hash không khớp với record_hash của block liền trước")
        recomputed_record = compute_record_hash(
            block_index=tx.block_index,
            prev_hash=tx.prev_hash,
            actor_name=tx.actor_name,
            tx_type=tx.tx_type,
            amount_vnd=tx.amount_vnd,
            note=tx.note,
            payment_method=tx.payment_method,
            tx_timestamp=tx.tx_timestamp,
        )
        if tx.record_hash != recomputed_record:
            issues.append("record_hash bị thay đổi — dữ liệu giao dịch có dấu hiệu chỉnh sửa trái phép")
        recomputed_tx_hash = compute_tx_hash(recomputed_record, tx.block_index)
        if tx.tx_hash != recomputed_tx_hash:
            issues.append("tx_hash không khớp chữ ký block")

        if issues:
            broken_blocks.append(
                {
                    "block_index": tx.block_index,
                    "tx_hash": tx.tx_hash,
                    "issues": issues,
                }
            )
        expected_prev = tx.record_hash

    is_valid = len(broken_blocks) == 0
    return {
        "is_valid": is_valid,
        "total_blocks": len(txs),
        "latest_block_index": txs[-1].block_index,
        "latest_record_hash": txs[-1].record_hash,
        "broken_blocks": broken_blocks,
        "message": (
            f"Chuỗi khối hợp lệ 100% ({len(txs)}/{len(txs)} blocks xác thực SHA-256 thành công)."
            if is_valid
            else f"Cảnh báo: Phát hiện {len(broken_blocks)} block không khớp mã băm SHA-256!"
        ),
    }


def append_pool_transaction(
    db: Session,
    actor_name: str,
    tx_type: str,
    amount_vnd: int,
    note: str,
    payment_method: str = "VietQR",
    tx_timestamp: Optional[str] = None,
) -> FamilyPoolTransaction:
    """Append an immutable chained SHA-256 transaction to FamilyPoolTransaction."""
    last_tx = (
        db.query(FamilyPoolTransaction)
        .order_by(FamilyPoolTransaction.block_index.desc())
        .first()
    )
    next_index = 1 if last_tx is None else last_tx.block_index + 1
    prev_hash = GENESIS_HASH if last_tx is None else last_tx.record_hash
    ts = tx_timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    member = (
        db.query(FamilyMember)
        .filter((FamilyMember.full_name == actor_name) | (FamilyMember.role == actor_name))
        .first()
    )
    canonical_actor = f"{member.role} ({member.full_name})" if member and "(" not in actor_name else actor_name

    record_hash = compute_record_hash(
        block_index=next_index,
        prev_hash=prev_hash,
        actor_name=canonical_actor,
        tx_type=tx_type,
        amount_vnd=int(amount_vnd),
        note=note,
        payment_method=payment_method,
        tx_timestamp=ts,
    )
    tx_hash = compute_tx_hash(record_hash, next_index)

    tx = FamilyPoolTransaction(
        block_index=next_index,
        tx_hash=tx_hash,
        prev_hash=prev_hash,
        record_hash=record_hash,
        member_id=member.id if member else None,
        actor_name=canonical_actor,
        tx_type=tx_type,
        amount_vnd=int(amount_vnd),
        note=note,
        payment_method=payment_method,
        tx_timestamp=ts,
    )
    db.add(tx)
    db.flush()
    return tx


def get_pool_summary_data(db: Session) -> Dict[str, Any]:
    """Compute live pool balance, member contributions/shares, pending disbursements, and chain status."""
    txs: List[FamilyPoolTransaction] = (
        db.query(FamilyPoolTransaction)
        .order_by(FamilyPoolTransaction.block_index.desc())
        .all()
    )
    total_contributed = sum(tx.amount_vnd for tx in txs if tx.tx_type == "CONTRIBUTE")
    total_disbursed = sum(tx.amount_vnd for tx in txs if tx.tx_type == "DISBURSE")
    current_balance = total_contributed - total_disbursed

    contrib_by_actor: Dict[str, int] = {}
    for tx in txs:
        if tx.tx_type == "CONTRIBUTE":
            contrib_by_actor[tx.actor_name] = contrib_by_actor.get(tx.actor_name, 0) + tx.amount_vnd

    member_shares = []
    for actor, amt in sorted(contrib_by_actor.items(), key=lambda x: x[1], reverse=True):
        pct = round((amt / total_contributed * 100.0), 2) if total_contributed > 0 else 0.0
        member_shares.append(
            {
                "actor_name": actor,
                "contributed_vnd": int(amt),
                "share_percent": pct,
            }
        )

    requests: List[DisbursementRequest] = (
        db.query(DisbursementRequest)
        .order_by(DisbursementRequest.id.desc())
        .all()
    )
    serialized_requests = []
    for req in requests:
        votes = (
            db.query(DisbursementVote)
            .filter(DisbursementVote.request_id == req.id)
            .order_by(DisbursementVote.id.asc())
            .all()
        )
        approvals = sum(1 for v in votes if v.decision == "APPROVE")
        rejections = sum(1 for v in votes if v.decision == "REJECT")
        serialized_requests.append(
            {
                "id": req.id,
                "request_code": req.request_code,
                "requester_name": req.requester_name,
                "hospital_name": req.hospital_name,
                "reason": req.reason,
                "amount_vnd": int(req.amount_vnd),
                "required_approvals": req.required_approvals,
                "approvals_count": approvals,
                "rejections_count": rejections,
                "status": req.status,
                "tx_hash": req.tx_hash,
                "created_at": req.created_at.isoformat() if req.created_at else None,
                "disbursed_at": req.disbursed_at.isoformat() if req.disbursed_at else None,
                "votes": [
                    {
                        "voter_name": v.voter_name,
                        "decision": v.decision,
                        "signature_hash": v.signature_hash,
                        "voted_at": v.voted_at.isoformat() if v.voted_at else None,
                    }
                    for v in votes
                ],
            }
        )

    members = db.query(FamilyMember).order_by(FamilyMember.id.asc()).all()
    chain_verification = verify_ledger_chain(db)

    return {
        "current_balance_vnd": int(current_balance),
        "total_contributed_vnd": int(total_contributed),
        "total_disbursed_vnd": int(total_disbursed),
        "transaction_count": len(txs),
        "multisig_threshold": 2,
        "member_shares": member_shares,
        "members": [
            {
                "id": m.id,
                "member_code": m.member_code,
                "full_name": m.full_name,
                "role": m.role,
                "display_name": f"{m.role} ({m.full_name})",
            }
            for m in members
        ],
        "disbursement_requests": serialized_requests,
        "transactions": [
            {
                "id": tx.id,
                "block_index": tx.block_index,
                "tx_hash": tx.tx_hash,
                "prev_hash": tx.prev_hash,
                "record_hash": tx.record_hash,
                "actor_name": tx.actor_name,
                "tx_type": tx.tx_type,
                "amount_vnd": int(tx.amount_vnd),
                "note": tx.note,
                "payment_method": tx.payment_method,
                "tx_timestamp": tx.tx_timestamp,
            }
            for tx in txs
        ],
        "chain_verification": chain_verification,
    }
