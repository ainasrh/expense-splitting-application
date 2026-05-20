import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.main import app
from app.core.database import Base
from app.core.depends import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.groups.models import Group, GroupMember
from app.expenses.models import Expense, ExpenseShare

# ── test database ─────────────────────────────────────────────
TEST_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
TestSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# ── fixtures ──────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def setup_db():
    """Fresh tables for every single test, dropped after."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


# ── helpers ───────────────────────────────────────────────────

def set_current_user(user_id: int, email: str):
    """Override the auth dependency to simulate a logged-in user."""
    app.dependency_overrides[get_current_user] = lambda: User(
        id=user_id,
        email=email,
        password="x"
    )


def seed_users_and_group(db: Session, user_ids: list, group_id: int = 1):
    """Insert users + a group + memberships into the test DB."""
    for uid in user_ids:
        db.add(User(
            id=uid,
            email=f"user{uid}@test.com",
            password="x"
        ))
    db.flush()

    db.add(Group(id=group_id, name="Test Group"))
    db.flush()

    for uid in user_ids:
        db.add(GroupMember(group_id=group_id, user_id=uid))

    db.commit()


# ─────────────────────────────────────────────────────────────
# TEST 1 — create expense: equal split, happy path
# ─────────────────────────────────────────────────────────────

def test_create_expense_equal_split(client, db):
    """
    user1 pays $90 split equally among 3 people.
    - status 201
    - 3 shares created
    - shares sum exactly to $90
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    response = client.post("/groups/1/expenses", json={
        "paid_by": 1,
        "amount": 90.00,
        "description": "Dinner",
        "split_type": "equal",
        "split_between": [1, 2, 3]
    })

    assert response.status_code == 201
    data = response.json()
    assert "expense_id" in data

    shares = db.query(ExpenseShare).filter(
        ExpenseShare.expense_id == data["expense_id"]
    ).all()

    assert len(shares) == 3
    assert abs(sum(float(s.amount) for s in shares) - 90.00) < 0.001


# ─────────────────────────────────────────────────────────────
# TEST 2 — rounding: $10 / 3 must sum to exactly $10
# ─────────────────────────────────────────────────────────────

def test_create_expense_rounding(client, db):
    """
    $10 / 3 people = 3.33, 3.33, 3.34 (not 3.33 x3 = 9.99).
    First participant absorbs the rounding remainder.
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    response = client.post("/groups/1/expenses", json={
        "paid_by": 1,
        "amount": 10.00,
        "description": "Coffee",
        "split_type": "equal",
        "split_between": [1, 2, 3]
    })

    assert response.status_code == 201

    shares = db.query(ExpenseShare).filter(
        ExpenseShare.expense_id == response.json()["expense_id"]
    ).all()

    amounts = sorted([float(s.amount) for s in shares])

    assert abs(sum(amounts) - 10.00) < 0.001
    assert amounts == pytest.approx([3.33, 3.33, 3.34], abs=0.001)


# ─────────────────────────────────────────────────────────────
# TEST 3 — exact split: shares must sum to total
# ─────────────────────────────────────────────────────────────

def test_create_expense_exact_split(client, db):
    """
    Exact split with valid shares summing to total → 201.
    Exact split where shares don't sum to total → 422.
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    # valid exact split
    response = client.post("/groups/1/expenses", json={
        "paid_by": 1,
        "amount": 100.00,
        "description": "Groceries",
        "split_type": "exact",
        "shares": [
            {"user_id": 1, "amount": 50.00},
            {"user_id": 2, "amount": 30.00},
            {"user_id": 3, "amount": 20.00}
        ]
    })
    assert response.status_code == 201

    # invalid: shares sum to 90, not 100
    response = client.post("/groups/1/expenses", json={
        "paid_by": 1,
        "amount": 100.00,
        "description": "Groceries",
        "split_type": "exact",
        "shares": [
            {"user_id": 1, "amount": 50.00},
            {"user_id": 2, "amount": 20.00},
            {"user_id": 3, "amount": 20.00}   # only 90 total
        ]
    })
    assert response.status_code == 422


# ─────────────────────────────────────────────────────────────
# TEST 4 — validation: reject bad payloads
# ─────────────────────────────────────────────────────────────

