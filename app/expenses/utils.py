from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.expenses.models import Expense, ExpenseShare
from app.groups.models import GroupMember



def _compute_net_balances(db: Session, group_id: int) -> dict[int, Decimal]:
    """
    Returns {user_id: net_balance} for every member in the group.
    Positive  → group owes them money  (they paid more than their share)
    Negative  → they owe the group     (they owe more than they paid)
    """
    # all member IDs in the group
    member_ids = [
        row.user_id
        for row in db.query(GroupMember.user_id)
        .filter(GroupMember.group_id == group_id)
        .all()
    ]
    
    
    active_expenses = (
        Expense.group_id == group_id,
        Expense.is_deleted == False
    )
    

    # total paid per user (credit side)
    paid_map = {
        row.paid_by: Decimal(str(row.paid))
        for row in db.query(
            Expense.paid_by,
            func.sum(Expense.amount).label("paid")
        )
        .filter(*active_expenses)
        .group_by(Expense.paid_by)
        .all()
    }

    # total share owed per user (debit side)
    owed_map = {
        row.user_id: Decimal(str(row.owed))
        for row in db.query(
            ExpenseShare.user_id,
            func.sum(ExpenseShare.amount).label("owed")
        )
        .join(Expense, Expense.id == ExpenseShare.expense_id)
        .filter(*active_expenses)
        .group_by(ExpenseShare.user_id)
        .all()
    }

    return {
        uid: (
            paid_map.get(uid, Decimal("0")) - owed_map.get(uid, Decimal("0"))
        ).quantize(Decimal("0.01"), ROUND_HALF_UP)
        for uid in member_ids
    }