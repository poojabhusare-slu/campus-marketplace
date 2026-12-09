from pydantic import BaseModel, ConfigDict, Field


class MessageCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    listing_id: int = Field(gt=0)
    recipient_id: int = Field(gt=0)
    body: str = Field(min_length=1, max_length=2000)
