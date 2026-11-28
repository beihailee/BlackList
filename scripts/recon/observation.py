"""Shared I/O for append-only observations outside the pinned study."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import ssl
import sys
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]

try:  # 采集脚本统一从仓库根 .env 读取端点与密钥；已导出的环境变量优先
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - python-dotenv 是 requirements 依赖
    pass
else:
    load_dotenv(ROOT / ".env")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def number(raw):
    return int(raw, 16) if isinstance(raw, str) and raw.startswith("0x") else int(raw)


def address(raw):
    value = raw.lower().removeprefix("0x")
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Invalid 20-byte hexadecimal address")
    return "0x" + value


def json_file(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _atomic(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            write(stream)
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def write_csv(path, fields, rows):
    def write(stream):
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    _atomic(path, write)


def write_json(path, value):
    def write(stream):
        json.dump(value, stream, indent=2, sort_keys=True, ensure_ascii=False)
        stream.write("\n")
    _atomic(path, write)


class Http:
    def __init__(self, url, headers=None):
        self.url = url.rstrip("/")
        self.host = urlsplit(url).hostname
        if not self.host or urlsplit(url).scheme not in {"http", "https"}:
            raise ValueError("HTTP(S) endpoint required")
        self.context = ssl.create_default_context()
        mac_ca = Path("/etc/ssl/cert.pem")
        if sys.platform == "darwin" and not os.getenv("SSL_CERT_FILE") and mac_ca.is_file():
            self.context.load_verify_locations(cafile=str(mac_ca))
        self.headers = {"Accept": "application/json", "Content-Type": "application/json",
                        "User-Agent": "BlackListResearch/1.0", **(headers or {})}

    def request(self, path="", payload=None):
        request = Request(self.url + path, None if payload is None else json.dumps(payload).encode(), self.headers)
        for attempt in range(4):
            try:
                with urlopen(request, timeout=25, context=self.context) as response:
                    return json.load(response)
            except HTTPError as exc:
                if attempt == 3 or exc.code not in {429, 500, 502, 503, 504}:
                    raise RuntimeError(f"{self.host}: HTTP {exc.code}") from None
                delay = exc.headers.get("Retry-After", "")
                sleep(min(30, int(delay)) if delay.isdecimal() else 2 ** attempt)
            except (URLError, TimeoutError, ssl.SSLError, json.JSONDecodeError) as exc:
                if isinstance(getattr(exc, "reason", exc), ssl.SSLCertVerificationError):
                    raise RuntimeError(f"{self.host}: certificate verification failed; check SSL_CERT_FILE") from None
                if attempt == 3:
                    raise RuntimeError(f"{self.host}: network or response failure") from None
                sleep(2 ** attempt)

    def rpc(self, method, params):
        response = self.request(payload={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if response.get("result") is None:
            code = response.get("error", {}).get("code", "missing result")
            raise RuntimeError(f"{self.host}: {method} failed ({code})")
        return response["result"]

# --- 分析层时间戳：generated_at_utc（首次生成）/ refreshed_at_utc（重算）/ data_as_of_utc（数据截至） ---
STAMP_FIELDS = ("generated_at_utc", "refreshed_at_utc", "data_as_of_utc")


def parse_time(value):
    """Parse ISO-8601, epoch seconds or epoch milliseconds (TronGrid/TRON)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            number = int(text)
        except ValueError:
            return None
        parsed = datetime.fromtimestamp(number / 1000 if number > 10**11 else number, tz=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def iso_time(value):
    parsed = parse_time(value)
    return parsed.isoformat(timespec="seconds") if parsed else None


def previous_generated_at(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict):
        value = data.get("generated_at_utc")
        if value:
            return str(value)
    return None


def stamps(path, data_as_of_utc, now=None, by_chain=None):
    """Refresh keeps ``generated_at_utc``; ``refreshed_at_utc`` records the re-run."""
    now = now or utc_now()
    result = {
        "generated_at_utc": previous_generated_at(path) or now,
        "refreshed_at_utc": now,
        "data_as_of_utc": data_as_of_utc,
    }
    if by_chain:
        result["data_as_of_by_chain"] = dict(sorted(by_chain.items()))
    return result


def max_time_in_csv(path, columns):
    best = None
    if not Path(path).is_file():
        return None
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            for column in columns:
                parsed = parse_time(row.get(column))
                if parsed and (best is None or parsed > best):
                    best = parsed
    return best.isoformat(timespec="seconds") if best else None


def min_time(*values):
    parsed = [item for item in (parse_time(value) for value in values) if item]
    return min(parsed).isoformat(timespec="seconds") if parsed else None
