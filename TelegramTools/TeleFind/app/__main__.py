import argparse
import asyncio
import webbrowser

from aiohttp import web
from telethon.errors import UnauthorizedError

from .config import DOWNLOADS, INDEX, ROOT, STATE
from .demo import Demo, seed
from .downloads import Downloads
from .server import Server
from .store import Store
from .telegram import Telegram, client_for_account, credentials, disconnect, login


async def serve(mode: str, browser: bool, managed: bool = False) -> None:
    account = STATE / "account"
    demo = mode == "demo"
    profile = (
        "demo"
        if demo
        else account.read_text(encoding="ascii").strip()
        if account.exists()
        else "setup"
    )
    if not demo and profile != "setup" and not profile.isdigit():
        raise ValueError("Invalid account. Run the login command again.")
    port = 21001 if demo else 21000
    store = None
    client = None
    try:
        status = (
            "Demo" if demo else "Offline" if mode == "offline" and profile != "setup" else "Setup"
        )
        if mode == "serve" and profile != "setup" and credentials():
            client = client_for_account()
            await client.connect()
            try:
                user = await client.get_me()
            except UnauthorizedError:
                user = None
            if user and str(getattr(user, "id", None)) == profile:
                status = "Connected"
            else:
                await disconnect(client)
                client = None
        if status == "Setup":
            profile = "setup"
        store = Store(INDEX / profile / "messages.db", STATE / profile / "library.db")
        if demo:
            seed(store)
        telegram = Telegram(client, store) if client else None
        downloads = Downloads(store, DOWNLOADS / profile, Demo() if demo else telegram)
        server = Server(store, downloads, telegram, status)
        runner = web.AppRunner(server.application(port), access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "127.0.0.1", port).start()
            url = f"http://127.0.0.1:{port}/"
            print(f"TeleFind | {status} | {url}", flush=True)
            if browser:
                webbrowser.open(url)
            if managed:
                while (ROOT / ".running.json").exists():
                    await asyncio.sleep(0.4)
            else:
                await asyncio.Event().wait()
        finally:
            await runner.cleanup()
    finally:
        if client:
            await disconnect(client)
        if store:
            store.db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Telegram search and downloads")
    parser.add_argument(
        "mode", choices=["serve", "login", "demo", "offline"], nargs="?", default="serve"
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--managed", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    try:
        asyncio.run(
            login()
            if options.mode == "login"
            else serve(options.mode, not options.no_browser, options.managed)
        )
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
