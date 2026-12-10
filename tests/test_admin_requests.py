"""Yönetici başvurusu: ilk yönetici kurulum koduyla, sonrakiler uygulama sahibinin onayıyla."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_EMAIL, TEST_PASSWORD

USER_EMAIL = "kullanici@example.test"
OTHER_EMAIL = "ikinci@example.test"


def _client() -> TestClient:
    from jobmatch.main import app

    return TestClient(app)


def _register(email: str = USER_EMAIL) -> TestClient:
    c = _client()
    assert c.post("/auth/register", json={"email": email, "password": TEST_PASSWORD}).status_code == 201
    return c


def _apply(c: TestClient, email: str = USER_EMAIL, **extra):
    return c.post("/auth/admin/apply", json={"email": email, "password": TEST_PASSWORD, **extra})


# --------------------------------------------------------------------------- #
# İlk yönetici: kurulum kodu
# --------------------------------------------------------------------------- #
def test_first_admin_needs_setup_code(storage):
    from jobmatch.core import auth

    auth.reset_throttle()
    _register()
    c = _client()
    assert c.get("/auth/status").json()["setup_required"] is True

    no_code = _apply(c)
    assert no_code.status_code == 400 and "kurulum kodu" in no_code.json()["detail"].lower()
    code = auth.issue_setup_code(storage)
    wrong = _apply(c, setup_code="AAAA-BBBB-CCCC")
    assert wrong.status_code == 400
    assert storage.get_user_by_email(USER_EMAIL)["role"] == "user"

    ok = _apply(c, setup_code=code.lower().replace("-", " "))  # büyük/küçük harf ve ayraç önemsiz
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["status"] == "approved"
    assert body["user"]["role"] == "admin" and body["user"]["is_owner"] is True
    # Doğrudan yönetici modunda oturum açılır.
    assert body["user"]["admin_mode"] is True
    assert c.get("/admin/overview").status_code == 200
    assert c.get("/auth/status").json()["setup_required"] is False

    # Kod tek kullanımlık: ikinci kullanıcı aynı kodla yönetici olamaz.
    _register(OTHER_EMAIL)
    again = _apply(_client(), OTHER_EMAIL, setup_code=code)
    assert again.status_code == 200 and again.json()["status"] == "pending"
    assert storage.get_user_by_email(OTHER_EMAIL)["role"] == "user"


def test_expired_setup_code_is_rejected(storage):
    from jobmatch.core import auth

    auth.reset_throttle()
    _register()
    code = auth.issue_setup_code(storage)
    stored = storage.get_setting(auth.SETUP_CODE_KEY)
    storage.set_setting(auth.SETUP_CODE_KEY, {**stored, "expires_at": "2000-01-01T00:00:00+00:00"})
    response = _apply(_client(), setup_code=code)
    assert response.status_code == 400 and "süresi" in response.json()["detail"]


def test_setup_code_is_not_stored_in_plain_text(storage):
    from jobmatch.core import auth

    code = auth.issue_setup_code(storage)
    stored = storage.get_setting(auth.SETUP_CODE_KEY)
    assert code not in str(stored) and code.replace("-", "") not in str(stored)


def test_apply_can_create_account_with_setup_code(storage):
    from jobmatch.core import auth

    auth.reset_throttle()
    code = auth.issue_setup_code(storage)
    c = _client()
    response = _apply(c, create_account=True, display_name="Sahip", setup_code=code)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["is_owner"] is True


def test_cli_first_admin_becomes_owner(admin_user, storage):
    assert storage.get_user(admin_user["id"])["is_owner"] == 1


def test_existing_admin_becomes_owner_on_migration(storage):
    """Sahip özelliğinden önce oluşturulmuş veritabanı: en eski geliştirici sahip olur."""
    from jobmatch.core import auth

    user = auth.create_user(storage, email=TEST_ADMIN_EMAIL, password=TEST_PASSWORD, role="admin")
    storage.update_user(user["id"], is_owner=0)
    storage.init_schema()
    assert storage.get_user(user["id"])["is_owner"] == 1


# --------------------------------------------------------------------------- #
# Sonraki başvurular: sahip onayı
# --------------------------------------------------------------------------- #
def _owner_client() -> TestClient:
    c = _client()
    response = c.post("/auth/login", json={"email": TEST_ADMIN_EMAIL, "password": TEST_PASSWORD, "admin": True})
    assert response.status_code == 200
    return c


def test_request_waits_for_owner_and_notifies(admin_user, storage):
    _register()
    c = _client()
    pending = _apply(c, note="Kaynakları ben yöneteceğim")
    assert pending.status_code == 200 and pending.json()["status"] == "pending"
    # Başvuru oturum açmaz ve yetki vermez.
    assert c.get("/auth/me").status_code == 401
    login = c.post("/auth/login", json={"email": USER_EMAIL, "password": TEST_PASSWORD, "admin": True})
    assert login.status_code == 403
    # Tekrar başvurmak yeni kayıt açmaz.
    assert _apply(_client()).json()["status"] == "pending"

    owner = _owner_client()
    notes = owner.get("/notifications").json()["items"]
    request_notes = [n for n in notes if n["category"] == "admin_request"]
    assert len(request_notes) == 1 and USER_EMAIL in request_notes[0]["message"]
    assert "Kaynakları ben yöneteceğim" in request_notes[0]["message"]

    listed = owner.get("/admin/admin-requests").json()
    assert [u["email"] for u in listed] == [USER_EMAIL]
    approved = owner.post(f"/admin/admin-requests/{listed[0]['id']}/approve")
    assert approved.status_code == 200 and approved.json()["role"] == "admin"
    assert owner.get("/admin/admin-requests").json() == []

    # Onaydan sonra yönetici girişi çalışır.
    new_admin = _client()
    ok = new_admin.post("/auth/login", json={"email": USER_EMAIL, "password": TEST_PASSWORD, "admin": True})
    assert ok.status_code == 200 and ok.json()["admin_mode"] is True


def test_owner_can_reject(admin_user, storage):
    _register()
    _apply(_client())
    owner = _owner_client()
    uid = storage.get_user_by_email(USER_EMAIL)["id"]
    rejected = owner.post(f"/admin/admin-requests/{uid}/reject")
    assert rejected.status_code == 200
    assert rejected.json()["role"] == "user" and rejected.json()["admin_request"] == "rejected"
    # Reddedilen kullanıcı yeniden başvurabilir.
    assert _apply(_client()).json()["status"] == "pending"


def test_only_owner_approves_and_grants_admin(admin_user, storage):
    from jobmatch.core import auth

    # İkinci yönetici (sahip değil).
    second = auth.create_user(storage, email=OTHER_EMAIL, password=TEST_PASSWORD, role="admin")
    assert not storage.get_user(second["id"])["is_owner"]
    _register()
    _apply(_client())
    uid = storage.get_user_by_email(USER_EMAIL)["id"]

    other = _client()
    other.post("/auth/login", json={"email": OTHER_EMAIL, "password": TEST_PASSWORD, "admin": True})
    assert other.get("/admin/admin-requests").status_code == 200  # görebilir
    assert other.post(f"/admin/admin-requests/{uid}/approve").status_code == 403
    # Rol değişikliğiyle de dolanamaz.
    assert other.patch(f"/admin/users/{uid}", json={"role": "admin"}).status_code == 403
    # Sahibe dokunamaz.
    assert other.patch(f"/admin/users/{admin_user['id']}", json={"is_active": False}).status_code == 400
    assert other.delete(f"/admin/users/{admin_user['id']}").status_code == 400
    assert storage.get_user_by_email(USER_EMAIL)["role"] == "user"


def test_logged_in_user_can_apply_from_account(admin_user, storage):
    c = _register()
    wrong = c.post("/auth/admin/request", json={"password": "yanlis-parola"})
    assert wrong.status_code == 401
    ok = c.post("/auth/admin/request", json={"password": TEST_PASSWORD, "note": "deneme"})
    assert ok.status_code == 200 and ok.json()["status"] == "pending"
    me = c.get("/auth/me").json()
    assert me["admin_request"] == "pending" and me["role"] == "user"


def test_admin_cannot_apply_again(admin_user):
    response = _apply(_client(), TEST_ADMIN_EMAIL)
    assert response.status_code == 400 and "zaten yönetici" in response.json()["detail"]


def test_cli_setup_code_command(storage, capsys):
    from jobmatch import manage

    assert manage.main(["kurulum-kodu"]) == 0
    out = capsys.readouterr().out
    assert "Yönetici kurulum kodu:" in out


def test_new_applicant_sets_own_password_and_logs_in_after_owner_approval(admin_user, storage):
    """Yeni hesapla başvuran kendi parolasını belirler; sahip onaylayınca o parolayla yönetici girer."""
    own_password = "Basvuran-Parola-42"
    c = _client()
    applied = c.post(
        "/auth/admin/apply",
        json={
            "email": OTHER_EMAIL,
            "password": own_password,
            "create_account": True,
            "display_name": "Demo Başvuran",
            "note": "Destek ekibindeyim",
        },
    )
    assert applied.status_code == 200 and applied.json()["status"] == "pending"
    # Onaydan önce yönetici girişi reddedilir.
    early = _client().post("/auth/login", json={"email": OTHER_EMAIL, "password": own_password, "admin": True})
    assert early.status_code == 403

    owner = _owner_client()
    notes = [n for n in owner.get("/notifications").json()["items"] if n["category"] == "admin_request"]
    assert notes and OTHER_EMAIL in notes[0]["message"]
    uid = storage.get_user_by_email(OTHER_EMAIL)["id"]
    assert owner.post(f"/admin/admin-requests/{uid}/approve").status_code == 200

    # Onaydan sonra kendi belirlediği parolayla giriş: yönetici modu doğrudan açılır.
    new_admin = _client()
    ok = new_admin.post("/auth/login", json={"email": OTHER_EMAIL, "password": own_password, "admin": True})
    assert ok.status_code == 200 and ok.json()["admin_mode"] is True
    assert new_admin.get("/admin/overview").status_code == 200
    # Normal girişle de yönetici modu açılır; parola ikinci kez sorulmaz.
    plain = _client()
    assert plain.post("/auth/login", json={"email": OTHER_EMAIL, "password": own_password}).json()["admin_mode"] is True


def test_apply_without_account_explains_new_account_tab(admin_user):
    response = _apply(_client(), email="hesabi-yok@example.test")
    assert response.status_code == 404
    assert "Yeni hesapla başvur" in response.json()["detail"]
