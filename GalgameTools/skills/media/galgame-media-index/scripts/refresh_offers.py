from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import normalize
from urllib.parse import urlsplit

from build_index import build, refresh_key
from site_review import group_review
from index_layout import DEFAULT_PORT, combined_index_scope, relative_path
from offer_check import apply_check, browser_checks, yen
from offer_links import listing, offer_targets

JOB_PATH = re.compile(r"/jobs/([a-f0-9]{32})(/cancel)?")


def result_fields(row: dict) -> dict:
    return {k: row.get(k) for k in ("status", "price", "shipping", "saleType")}


def normalized_shipping(value):
    if not isinstance(value, str):
        return value
    text = normalize("NFKC", value).strip()
    if text in {"送料無料", "送料込み", "包邮", "免运费"}:
        return 0
    amount = re.sub(r"^(?:送料|运费)\s*:?\s*", "", text)
    if amount.endswith("円") or re.match(r"(?:JPY|JP¥|¥)", amount, re.I):
        price = yen(amount)
        if price is not None:
            return price
    return text


def result_changed(before: dict, after: dict) -> bool:
    return (any(before[field] != after[field] for field in ("status", "price", "saleType")) or
            normalized_shipping(before["shipping"]) != normalized_shipping(after["shipping"]))


def refresh_scope(data):
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("Invalid combined index")
    scope = combined_index_scope(data.get("title"))
    if not scope or data.get("combined") is not True or data.get("refreshEnabled") is not True:
        raise ValueError("Expected a refresh-enabled combined index")
    return scope


class RefreshServer(ThreadingHTTPServer):
    def __init__(self, root: Path, port: int, sources=()):
        self.root = root.resolve(strict=True)
        # Only the local operator can override a source. Requests contain an index title.
        self.sources = {}
        for path in sources:
            source = path.resolve(strict=True)
            scope = refresh_scope(json.loads(source.read_bytes()))
            if scope in self.sources:
                raise ValueError(f"Duplicate index source for {scope}")
            self.sources[scope] = source
        self.key = refresh_key(self.root)
        self.jobs = {}
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", port), RefreshHandler)
        self.host_header = f"127.0.0.1:{self.server_port}"

    def source_for(self, scope):
        if scope in self.sources:
            return self.sources[scope]
        path = self.root / relative_path("combinedJson", scope=scope)
        if not path.resolve().is_relative_to(self.root):
            raise ValueError("Index data outside root requires an explicit source")
        return path

    def select(self, payload: dict) -> tuple[Path, dict]:
        index, ids, urls = (payload.get(k) for k in ("index", "ids", "urls"))
        scope = combined_index_scope(index)
        if not scope:
            raise ValueError
        if not isinstance(ids, list) or not ids or len(ids) > 5000 or not all(isinstance(i, str) for i in ids):
            raise ValueError
        if not isinstance(urls, list) or not urls or len(urls) > 5000 or not all(isinstance(u, str) and listing(u) for u in urls):
            raise ValueError
        source = self.source_for(scope)
        data = json.loads(source.read_bytes())
        if refresh_scope(data) != scope:
            raise ValueError("Index title and source do not match")
        selected, links = set(ids), set(urls)
        targets = {}
        for entry in data["entries"]:
            if entry["id"] in selected:
                rows = {u: matches for u, matches in offer_targets(entry).items() if u in links}
                if rows:
                    targets[entry["id"]] = rows
        return source, targets

    def run(self, job: dict, source: Path, targets: dict) -> None:
        urls = list(dict.fromkeys(url for rows in targets.values() for url in rows))
        results = {}
        pauses = {}
        deferred = 0
        try:
            with browser_checks() as check:
                for url in urls:
                    with self.lock:
                        if job["cancel"]:
                            break
                        site = urlsplit(url).hostname
                        pause = pauses.get(site)
                        if pause is not None:
                            pause["deferred"] += 1
                            deferred += 1
                            job.update(deferred=deferred, current=None)
                            continue
                        job["current"] = url
                    result = results[url] = check(url)
                    if result.access_limited:
                        pauses[site] = {"url": url, "note": result.note, "deferred": 0}
                    with self.lock:
                        job["done"] += 1
                        job["confirmed"] += bool(result.status)
            with self.lock:
                job.update(state="saving", current=None)
            updates, outcomes, skipped = self.merge(source, targets, results)
            with self.lock:
                job.update(
                    state="cancelled" if len(results) + deferred < len(urls) else "done",
                    updates=updates, outcomes=outcomes, skipped=skipped,
                    pauses=list(pauses.values()), deferred=deferred,
                )
        except Exception as error:
            with self.lock:
                job.update(state="error", message="確認または保存に失敗しました。Chromeが起動できることと、索引の保存先に書き込めることを確認してください。")
            print(f"{type(error).__name__}: {error}", flush=True)

    def merge(self, source: Path, targets: dict, results: dict) -> tuple[dict, list, int]:
        before = source.read_bytes()
        data = json.loads(before)
        if self.source_for(refresh_scope(data)) != source:
            raise ValueError("Index scope changed during refresh")
        changed_entries, outcomes = {}, {}
        skipped = 0
        entries_by_id = {entry["id"]: entry for entry in data["entries"]}
        for entry_id, selected in targets.items():
            entry = entries_by_id.get(entry_id)
            selection = offer_targets(entry) if entry else {}
            for url, snapshots in selected.items():
                result = results.get(url)
                if not result:
                    continue
                # Consume each unchanged (store, row) pair at most once, even after reordering.
                candidates = selection.get(url, [])
                for snapshot in snapshots:
                    try:
                        index = candidates.index(snapshot)
                    except ValueError:
                        skipped += 1
                        continue
                    _, row = candidates.pop(index)
                    _, previous = snapshot
                    current = apply_check(row, result)
                    previous_fields = result_fields(previous)
                    current_fields = result_fields(current)
                    changed = bool(result.status) and result_changed(previous_fields, current_fields)
                    outcome = outcomes.get(url)
                    if changed or not outcome:
                        outcomes[url] = {
                            "url": url, "title": entry["title"], "status": result.status,
                            "changed": changed, "before": previous_fields, "after": current_fields,
                            "note": result.note, "accessLimited": result.access_limited,
                        }
                    row.clear()
                    row.update(current)
                    changed_entries[entry_id] = entry
        updates = {key: {"offers": entry["offers"], "review": group_review(data, entry, "offers")}
                   for key, entry in changed_entries.items()}
        if updates:
            self.publish(source, before, data)
        return updates, list(outcomes.values()), skipped

    def publish(self, source: Path, before: bytes, data: dict) -> None:
        temporary = None
        try:
            with NamedTemporaryFile("w", encoding="utf8", dir=source.parent, delete=False) as file:
                temporary = Path(file.name)
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.write("\n")
            if source.read_bytes() != before:
                raise RuntimeError("索引が別の操作で更新されました。")
            build(temporary, self.root)
            try:
                if source.read_bytes() != before:
                    raise RuntimeError("索引が別の操作で更新されました。")
                os.replace(temporary, source)
            except (OSError, RuntimeError):
                build(source, self.root)
                raise
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)


