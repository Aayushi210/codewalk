"""The shapes of data that travel through the app. All money is in paise, never decimals."""
from pydantic import BaseModel, Field


class NewGroup(BaseModel):
    """What the browser sends to create a group."""

    name: str = Field(min_length=1)
    members: list[str] = Field(min_length=2)


class NewExpense(BaseModel):
    """What the browser sends to add an expense."""

    description: str = Field(min_length=1)
    amount_paise: int = Field(gt=0)
    paid_by: str


class Payment(BaseModel):
    """One payment that helps settle the group: who pays whom, and how much."""

    from_member: str
    to_member: str
    amount_paise: int
