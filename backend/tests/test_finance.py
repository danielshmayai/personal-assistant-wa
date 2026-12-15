"""Finance module: owner + allow list only, tailnet-channel-only, conflict-safe file saves."""
import json

import pytest
from fastapi.testclient import TestClient

TAILNET = {"X-PA-Channel": "tailnet", "X-Requested-With": "pa-app"}


def _tenant(tid="t1", owner=False, email=None):
    from product.tenancy.models import Tenant
    return Tenant(id=tid, email=email or f"{tid}@x.com", is_owner=owner)


@pytest.fixture()
def data_file(tmp_path, monkeypatch):
    f = tmp_path / "finance-data.json"
    f.write_text(json.dumps({"version": 5, "accounts": [{"id": "a"}], "snapshots": [], "savedAt": 1000}), encoding="utf-8")
    monkeypatch.setenv("FINANCE_DATA_FILE", str(f))
    monkeypatch.setenv("FINANCE_BACKUP_DIR", str(tmp_path / "backups"))
    return f


@pytest.fixture()
def client_as(monkeypatch):
    from app.context import current_tenant_id
    from product.deps import require_owner, require_session
    from product.main import app
    from product.routers import finance

    def make(tenant, modules=("finance",)):
        async def _session():
            current_tenant_id.set(tenant.engine_scope)
            return tenant

        # The owner's own module toggle (normally read from the database).
        monkeypatch.setattr(finance, "owner_has_module", lambda t: "finance" in modules)
        app.dependency_overrides[require_session] = _session
        app.dependency_overrides[require_owner] = _session
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


def test_owner_on_tailnet_reads_the_file(client_as, data_file):
    r = client_as(_tenant("o", owner=True)).get("/api/finance", headers=TAILNET)
    assert r.status_code == 200
    assert r.json()["data"]["savedAt"] == 1000
    assert client_as(_tenant("o", owner=True)).get("/api/finance/check", headers=TAILNET).status_code == 204


def test_without_the_tailnet_channel_header_finance_does_not_exist(client_as, data_file):
    client = client_as(_tenant("o", owner=True))
    assert client.get("/api/finance").status_code == 404
    assert client.get("/api/finance/check").status_code == 404
    assert client.get("/api/finance", headers={"X-PA-Channel": "funnel"}).status_code == 404


def test_non_owner_tenant_never_reaches_finance(client_as, data_file):
    client = client_as(_tenant("t1"), modules=("finance", "chat"))
    assert client.get("/api/finance", headers=TAILNET).status_code == 404
    r = client.put("/api/finance", headers=TAILNET, json={"base_saved_at": 1000, "data": {"accounts": [], "snapshots": []}})
    assert r.status_code == 404
    assert json.loads(data_file.read_text(encoding="utf-8"))["accounts"] == [{"id": "a"}]


def test_finance_module_is_owner_only_and_never_seeded_for_tenants():
    from product.modules.registry import MODULES_BY_ID, allowed_ids_for, default_enabled_ids
    assert MODULES_BY_ID["finance"].owner_only
    assert "finance" not in allowed_ids_for(False)
    assert "finance" in allowed_ids_for(True)
    assert "finance" not in default_enabled_ids()


def test_module_disabled_is_refused(client_as, data_file):
    assert client_as(_tenant("o", owner=True), modules=("chat",)).get("/api/finance", headers=TAILNET).status_code == 403


def test_save_writes_file_and_keeps_a_backup(client_as, data_file, tmp_path):
    client = client_as(_tenant("o", owner=True))
    body = {"base_saved_at": 1000, "data": {"version": 5, "accounts": [{"id": "a"}, {"id": "b"}], "snapshots": [], "savedAt": 1500}}
    r = client.put("/api/finance", headers=TAILNET, json=body)
    assert r.status_code == 200
    saved_at = r.json()["savedAt"]
    assert saved_at > 1000
    on_disk = json.loads(data_file.read_text(encoding="utf-8"))
    assert [a["id"] for a in on_disk["accounts"]] == ["a", "b"] and on_disk["savedAt"] == saved_at
    backups = list((tmp_path / "backups").glob("finance-data-*.json"))
    assert len(backups) == 1 and json.loads(backups[0].read_text(encoding="utf-8"))["savedAt"] == 1000
    assert not list(tmp_path.glob(".*.tmp"))


def test_stale_save_is_refused_with_409_and_file_untouched(client_as, data_file):
    client = client_as(_tenant("o", owner=True))
    r = client.put("/api/finance", headers=TAILNET, json={"base_saved_at": 999, "data": {"accounts": [], "snapshots": []}})
    assert r.status_code == 409
    assert r.json()["detail"]["savedAt"] == 1000
    assert json.loads(data_file.read_text(encoding="utf-8"))["accounts"] == [{"id": "a"}]


def test_save_rejects_malformed_data(client_as, data_file):
    client = client_as(_tenant("o", owner=True))
    bad = client.put("/api/finance", headers=TAILNET, json={"base_saved_at": 1000, "data": {"accounts": "x"}})
    assert bad.status_code == 422


def test_allow_listed_email_reaches_finance_only_on_the_tailnet(client_as, data_file, monkeypatch):
    monkeypatch.setenv("FINANCE_ALLOWED_EMAILS", " partner@x.com , other@x.com")
    client = client_as(_tenant("p", email="Partner@X.com"), modules=())
    assert client.get("/api/finance", headers=TAILNET).status_code == 200
    assert client.get("/api/finance/check", headers=TAILNET).status_code == 204
    assert client.get("/api/finance", headers={"X-Requested-With": "pa-app"}).status_code == 404
    r = client.put("/api/finance", headers=TAILNET, json={"base_saved_at": 1000, "data": {"accounts": [{"id": "b"}], "snapshots": []}})
    assert r.status_code == 200


def test_tenant_not_on_the_allow_list_is_refused(client_as, data_file, monkeypatch):
    monkeypatch.setenv("FINANCE_ALLOWED_EMAILS", "partner@x.com")
    client = client_as(_tenant("t2", email="someone@x.com"), modules=("finance",))
    assert client.get("/api/finance", headers=TAILNET).status_code == 404
    assert client.get("/api/finance/check", headers=TAILNET).status_code == 404


def test_empty_allow_list_admits_no_tenant(monkeypatch):
    from product.routers.finance import is_allowed_member
    monkeypatch.setenv("FINANCE_ALLOWED_EMAILS", "")
    assert not is_allowed_member(_tenant("t3", email=""))
    assert not is_allowed_member(_tenant("t4"))