def test_validation_rejections(client, db):
    """
    All invalid payloads must return 422, never 201.
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    # negative amount
    r = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": -10.00,
        "split_type": "equal", "split_between": [1, 2]
    })
    assert r.status_code == 422

    # zero amount
    r = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 0,
        "split_type": "equal", "split_between": [1, 2]
    })
    assert r.status_code == 422

    # duplicate user IDs in split
    r = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 30.00,
        "split_type": "equal", "split_between": [1, 1, 2]
    })
    assert r.status_code == 422

    # empty split_between
    r = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 30.00,
        "split_type": "equal", "split_between": []
    })
    assert r.status_code == 422

    # paid_by not in group
    r = client.post("/groups/1/expenses", json={
        "paid_by": 99, "amount": 30.00,
        "split_type": "equal", "split_between": [1, 2]
    })
    assert r.status_code == 422


# ─────────────────────────────────────────────────────────────
# TEST 5 — unauthorized: non-member cannot access group
# ─────────────────────────────────────────────────────────────

def test_non_member_cannot_access_group(client, db):
    """
    user2 is not in the group.
    All group endpoints must return 404 for non-members.
    """
    seed_users_and_group(db, user_ids=[1])      # only user1 in group
    db.add(User(id=2, email="user2@test.com", password="x"))
    db.commit()

    set_current_user(2, "user2@test.com")       # user2 tries to access

    r1 = client.get("/groups/1/expenses")
    assert r1.status_code == 404

    r2 = client.post("/groups/1/expenses", json={
        "paid_by": 2, "amount": 50.00,
        "split_type": "equal", "split_between": [2]
    })
    assert r2.status_code == 404

    r3 = client.get("/groups/1/balances")
    assert r3.status_code == 404

    r4 = client.get("/groups/1/settlements")
    assert r4.status_code == 404


def test_non_creator_cannot_delete_expense(client, db):
    """
    user2 cannot delete an expense created (paid) by user1.
    Must return 403, not 404.
    """
    seed_users_and_group(db, user_ids=[1, 2])
    set_current_user(1, "user1@test.com")

    resp = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 60.00, "description": "Dinner",
        "split_type": "equal", "split_between": [1, 2]
    })
    expense_id = resp.json()["expense_id"]

    # user2 tries to delete user1's expense
    set_current_user(2, "user2@test.com")
    r = client.delete(f"/groups/1/expenses/{expense_id}")
    assert r.status_code == 403


def test_non_member_cannot_delete_expense(client, db):
    """
    user3 is not in the group at all → 404.
    """
    seed_users_and_group(db, user_ids=[1, 2])
    set_current_user(1, "user1@test.com")

    resp = client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 60.00, "description": "Dinner",
        "split_type": "equal", "split_between": [1, 2]
    })
    expense_id = resp.json()["expense_id"]

    db.add(User(id=3, email="user3@test.com", password="x"))
    db.commit()

    set_current_user(3, "user3@test.com")
    r = client.delete(f"/groups/1/expenses/{expense_id}")
    assert r.status_code == 404


# ─────────────────────────────────────────────────────────────
# TEST 6 — balances: 3 users, 2 expenses
# ─────────────────────────────────────────────────────────────

def test_balances_three_users_two_expenses(client, db):
    """
    Expense 1: user1 pays $90, split equally [1,2,3] → each owes $30
    Expense 2: user2 pays $60, split equally [1,2,3] → each owes $20

    Expected net balances:
      user1:  paid 90 - owes 50 = +40.00
      user2:  paid 60 - owes 50 = +10.00
      user3:  paid  0 - owes 50 = -50.00
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 90.00, "description": "Dinner",
        "split_type": "equal", "split_between": [1, 2, 3]
    })
    client.post("/groups/1/expenses", json={
        "paid_by": 2, "amount": 60.00, "description": "Groceries",
        "split_type": "equal", "split_between": [1, 2, 3]
    })

    response = client.get("/groups/1/balances")
    assert response.status_code == 200

    balances = {
        b["user_id"]: b["balance"]
        for b in response.json()["balances"]
    }

    assert balances[1] == pytest.approx(40.00, abs=0.01)
    assert balances[2] == pytest.approx(10.00, abs=0.01)
    assert balances[3] == pytest.approx(-50.00, abs=0.01)


