from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from src.app import app
from src.db.session import get_db_session


class _HealthySession:
    def __init__(self):
        self.executed = False

    async def execute(self, statement):
        self.executed = True
        return 1


class _DownSession:
    async def execute(self, statement):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_api_health_check():
    client = TestClient(app)
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_db_health_check_when_alive():
    session = _HealthySession()

    async def _override_get_db():
        yield session

    app.dependency_overrides[get_db_session] = _override_get_db
    try:
        client = TestClient(app)
        res = client.get("/api/v1/health/db")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "healthy"
        assert body["database"] == "connected"
        assert session.executed is True
    finally:
        app.dependency_overrides.clear()


def test_db_health_check_when_unavailable():
    async def _override_get_db():
        yield _DownSession()

    app.dependency_overrides[get_db_session] = _override_get_db
    try:
        client = TestClient(app)
        res = client.get("/api/v1/health/db")
        assert res.status_code == 503
        body = res.json()
        assert body["detail"] == "Database is unavailable"
        assert body["error_code"] == "database_unavailable"
    finally:
        app.dependency_overrides.clear()
