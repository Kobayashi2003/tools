import asyncio
import re
import secrets
import time
from collections.abc import Callable

from telethon import TelegramClient, errors
from telethon.tl import types

from .telegram import client_for_account, disconnect


class BrowserLogin:
    def __init__(self, factory: Callable[[], TelegramClient] = client_for_account) -> None:
        self._factory = factory
        self._lock = asyncio.Lock()
        self._client: TelegramClient | None = None
        self._attempt = ""
        self._phone = ""
        self._expires = 0.0
        self._step = "phone"
        self._connected = False
        self._flood_threshold = 0

    async def close(self) -> None:
        client, self._client = self._client, None
        self._attempt = ""
        self._phone = ""
        if client:
            await disconnect(client)

    async def process(
        self, step: str, data: dict, activate: Callable[[TelegramClient, int], None]
    ) -> dict:
        async with self._lock:
            if self._connected:
                raise ValueError("This workspace is already connected.")
            if step == "cancel":
                if self._attempt and data.get("attempt") == self._attempt:
                    await self.close()
                return {}
            if step == "phone":
                if self._client and time.monotonic() < self._expires:
                    raise ValueError(
                        "A sign-in is already in progress. Finish it or start over there."
                    )
                await self.close()
                phone = re.sub(r"[\s()\-]", "", str(data.get("phone", "")).strip())
                if not re.fullmatch(r"\+[1-9][0-9]{5,14}", phone):
                    raise ValueError("Enter a phone number starting with + and your country code.")
                self._client = self._factory()
                self._flood_threshold = self._client.flood_sleep_threshold
                self._client.flood_sleep_threshold = 0
                self._phone = phone
                self._attempt = secrets.token_urlsafe(24)
                self._expires = time.monotonic() + 600
                self._step = "code"
            elif not self._attempt or data.get("attempt") != self._attempt or step != self._step:
                raise ValueError("Start sign-in again to request a new code.")
            elif time.monotonic() >= self._expires:
                await self.close()
                return {"step": "phone", "error": "Sign-in expired. Request a new code."}

            client = self._client
            assert client is not None
            try:
                async with asyncio.timeout(40):
                    if step == "phone":
                        await client.connect()
                        # A saved session can exist if the previous process stopped during setup.
                        existing = await client.get_me()
                        if existing is not None:
                            self._step = "resume"
                            return {"step": "resume", "attempt": self._attempt}
                        await client.send_code_request(self._phone)
                        return {"step": "code", "attempt": self._attempt}
                    if step == "resume":
                        user = await client.get_me()
                    elif step == "code":
                        code = str(data.get("code", "")).strip()
                        if not re.fullmatch(r"[0-9]{4,10}", code):
                            raise ValueError("Enter the numeric code from Telegram.")
                        user = await client.sign_in(phone=self._phone, code=code)
                    elif step == "password":
                        password = data.get("password")
                        if not isinstance(password, str) or not password:
                            raise ValueError("Enter your Telegram two-step verification password.")
                        user = await client.sign_in(password=password)
                    else:
                        raise ValueError("Unknown sign-in step.")
                    if not isinstance(user, types.User) or user.bot:
                        await self.close()
                        raise ValueError("A personal Telegram account is required.")
                    client.flood_sleep_threshold = self._flood_threshold
                    activate(client, user.id)
                    self._client = None
                    self._connected = True
                    self._attempt = ""
                    self._phone = ""
                    return {"step": "connected"}
            except errors.SessionPasswordNeededError:
                self._step = "password"
                return {"step": "password", "attempt": self._attempt}
            except errors.PhoneCodeInvalidError:
                raise ValueError(
                    "Telegram rejected that code. Check the latest code and try again."
                ) from None
            except errors.PhoneCodeExpiredError:
                await self.close()
                return {"step": "phone", "error": "The code expired. Request a new code."}
            except errors.PasswordHashInvalidError:
                raise ValueError("Telegram rejected that password. Try again.") from None
            except errors.PhoneNumberInvalidError:
                await self.close()
                raise ValueError(
                    "Telegram rejected that phone number. Check the country code."
                ) from None
            except errors.FloodWaitError as exc:
                await self.close()
                return {
                    "step": "phone",
                    "error": f"Telegram asked you to wait {exc.seconds} seconds before trying again.",
                }
            except errors.ApiIdInvalidError, errors.ApiIdPublishedFloodError:
                await self.close()
                raise ValueError(
                    "Telegram rejected the application credentials. Check the API ID and hash in .env."
                ) from None
            except TimeoutError, OSError:
                if step == "phone":
                    await self.close()
                raise ValueError(
                    "Could not reach Telegram. Check your network or proxy and try again."
                ) from None
            except BaseException:
                if step == "phone":
                    await self.close()
                raise