class RefreshHandler(BaseHTTPRequestHandler):
    server: RefreshServer

    def valid_host(self) -> bool:
        return self.headers.get("Host") == self.server.host_header

    def authorized(self) -> bool:
        provided = self.headers.get("X-Media-Index", "")
        return self.valid_host() and self.headers.get("Origin") == "null" and hmac.compare_digest(provided.encode(), self.server.key.encode())

    def reply(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.headers.get("Origin") == "null" and self.valid_host():
            self.send_header("Access-Control-Allow-Origin", "null")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        if not self.valid_host() or self.headers.get("Origin") != "null":
            return self.reply({}, 403)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "null")
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Media-Index")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if self.valid_host() and path == "/health":
            return self.reply({"service": "media-index-offers", "version": 4})
        if not self.authorized():
            return self.reply({}, 403)
        match = JOB_PATH.fullmatch(path)
        with self.server.lock:
            job = self.server.jobs.get(match[1]) if match and not match[2] else None
            payload = dict(job) if job else {}
        self.reply(payload, 200 if job else 404)

    def do_POST(self) -> None:
        if not self.authorized() or self.headers.get_content_type() != "application/json":
            return self.reply({}, 403)
        path = urlsplit(self.path).path
        match = JOB_PATH.fullmatch(path)
        if match and match[2]:
            with self.server.lock:
                job = self.server.jobs.get(match[1])
                if job and job["state"] == "running":
                    job["cancel"] = True
            return self.reply({}, 200 if job else 404)
        if path != "/jobs":
            return self.reply({}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1048576:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError
            source, targets = self.server.select(payload)
            if not targets:
                raise ValueError
        except (ValueError, OSError, TypeError, KeyError, AttributeError):
            return self.reply({"message": "選択した範囲に確認対象の商品リンクがありません。"}, 400)
        with self.server.lock:
            active = next((job for job in self.server.jobs.values() if job["state"] in {"running", "saving"}), None)
            if not active:
                while len(self.server.jobs) >= 10:
                    self.server.jobs.pop(next(iter(self.server.jobs)))
                id = uuid.uuid4().hex
                count = len({url for rows in targets.values() for url in rows})
                job = {
                    "id": id, "index": payload["index"], "state": "running",
                    "total": count, "done": 0, "confirmed": 0, "cancel": False,
                }
                self.server.jobs[id] = job
        if active:
            return self.reply({"message": "別の確認を実行中です。終了してからもう一度お試しください。"}, 409)
        threading.Thread(target=self.server.run, args=(job, source, targets), daemon=True).start()
        self.reply({"id": id}, 202)

    def log_message(self, format, *args):
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="メディア一覧の販売状況確認ツール")
    parser.add_argument("index_folder", type=Path)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--source", type=Path, action="append", default=[],
                        help="Explicit combined JSON source, once per collection scope")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    try:
        server = RefreshServer(args.index_folder, args.port, args.source)
    except (ValueError, OSError, AttributeError) as error:
        parser.error(str(error))
    with server:
        print(f"販売状況の確認ツールを起動しました  http://{server.host_header}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
