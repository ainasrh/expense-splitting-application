from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.schemas import LoginSchema, RegisterSchema, TokenResponse, UserResponse
from app.auth.utils import create_access_token, hash_password, verify_password
from app.core.depends import get_db




router = APIRouter(prefix="/auth",tags=["Auth"])


@router.post("/register")
def RegisterView(
    payload:RegisterSchema,
    db: Session = Depends(get_db)
):
    existing_user = db.query(User).filter(
        User.email == payload.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already exists"
        )
    
    new_user = User(
        email=payload.email,
        password=hash_password(payload.password)
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return {
        "message": "User registered successfully"
    }
    

@router.post("/login",response_model=TokenResponse)
def LoginView(payload: LoginSchema,db: Session = Depends(get_db)):
    
    user = db.query(User).filter(
        User.email==payload.email
    ).first()
    
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )
    
    if not verify_password(
        payload.password,
        user.password
    ):
         raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )

    token = create_access_token(
        data={"email": user.email}
    )
    
    return {
        "access_token": token,
        "token_type": "bearer"
    }
    
    
@router.get(
    "/users",
    response_model=list[UserResponse]
)
def all_users(
    db: Session = Depends(get_db)
):

    users = db.query(User).all()

    return users