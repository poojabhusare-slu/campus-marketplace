from pydantic import BaseModel, Field


class ReservationCreate(BaseModel):
    listing_id: int = Field(gt=0)