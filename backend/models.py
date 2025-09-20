from typing import Optional
from sqlmodel import SQLModel, Field
import datetime

class Client(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    balance: float = 100000.0
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)

class Trade(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: int
    pair: str
    action: str   # "BUY" or "SELL"
    amount: float
    price: float
    ts: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
