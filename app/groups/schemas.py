from pydantic import BaseModel, EmailStr


class CreateGroupSchema(BaseModel):
    name: str


class AddMemberSchema(BaseModel):
    email: EmailStr


class GroupsResponse(BaseModel):
    id: int
    name: str