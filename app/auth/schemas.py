from pydantic import BaseModel, ConfigDict, EmailStr


class RegisterSchema(BaseModel):
    email: EmailStr
    password: str


class LoginSchema(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str

class UserResponse(BaseModel):

    id: int
    email: str

    model_config = ConfigDict(from_attributes=True)