from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)
from sqlalchemy import func

from sqlalchemy.orm import Session

from app.core.database import SessionLocal

from app.auth.dependencies import (
    get_current_user
)

from app.auth.models import User

from app.core.depends import get_db
from app.expenses.utils import _compute_net_balances
from app.groups.models import (
    GroupMember
)

from app.expenses.models import (
    Expense,
    ExpenseShare,
    SplitType
)

from datetime import datetime, timezone

from app.expenses.schemas import (
    CreateExpenseSchema
)
from decimal import Decimal, ROUND_HALF_UP

from app.services import _require_expense, _require_member

router = APIRouter(
    prefix="/groups",
    tags=["Expenses"]
)



@router.post("/{group_id}/expenses", status_code=201)
def create_expense(
    group_id: int,
    payload: CreateExpenseSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    
    if payload.amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")

    #  caller must be a group member 
    _require_member(db, group_id, current_user.id)

    #  paid_by must be a group member 
    if payload.paid_by == current_user.id:
        pass 
    elif not db.query(GroupMember).filter(          
        GroupMember.group_id == group_id,
        GroupMember.user_id == payload.paid_by
    ).first():
        raise HTTPException(status_code=422, detail="paid_by user is not a group member")

    #  gather split user IDs 
    if payload.split_type == SplitType.equal:
        if not payload.split_between:
            raise HTTPException(status_code=422, detail="split_between required for equal split")
        split_user_ids = payload.split_between

    elif payload.split_type == SplitType.exact:
        if not payload.shares:
            raise HTTPException(status_code=422, detail="shares required for exact split")  
        split_user_ids = [s.user_id for s in payload.shares]

    else:
        
        raise HTTPException(status_code=422, detail="Invalid split_type")

    #  no duplicate user IDs 
    if len(split_user_ids) != len(set(split_user_ids)):
        raise HTTPException(status_code=422, detail="Duplicate user IDs in split")  

    # all split users must be group members 
    member_ids = {
        row.user_id
        for row in db.query(GroupMember.user_id).filter(
            GroupMember.group_id == group_id,
            GroupMember.user_id.in_(split_user_ids)
        ).all()
    }
    non_members = set(split_user_ids) - member_ids
    if non_members:
        raise HTTPException(
            status_code=422,                                       
            detail=f"Users not in group: {sorted(non_members)}"
        )

    #  exact: shares must sum to total 
    if payload.split_type == SplitType.exact:
        total = sum(Decimal(str(s.amount)) for s in payload.shares)
        expected = Decimal(str(payload.amount))
        if total.quantize(Decimal("0.01"), ROUND_HALF_UP) != \
           expected.quantize(Decimal("0.01"), ROUND_HALF_UP):
            raise HTTPException(status_code=422, detail="Shares do not sum to expense amount")  

    # write expense 
    expense = Expense(
        group_id=group_id,
        paid_by=payload.paid_by,
        amount=payload.amount,
        description=payload.description,
        split_type=payload.split_type
    )
    db.add(expense)
    db.flush()

    # build shares 
    
    # to ensure total shares exactly match expense amount
    if payload.split_type == SplitType.equal:
        total_dec = Decimal(str(payload.amount))
        n = len(split_user_ids)
        base = (total_dec / n).quantize(Decimal("0.01"), ROUND_HALF_UP)
        remainder = total_dec - base * (n - 1)   
        shares = [
            ExpenseShare(
                expense_id=expense.id,
                user_id=uid,
                amount=float(remainder if i == 0 else base)
            )
            for i, uid in enumerate(split_user_ids)
        ]
    else:
        shares = [
            ExpenseShare(expense_id=expense.id, user_id=s.user_id, amount=s.amount)
            for s in payload.shares
        ]

    db.bulk_save_objects(shares)
    db.commit()
    db.refresh(expense)

    return {"message": "Expense created", "expense_id": expense.id}


# list expense based in groups 

@router.get("/{group_id}/expenses")
def list_expenses(
    group_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_member(db, group_id, current_user.id)
    
    base_filter = (
        Expense.group_id == group_id,
        Expense.is_deleted == False        
    )

    total_data = db.query(func.count(Expense.id)).filter(*base_filter).scalar()

    expenses = (
        db.query(Expense)
        .filter(*base_filter)
        .order_by(Expense.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": total_data,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": e.id,
                "paid_by": e.paid_by,
                "amount": e.amount,
                "description": e.description,
                "split_type": e.split_type,
                "created_at": e.created_at,
            }
            for e in expenses
        ]
    }

@router.get("/{group_id}/expenses/{expense_id}")
def get_expense(
    group_id: int,
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_member(db, group_id, current_user.id)

    expense = _require_expense(db, group_id, expense_id)

    shares = db.query(ExpenseShare).filter(
        ExpenseShare.expense_id == expense_id
    ).all()

    return {
        "id": expense.id,
        "paid_by": expense.paid_by,
        "amount": expense.amount,
        "description": expense.description,
        "split_type": expense.split_type,
        "created_at": expense.created_at,
        "shares": [
            {"user_id": s.user_id, "amount": s.amount}
            for s in shares
        ]
    }


@router.get("/{group_id}/balances")
def get_balances(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_member(db, group_id, current_user.id)

    balances = _compute_net_balances(db, group_id)

    return {
        "group_id": group_id,
        "balances": [
            {
                "user_id": uid,
                "balance": float(amount)
            }
            for uid, amount in balances.items()
        ]
    }


@router.get("/{group_id}/settlements")
def get_settlements(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_member(db, group_id, current_user.id)

    net = _compute_net_balances(db, group_id)

    # separate into who is owed money vs who owes money
    
    # to get money
    creditors = sorted(                          
        [(uid, amt) for uid, amt in net.items() if amt > 0],
        key=lambda x: x[1],
        reverse=True
    )
    # to pay money
    debtors = sorted(                            
        [(uid, -amt) for uid, amt in net.items() if amt < 0],
        key=lambda x: x[1],
        reverse=True
    )

    
    
    transactions = []
    ci, di = 0, 0

    while ci < len(creditors) and di < len(debtors):
        creditor_id, credit = creditors[ci]
        debtor_id,   debt   = debtors[di]

        # settle as much as possible 
        amount = min(credit, debt).quantize(Decimal("0.01"), ROUND_HALF_UP)

        transactions.append({
            "from_user_id": debtor_id,    
            "to_user_id":   creditor_id,  
            "amount":       float(amount)
        })

        # reduce both balances by the settled amount
        creditors[ci] = (creditor_id, credit - amount)
        debtors[di]   = (debtor_id,   debt   - amount)

        #  when that person is fully settled
        if creditors[ci][1] == Decimal("0"):
            ci += 1
        if debtors[di][1] == Decimal("0"):
            di += 1

    return {
        "group_id": group_id,
        "settlements": transactions
    }
    
    

@router.delete("/{group_id}/expenses/{expense_id}", status_code=200)
def delete_expense(
    group_id: int,
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    _require_member(db, group_id, current_user.id)

    expense = _require_expense(db, group_id, expense_id)

    # only the person who logged the expense can delete it
    if expense.paid_by != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the expense creator can delete it"
        )

    # soft delete — flip the flag, record when
    expense.is_deleted = True
    expense.deleted_at = datetime.now(timezone.utc)

    db.commit()

    return {"message": "Expense deleted", "expense_id": expense_id}