from fastapi.testclient import TestClient


class TestRootEndpoint:
    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/")
        assert response.status_code == 200

    def test_response_fields(self, client: TestClient) -> None:
        data = client.get("/").json()
        for field in ("name", "version", "description", "environment"):
            assert field in data, f"Missing field: {field}"

    def test_service_name(self, client: TestClient) -> None:
        data = client.get("/").json()
        assert "Kshetrapal" in data["name"]

    def test_content_type(self, client: TestClient) -> None:
        response = client.get("/")
        assert "application/json" in response.headers["content-type"]


class TestHealthEndpoint:
    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.status_code == 200

    def test_status_healthy(self, client: TestClient) -> None:
        data = client.get("/health").json()
        assert data["status"] == "healthy"

    def test_response_fields(self, client: TestClient) -> None:
        data = client.get("/health").json()
        for field in ("status", "service", "version"):
            assert field in data, f"Missing field: {field}"


class TestVersionedHealthEndpoint:
    def test_returns_200(self, client: TestClient) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200

    def test_status_healthy(self, client: TestClient) -> None:
        data = client.get("/api/v1/health").json()
        assert data["status"] == "healthy"

    def test_response_fields(self, client: TestClient) -> None:
        data = client.get("/api/v1/health").json()
        for field in ("status", "service", "version"):
            assert field in data, f"Missing field: {field}"


class TestErrorHandling:
    def test_unknown_route_returns_404(self, client: TestClient) -> None:
        response = client.get("/nonexistent-route")
        assert response.status_code == 404

    def test_docs_accessible(self, client: TestClient) -> None:
        response = client.get("/docs")
        assert response.status_code == 200

    def test_openapi_schema_accessible(self, client: TestClient) -> None:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert "openapi" in schema
        assert "paths" in schema
