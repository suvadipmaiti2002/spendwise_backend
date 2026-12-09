import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from loguru import logger
from sqlalchemy.exc import IntegrityError, OperationalError

from src.app import app
from src.db.models import Category, User
from src.db.session import get_db_session
from src.dependencies.auth import get_current_user
from src.services.category_service import CategoryService
from src.services.dashboard_service import DashboardService
from src.services.transaction_service import TransactionService
from tests.test_categories import InMemoryCategoryRepo
from tests.test_google_oauth import FakeAsyncSession


@pytest.fixture
def error_test_client(monkeypatch):
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid.uuid4(),
        email="alice@example.com",
        hashed_password=None,
        google_id="g-alice",
        auth_provider="google",
        created_at=now,
        updated_at=now,
    )
    default_cat = Category(
        id=uuid.uuid4(),
        name="Food",
        user_id=None,
        is_default=True,
        created_at=now,
        updated_at=now,
    )

    session = FakeAsyncSession()
    cat_repo = InMemoryCategoryRepo([default_cat])

    async def _override_get_db():
        yield session

    async def _override_current_user():
        return user

    def _cat_service_init(self, db):
        self.db = db
        self.category_repository = cat_repo

    def _tx_service_init(self, db):
        self.db = db
        self.transaction_repository = None
        self.category_repository = cat_repo

    monkeypatch.setattr(CategoryService, "__init__", _cat_service_init)
    monkeypatch.setattr(TransactionService, "__init__", _tx_service_init)
    app.dependency_overrides[get_db_session] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_current_user
    try:
        yield TestClient(app, raise_server_exceptions=False), default_cat, cat_repo
    finally:
        app.dependency_overrides.clear()


def test_category_not_found_and_forbidden_status_codes(error_test_client):
    client, default_cat, _ = error_test_client

    # 404 on unknown category
    missing_id = uuid.uuid4()
    not_found_resp = client.get(f"/api/v1/categories/{missing_id}")
    assert not_found_resp.status_code == 404
    assert not_found_resp.json() == {
        "detail": "Category not found",
        "error_code": "not_found",
    }

    # 403 on modifying or deleting default category
    patch_default = client.patch(
        f"/api/v1/categories/{default_cat.id}",
        json={"name": "Snacks"},
    )
    assert patch_default.status_code == 403
    assert patch_default.json()["error_code"] == "forbidden"

    delete_default = client.delete(f"/api/v1/categories/{default_cat.id}")
    assert delete_default.status_code == 403
    assert delete_default.json()["error_code"] == "forbidden"


def test_validation_error_returns_clean_detail_and_logs(error_test_client):
    client, _, _ = error_test_client
    captured_logs: list[str] = []
    sink_id = logger.add(lambda msg: captured_logs.append(str(msg)), level="WARNING")
    try:
        resp = client.post("/api/v1/categories/", json={"name": "   "})
    finally:
        logger.remove(sink_id)

    assert resp.status_code == 422
    body = resp.json()
    assert body["error_code"] == "validation_error"
    assert isinstance(body["detail"], str)
    assert "at least 2 characters" in body["detail"]
    assert isinstance(body["errors"], list)
    assert any("422 [validation_error]" in entry for entry in captured_logs)


def test_dashboard_and_transactions_bad_request_codes(error_test_client):
    client, _, _ = error_test_client

    bad_dates = client.get(
        "/api/v1/dashboard/summary?start_date=2026-12-10&end_date=2026-12-01"
    )
    assert bad_dates.status_code == 400
    assert bad_dates.json() == {
        "detail": "Start date cannot be after end date",
        "error_code": "invalid_date_range",
    }

    bad_group = client.get(
        "/api/v1/dashboard/summary?start_date=2026-12-01&end_date=2026-12-10&group_by=year"
    )
    assert bad_group.status_code == 400
    assert bad_group.json()["error_code"] == "invalid_group_by"

    # Transaction with nonexistent category returns 400
    bad_tx = client.post(
        "/api/v1/transactions/",
        json={
            "title": "Lunch",
            "amount": "150.00",
            "transaction_type": "EXPENSE",
            "description": None,
            "transaction_date": "2026-12-08",
            "category_id": str(uuid.uuid4()),
        },
    )
    assert bad_tx.status_code == 400
    assert bad_tx.json()["error_code"] == "invalid_category"


def test_unexpected_and_database_errors_hide_internal_details_and_log(
    error_test_client,
    monkeypatch,
):
    client, _, _ = error_test_client

    async def _boom(*_args, **_kwargs):
        raise RuntimeError("sensitive internal connection string leaked")

    monkeypatch.setattr(DashboardService, "get_dashboard_summary", _boom)

    captured_logs: list[str] = []
    sink_id = logger.add(lambda msg: captured_logs.append(str(msg)), level="ERROR")
    try:
        resp = client.get(
            "/api/v1/dashboard/summary?start_date=2026-12-01&end_date=2026-12-10"
        )
    finally:
        logger.remove(sink_id)

    assert resp.status_code == 500
    body = resp.json()
    assert body == {
        "detail": "An unexpected internal server error occurred.",
        "error_code": "internal_server_error",
    }
    assert "sensitive" not in body["detail"]
    assert any("internal_server_error" in entry for entry in captured_logs)

    # SQLAlchemy OperationalError -> 500 database_error without leaking SQL
    async def _db_down(*_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, Exception("db down"))

    monkeypatch.setattr(TransactionService, "get_transactions", _db_down)
    db_resp = client.get("/api/v1/transactions/")
    assert db_resp.status_code == 500
    assert db_resp.json()["error_code"] == "database_error"

    # IntegrityError on category delete -> 409 category_in_use
    async def _fk_error(*_args, **_kwargs):
        raise IntegrityError("DELETE", {}, Exception("fk violation"))

    monkeypatch.setattr(CategoryService, "delete_category", _fk_error)
    fk_resp = client.delete(f"/api/v1/categories/{uuid.uuid4()}")
    assert fk_resp.status_code == 409
    assert fk_resp.json()["error_code"] == "category_in_use"


def test_unauthenticated_request_returns_401_with_bearer_header():
    app.dependency_overrides.clear()
    client = TestClient(app)

    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"
    assert resp.json() == {
        "detail": "Authentication required",
        "error_code": "authentication_required",
    }
