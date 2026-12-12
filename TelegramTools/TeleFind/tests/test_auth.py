from typing import cast

import pytest
from telethon import TelegramClient, errors
from telethon.tl import types

from app.auth import BrowserLogin


class LoginClient:
    flood_sleep_threshold = 60

    def __init__(self, two_step: bool) -> None:
        self.two_step = two_step
        self.sent = ""
        self.closed = False

    async def connect(self) -> None:
        pass

    async def disconnect(self) -> None:
        self.closed = True

    async def get_me(self) -> None:
        return None

    async def send_code_request(self, phone: str) -> None:
        self.sent = phone

    async def sign_in(self, *, phone: str = "", code: str = "", password: str = "") -> types.User:
        if code == "11111":
            raise errors.PhoneCodeInvalidError(None)
        if code == "99999":
            raise errors.PhoneCodeExpiredError(None)
        if self.two_step and not password:
            raise errors.SessionPasswordNeededError(None)
        return types.User(id=42)


@pytest.mark.parametrize("two_step", [False, True])
async def test_phone_login(two_step: bool) -> None:
    fake = LoginClient(two_step)
    login = BrowserLogin(lambda: cast(TelegramClient, fake))
    activated = []

    def activate(client: TelegramClient, user_id: int) -> None:
        activated.append((client, user_id))

    result = await login.process("phone", {"phone": "+1 (555) 123-4567"}, activate)
    assert result["step"] == "code"
    assert fake.sent == "+15551234567"
    with pytest.raises(ValueError, match="Start sign-in again"):
        await login.process("code", {"attempt": "wrong", "code": "12345"}, activate)
    data = {"attempt": result["attempt"], "code": "12345"}
    result = await login.process("code", data, activate)
    if two_step:
        assert result["step"] == "password"
        result = await login.process(
            "password", {"attempt": result["attempt"], "password": "test password"}, activate
        )
    assert result == {"step": "connected"}
    assert activated == [(fake, 42)]
    assert not fake.closed
    assert fake.flood_sleep_threshold == 60


async def test_code_retry_and_expiry() -> None:
    fake = LoginClient(False)
    login = BrowserLogin(lambda: cast(TelegramClient, fake))

    def unexpected_login(client: TelegramClient, user_id: int) -> None:
        pytest.fail("An invalid code authorized the account")

    result = await login.process("phone", {"phone": "+15551234567"}, unexpected_login)
    attempt = result["attempt"]
    with pytest.raises(ValueError, match="rejected that code"):
        await login.process("code", {"attempt": attempt, "code": "11111"}, unexpected_login)
    assert not fake.closed
    expired = await login.process("code", {"attempt": attempt, "code": "99999"}, unexpected_login)
    assert expired["step"] == "phone"
    assert fake.closed
