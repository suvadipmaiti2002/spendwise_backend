import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.db.models import Category, User
from src.db.session import get_db_session
from src.dependencies.auth import get_current_user
from src.services.category_service import CategoryService
from tests.test_google_oauth import FakeAsyncSession


class InMemoryCategoryRepo:
    def __init__(self, categories: list[Category] | None = None):
        self.categories: list[Category] = categories or []

    async def get_user_categories(self, user_id: uuid.UUID) -> list[Category]:
        return sorted(
            [c for c in self.categories if c.user_id == user_id or c.user_id is None],
            key=lambda c: c.name,
        )

    async def get_user_category(
        self,
        category_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Category | None:
        return next(
            (
                c
                for c in self.categories
                if c.id == category_id and (c.user_id == user_id or c.user_id is None)
            ),
            None,
        )

    async def get_existing_by_name(
        self,
        user_id: uuid.UUID,
        name: str,
        exclude_category_id: uuid.UUID | None = None,
    ) -> Category | None:
        target = name.strip().lower()
        return next(
            (
                c
                for c in self.categories
                if c.name.strip().lower() == target
                and (c.user_id == user_id or c.user_id is None)
                and (exclude_category_id is None or c.id != exclude_category_id)
            ),
            None,
        )

    async def create(self, data: dict) -> Category:
        now = datetime.now(timezone.utc)
        category = Category(
            id=uuid.uuid4(),
            name=data["name"],
            user_id=data["user_id"],
            is_default=data["is_default"],
            created_at=now,
            updated_at=now,
        )
        self.categories.append(category)
        return category

    async def update(self, category_id: uuid.UUID, data: dict) -> Category | None:
        category = next((c for c in self.categories if c.id == category_id), None)
        if not category:
            return None
        for key, value in data.items():
            setattr(category, key, value)
        return category


@pytest.fixture
def category_test_env(monkeypatch):
    now = datetime.now(timezone.utc)
    user_a = User(
        id=uuid.uuid4(),
        email="alice@example.com",
        hashed_password=None,
        google_id="g-alice",
        auth_provider="google",
        created_at=now,
        updated_at=now,
    )
    user_b = User(
        id=uuid.uuid4(),
        email="bob@example.com",
        hashed_password=None,
        google_id="g-bob",
        auth_provider="google",
        created_at=now,
        updated_at=now,
    )
    system_food = Category(
        id=uuid.uuid4(),
        name="Food",
        user_id=None,
        is_default=True,
        created_at=now,
        updated_at=now,
    )

    session = FakeAsyncSession()
    repo = InMemoryCategoryRepo([system_food])
    active_user = {"current": user_a}

    async def _override_get_db():
        yield session

    async def _override_current_user():
        return active_user["current"]

    def _service_init(self, db):
        self.db = db
        self.category_repository = repo

    monkeypatch.setattr(CategoryService, "__init__", _service_init)
    app.dependency_overrides[get_db_session] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_current_user
    try:
        yield user_a, user_b, repo, active_user
    finally:
        app.dependency_overrides.clear()


def test_create_category_rejects_duplicates_case_insensitively(category_test_env):
    _, user_b, repo, active_user = category_test_env
    client = TestClient(app)

    # 1. Cannot duplicate a system default category (even with different casing/spaces)
    dup_default = client.post("/api/v1/categories/", json={"name": "  food  "})
    assert dup_default.status_code == 409
    assert "Food" in dup_default.json()["detail"]

    # 2. Whitespace-only name is rejected by schema validation
    blank_resp = client.post("/api/v1/categories/", json={"name": "   "})
    assert blank_resp.status_code == 422

    # 3. Creating a unique custom category succeeds and trims whitespace
    create_resp = client.post("/api/v1/categories/", json={"name": "  Fitness  "})
    assert create_resp.status_code == 201
    assert create_resp.json()["name"] == "Fitness"

    # 4. Same user cannot create the same custom category again (case-insensitive)
    dup_custom = client.post("/api/v1/categories/", json={"name": "FITNESS"})
    assert dup_custom.status_code == 409

    # 5. A different user CAN create their own "Fitness" category
    active_user["current"] = user_b
    other_user_resp = client.post("/api/v1/categories/", json={"name": "Fitness"})
    assert other_user_resp.status_code == 201
    assert len(repo.categories) == 3


def test_update_category_prevents_renaming_to_duplicate(category_test_env):
    client = TestClient(app)

    gym_resp = client.post("/api/v1/categories/", json={"name": "Gym"})
    hobbies_resp = client.post("/api/v1/categories/", json={"name": "Hobbies"})
    gym_id = gym_resp.json()["id"]
    hobbies_id = hobbies_resp.json()["id"]

    # Renaming Hobbies -> "gym" fails with 409
    dup_custom_update = client.patch(
        f"/api/v1/categories/{hobbies_id}",
        json={"name": "gym"},
    )
    assert dup_custom_update.status_code == 409

    # Renaming Hobbies -> "FOOD" (system default) fails with 409
    dup_default_update = client.patch(
        f"/api/v1/categories/{hobbies_id}",
        json={"name": "FOOD"},
    )
    assert dup_default_update.status_code == 409

    # Renaming Gym -> "Gym & Fitness" succeeds
    ok_update = client.patch(
        f"/api/v1/categories/{gym_id}",
        json={"name": "  Gym & Fitness  "},
    )
    assert ok_update.status_code == 200
    assert ok_update.json()["name"] == "Gym & Fitness"
