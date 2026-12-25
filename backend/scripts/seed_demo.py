from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.demo_seed import seed_demo_data


def main() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        created = seed_demo_data(db)
    print("Demo data created." if created else "Demo data already exists; nothing changed.")


if __name__ == "__main__":
    main()

