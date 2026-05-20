from pydantic import BaseModel
from typing import List, Optional

from app.expenses.models import SplitType


class ExactShareSchema(BaseModel):
    user_id: int
    amount: float


class CreateExpenseSchema(BaseModel):

    paid_by: int

    amount: float

    description: Optional[str] = None

    split_between: Optional[List[int]] = None

    split_type: SplitType

    shares: Optional[List[ExactShareSchema]] = None