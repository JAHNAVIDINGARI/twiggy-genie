"""Forgotten passwords: the emailed link, and everything that must not work."""

import re
import time
from uuid import uuid4

import httpx2
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services import email
from tests.conftest import FAKE_DATABASE_URL

integration = pytest.mark.integration


@pytest.fixture
def inbox(live_app, monkeypatch):
    """Emails that would have been sent, as (address, text)."""
    sent = []

    async def send(settings, to, subject, text):
        sent.append((to, text))

    monkeypatch.setattr(email, "send", send)
    settings = live_app.state.settings
    before = (settings.email_api_key, settings.cors_origins)
    object.__setattr__(settings, "email_api_key", "set")
    object.__setattr__(settings, "cors_origins", ("https://web.example.com",))
    yield sent
    object.__setattr__(settings, "email_api_key", before[0])
    object.__setattr__(settings, "cors_origins", before[1])


@pytest.fixture
def post(live_url):
    return lambda path, **body: httpx2.post(f"{live_url}/api/auth/{path}", json=body)


def new_account(post):
    address = f"{uuid4().hex}@example.com"
    token = post("register", email=address, password="old password").json()["token"]
    return address, token


def token_from(inbox):
    deadline = time.monotonic() + 5
    while not inbox and time.monotonic() < deadline:
        time.sleep(0.02)
    return re.search(r"https://web\.example\.com/reset#token=(\S+)", inbox[-1][1])[1]


@integration
def test_reset_link_changes_the_password_once(post, inbox, live_url):
    address, old_login = new_account(post)
    assert post("forgot-password", email=f" {address.upper()} ").status_code == 202
    token = token_from(inbox)
    assert inbox[0][0] == address

    assert post("reset-password", token=token, password="short").status_code == 422
    done = post("reset-password", token=token, password="new password")
    assert done.status_code == 200
    again = post("reset-password", token=token, password="third password")
    assert (again.status_code, again.json()["error"]["code"]) == (400, "INVALID_RESET_LINK")

    assert post("login", email=address, password="old password").status_code == 401
    assert post("login", email=address, password="new password").status_code == 200
    for login, status in ((old_login, 401), (done.json()["token"], 200)):
        headers = {"Authorization": f"Bearer {login}"}
        assert httpx2.get(f"{live_url}/api/me", headers=headers).status_code == status


@integration
def test_unknown_emails_get_the_same_answer(post, inbox):
    address, _ = new_account(post)
    known = post("forgot-password", email=address)
    unknown = post("forgot-password", email=f"{uuid4().hex}@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    token_from(inbox)
    assert [to for to, _ in inbox] == [address]


@integration
def test_login_and_reset_tokens_are_not_interchangeable(post, inbox, live_url):
    address, login = new_account(post)
    post("forgot-password", email=address)
    headers = {"Authorization": f"Bearer {token_from(inbox)}"}
    assert httpx2.get(f"{live_url}/api/me", headers=headers).status_code == 401
    for wrong in (login, "nonsense"):
        assert post("reset-password", token=wrong, password="new password").status_code == 400


@integration
def test_expired_links_are_refused(post, inbox, live_app, monkeypatch):
    address, _ = new_account(post)
    settings = live_app.state.settings
    before = settings.password_reset_ttl_seconds
    object.__setattr__(settings, "password_reset_ttl_seconds", -1)
    try:
        post("forgot-password", email=address)
    finally:
        object.__setattr__(settings, "password_reset_ttl_seconds", before)
    response = post("reset-password", token=token_from(inbox), password="new password")
    assert response.json()["error"]["code"] == "INVALID_RESET_LINK"


@integration
def test_an_inbox_cannot_be_flooded(post, inbox):
    address, _ = new_account(post)
    statuses = [post("forgot-password", email=address).status_code for _ in range(5)]
    # The count restarts each hour, which can happen during this test.
    assert 429 in statuses and statuses[0] == 202


@integration
def test_without_email_settings_the_user_is_told(post):
    response = post("forgot-password", email="asha@example.com")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "EMAIL_NOT_CONFIGURED")


def test_email_settings_belong_together():
    with pytest.raises(ValidationError, match="must be set together"):
        Settings(database_url=FAKE_DATABASE_URL, email_api_key="key")


@pytest.mark.anyio
async def test_message_to_the_email_service(monkeypatch, caplog):
    requests = []

    def answer(request):
        requests.append(request)
        return httpx2.Response(201 if len(requests) == 1 else 401)

    real = httpx2.AsyncClient
    monkeypatch.setattr(
        email.httpx2,
        "AsyncClient",
        lambda **options: real(transport=httpx2.MockTransport(answer), **options),
    )
    settings = Settings(email_api_key="secret-key", email_from="genie@example.com")
    for _ in range(2):  # The second is refused, which must not raise.
        await email.send(settings, "asha@example.com", "Hello", "Text")
    assert requests[0].headers["api-key"] == "secret-key"
    assert b'"asha@example.com"' in requests[0].content
    assert "Email was refused" in caplog.text
    assert "secret-key" not in caplog.text and "asha@example.com" not in caplog.text


@integration
def test_changing_the_password_needs_the_current_one(post, live_url):
    address, login = new_account(post)
    url = f"{live_url}/api/auth/change-password"
    headers = {"Authorization": f"Bearer {login}"}

    def change(current, new, headers=headers):
        body = {"current_password": current, "new_password": new}
        return httpx2.post(url, json=body, headers=headers)

    assert change("old password", "new password", {}).status_code == 401
    wrong = change("a wrong guess", "new password")
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (400, "WRONG_PASSWORD")
    assert change("old password", "short").status_code == 422
    done = change("old password", "new password")
    assert done.status_code == 200
    assert post("login", email=address, password="old password").status_code == 401
    assert post("login", email=address, password="new password").status_code == 200
    for token, status in ((login, 401), (done.json()["token"], 200)):
        me = httpx2.get(f"{live_url}/api/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == status

    guest = httpx2.post(f"{live_url}/api/eval/token").json()["token"]
    refused = change("anything", "new password", {"Authorization": f"Bearer {guest}"})
    assert refused.json()["error"]["code"] == "NO_PASSWORD"


@integration
def test_new_accounts_start_with_a_budget(post, live_url):
    _, login = new_account(post)
    me = httpx2.get(f"{live_url}/api/me", headers={"Authorization": f"Bearer {login}"})
    assert me.json()["budget"] == 500
