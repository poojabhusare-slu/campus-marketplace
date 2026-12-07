from decimal import Decimal

from pydantic import BaseModel, Field
from pydantic import AliasChoices, model_validator


class DescribeRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    item_condition: str = Field(
        min_length=1,
        max_length=40,
        validation_alias=AliasChoices("item_condition", "condition"),
    )


class ListingCreate(BaseModel):
    category_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1)
    item_condition: str = Field(min_length=1, max_length=40)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    quantity: int = Field(ge=1)
    
from pydantic import model_validator


class ListingUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    item_condition: str | None = Field(default=None, min_length=1, max_length=40)
    price: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    quantity: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def require_at_least_one_change(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Update fields cannot be null")
        return self
