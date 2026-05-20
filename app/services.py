from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.expenses.models import Expense
from app.groups.models import GroupMember


def _require_member(db: Session, group_id: int, user_id: int) -> GroupMember:
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Group not found")
    return membership


def _require_expense(db: Session, group_id: int, expense_id: int) -> Expense:
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.group_id == group_id,
        Expense.is_deleted == False        
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    return expense