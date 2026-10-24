from unittest.mock import Mock

from ardp_governance.api.terms import get_service, router
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_domain_list_exposes_parent():
    rows = [
        {"code": "IND-A", "name": "Industry", "description": "", "parent_cd": None},
        {"code": "CUSTOM-1", "name": "Custom", "description": "", "parent_cd": None},
        {"code": "LEGACY", "name": "Legacy", "description": "", "parent_cd": None},
        {
            "code": "IND-01",
            "name": "Child",
            "description": "",
            "parent_cd": "IND-A",
        },
    ]
    service = Mock()
    service.domains.return_value = rows
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: service

    with TestClient(app) as client:
        response = client.get("/domains")

    assert response.status_code == 200
    assert response.json() == rows


def test_domain_schema_exposes_reference_code_name_description_and_parent():
    app = FastAPI()
    app.include_router(router)
    schema = app.openapi()["components"]["schemas"]["DomainOut"]
    fields = {"code", "name", "description", "parent_cd"}
    assert set(schema["properties"]) == fields
    assert set(schema["required"]) == fields
    assert schema["properties"]["parent_cd"]["anyOf"] == [{"type": "string"}, {"type": "null"}]
