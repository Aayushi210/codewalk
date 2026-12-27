"""Web addresses for creating a group and reading it back."""
from fastapi import APIRouter, HTTPException

from app.models import NewGroup
from app.storage import group_repo

router = APIRouter(prefix="/groups")


@router.post("", status_code=201)
def create_group(new_group: NewGroup) -> dict:
    """Saves a new group, after checking that no name appears twice."""
    if len(set(new_group.members)) != len(new_group.members):
        raise HTTPException(400, "Each member needs a different name")
    group_id = group_repo.save_group(new_group.name, new_group.members)
    return {"id": group_id}


@router.get("/{group_id}")
def read_group(group_id: int) -> dict:
    """Returns one group with its members, or a 404 error if it does not exist."""
    group = group_repo.find_group(group_id)
    if group is None:
        raise HTTPException(404, "Group not found")
    return group
