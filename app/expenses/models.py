from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    Float,
    Numeric,
    String,
    ForeignKey,
    DateTime
)

from sqlalchemy.sql import func

from app.core.database import Base
from enum import Enum
from sqlalchemy import Enum as SqlEnum



class SplitType(str, Enum):
    equal = "equal"
    exact = "exact"



class Expense(Base):

    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True)

    group_id = Column(
        Integer,
        ForeignKey("groups.id")
    )

    paid_by = Column(
        Integer,
        ForeignKey("users.id")
    )

    amount = Column(Float, nullable=False)

    description = Column(String)

    split_type = Column(
        SqlEnum(SplitType),
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    
    is_deleted  = Column(Boolean, nullable=False, default=False,server_default="0")   
    deleted_at  = Column(DateTime(timezone=True), nullable=True)
    
    
    

class ExpenseShare(Base):

    __tablename__ = "expense_shares"

    id = Column(Integer, primary_key=True)

    expense_id = Column(
        Integer,
        ForeignKey("expenses.id")
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id")
    )

    amount     = Column(Numeric(10, 2), nullable=False)
