from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session

from app.core.database import SessionLocal

from app.auth.dependencies import (
    get_current_user
)

from app.auth.models import User

from app.core.depends import get_db
from app.groups.models import (
    Group,
    GroupMember
)
from app.groups.schemas import (
    CreateGroupSchema,
    AddMemberSchema,
    GroupsResponse
)
from app.core.logger import logger
from app.services import _require_member

router = APIRouter(
    prefix="/groups",
    tags=["Groups"],
    dependencies=[Depends(get_current_user)]
)


@router.post("")
def CreateGroupView(
    payload: CreateGroupSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    logger.info(f"payload {payload}")
    group = Group(
        name=payload.name
    )

    db.add(group)
    db.commit()
    db.refresh(group)

    membership = GroupMember(
        group_id=group.id,
        user_id=current_user.id
    )

    db.add(membership)
    db.commit()

    return {
        "message": "Group created",
        "group_id": group.id
    }
    

@router.get("", response_model=list[GroupsResponse])
def AllGroupsView(
    db: Session = Depends(get_db)
):

    groups = db.query(Group).all()

    return groups
    


    

    
@router.post("/{group_id}/members")
def AddMemberView(
    group_id: int,
    payload: AddMemberSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    
    existing_member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id
        
    ).first()
    
    if not existing_member:

        raise HTTPException(
            status_code=404,
            detail="Group not found"
        )
    
    
    user_to_add = db.query(User).filter(
        User.email == payload.email
    ).first()
    
    if not user_to_add:

        raise HTTPException(
            status_code=404,
            detail="User not found"
        )
    
    already_member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_to_add.id
    ).first()
    
    if already_member:

        raise HTTPException(
            status_code=400,
            detail=f" {user_to_add.email} Already member in this group"
        )
        
    new_member = GroupMember(
        group_id=group_id,
        user_id=user_to_add.id
    )
    
    db.add(new_member)
    db.commit()

    return {
        "message": f"{user_to_add.email} Member added to group id  {group_id}"
    }


@router.get("/user/group", response_model=list[GroupsResponse])
def Get_MyGroupes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    groups = db.query(Group).join(GroupMember).filter(
        GroupMember.user_id == current_user.id
    ).all()
   

    return groups




# show group memebers
@router.get("/{group_id}")
def Get_GroupDetails(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    
    group = db.query(Group).filter(
        Group.id == group_id
    ).first()

    if not group:

        raise HTTPException(
            status_code=404,
            detail="Group not found"
        )
        
    _require_member(db,group_id,current_user.id)

    

    
    members = db.query(User).join(
        GroupMember,
        User.id == GroupMember.user_id
    ).filter(
            GroupMember.group_id ==  group_id
    ).all()
    
    return {
        "id":group.id,
        "name":group.name,
        "members":[
            {
                "id": member.id,
                "emai": member.email
            }
            for member in members
        ]
    }