# ─────────────────────────────────────────────────────────────
# TEST 7 — settlements: minimized transaction count
# ─────────────────────────────────────────────────────────────

def test_settlements_minimized_transactions(client, db):
    """
    Same setup as test 6.
    Greedy algorithm must produce N-1 = 2 transactions (optimal):
      user3 → user1 : $40
      user3 → user2 : $10
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 90.00, "description": "Dinner",
        "split_type": "equal", "split_between": [1, 2, 3]
    })
    client.post("/groups/1/expenses", json={
        "paid_by": 2, "amount": 60.00, "description": "Groceries",
        "split_type": "equal", "split_between": [1, 2, 3]
    })

    response = client.get("/groups/1/settlements")
    assert response.status_code == 200

    txns = response.json()["settlements"]

    assert len(txns) == 2                               # N-1 = optimal
    assert all(t["from_user_id"] == 3 for t in txns)   # user3 pays both

    amounts = sorted(t["amount"] for t in txns)
    assert amounts == pytest.approx([10.00, 40.00], abs=0.01)


# ─────────────────────────────────────────────────────────────
# TEST 8 — soft delete recomputes balances automatically
# ─────────────────────────────────────────────────────────────

def test_balances_after_soft_delete(client, db):
    """
    After soft-deleting expense 2, balances must recompute
    as if it never existed. Only expense 1 counts.

    Expense 1 only: user1 pays $90 split [1,2,3] → each owes $30
      user1: +60, user2: -30, user3: -30
    """
    seed_users_and_group(db, user_ids=[1, 2, 3])
    set_current_user(1, "user1@test.com")

    client.post("/groups/1/expenses", json={
        "paid_by": 1, "amount": 90.00, "description": "Dinner",
        "split_type": "equal", "split_between": [1, 2, 3]
    })
    r2 = client.post("/groups/1/expenses", json={
        "paid_by": 2, "amount": 60.00, "description": "Groceries",
        "split_type": "equal", "split_between": [1, 2, 3]
    })
    expense2_id = r2.json()["expense_id"]

    # user2 deletes their own expense
    set_current_user(2, "user2@test.com")
    del_resp = client.delete(f"/groups/1/expenses/{expense2_id}")
    assert del_resp.status_code == 200

    # verify it's gone from the list
    set_current_user(1, "user1@test.com")
    list_resp = client.get("/groups/1/expenses")
    ids_in_list = [e["id"] for e in list_resp.json()["items"]]
    assert expense2_id not in ids_in_list

    # balances must now only reflect expense 1
    response = client.get("/groups/1/balances")
    balances = {
        b["user_id"]: b["balance"]
        for b in response.json()["balances"]
    }

    assert balances[1] == pytest.approx(60.00, abs=0.01)
    assert balances[2] == pytest.approx(-30.00, abs=0.01)
    assert balances[3] == pytest.approx(-30.00, abs=0.01)


# ─────────────────────────────────────────────────────────────
# TEST 9 — pagination
# ─────────────────────────────────────────────────────────────

def test_list_expenses_pagination(client, db):
    """
    Create 5 expenses, fetch with limit=2 offset=0, then limit=2 offset=2.
    total must always be 5; items must respect limit.
    """
    seed_users_and_group(db, user_ids=[1, 2])
    set_current_user(1, "user1@test.com")

    for i in range(5):
        client.post("/groups/1/expenses", json={
            "paid_by": 1, "amount": 10.00,
            "description": f"Expense {i}",
            "split_type": "equal", "split_between": [1, 2]
        })

    r1 = client.get("/groups/1/expenses?limit=2&offset=0")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["total"] == 5
    assert len(body1["items"]) == 2

    r2 = client.get("/groups/1/expenses?limit=2&offset=2")
    body2 = r2.json()
    assert body2["total"] == 5
    assert len(body2["items"]) == 2

    # items on page 1 and page 2 must be different
    ids1 = {e["id"] for e in body1["items"]}
    ids2 = {e["id"] for e in body2["items"]}
    assert ids1.isdisjoint(ids2)