from sqlmodel import Session, create_engine, select, func
from models import Client
import datetime

engine = create_engine("sqlite:///./alpha_fx.db")

def seed():
    with Session(engine) as s:
        # count rows using ORM
        count = s.exec(select(func.count()).select_from(Client)).one()
        if count > 0:
            print("Already seeded")
            return
        # create 3 random clients
        for i in range(1, 4):
            c = Client(name=f"Client_{i}", balance=100000.0)
            s.add(c)
        s.commit()
        print("Seeded clients.")

if __name__ == "__main__":
    seed()
