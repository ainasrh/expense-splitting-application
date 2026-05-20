from fastapi import FastAPI


from app.core.database import Base,engine
from .auth.routes import router as auth_route
from .groups.routes import router as groups_router
from.expenses.routes import router as expense_router

Base.metadata.create_all(bind=engine)


app =FastAPI()


app.include_router(auth_route)
app.include_router(groups_router)
app.include_router(expense_router)