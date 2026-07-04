from pydantic import BaseModel


class DetailedResponce(BaseModel):
    detail: str
