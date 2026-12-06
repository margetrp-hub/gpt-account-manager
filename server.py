from __future__ import annotations

import argparse
import base64
import concurrent.futures
import hashlib
import http.cookiejar
import email as email_lib
import html
import io
import imaplib
import ipaddress
import json
import os
import poplib
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import webbrowser
import contextlib
import http.client
import inspect
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from email.header import decode_header
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from mail_providers import (
    classify_mail_fetch_error as provider_classify_mail_fetch_error,
    infer_generic_mail_config as provider_infer_generic_mail_config,
    microsoft_provider_sequence as provider_microsoft_provider_sequence,
    normalize_generic_mail_mode as provider_normalize_generic_mail_mode,
    run_mail_fetch_jobs as provider_run_mail_fetch_jobs,
)
from refresh_state_machine import (
    is_terminal_refresh_state,
    normalize_refresh_state,
    refresh_state_from_step,
    refresh_status_for_state,
)
from storage.account_store import (
    load_accounts as storage_load_accounts_map,
    load_generic_accounts as storage_load_generic_accounts_map,
    load_temp_addresses as storage_load_temp_addresses_map,
    save_accounts as storage_save_accounts_map,
    save_generic_accounts as storage_save_generic_accounts_map,
    save_temp_addresses as storage_save_temp_addresses_map,
)
from storage.activity_store import (
    append_login_history_entry as storage_append_login_history_entry,
    append_refresh_result as storage_append_refresh_result,
    load_login_history as storage_load_login_history_rows,
    load_refresh_results as storage_load_refresh_result_rows,
    save_login_history as storage_save_login_history_rows,
    save_refresh_results as storage_save_refresh_result_rows,
)
from storage.message_store import (
    load_messages as storage_load_messages_rows,
    message_key as storage_message_key,
    save_messages as storage_save_messages_rows,
    upsert_messages as storage_upsert_messages_rows,
)
from storage.login_job_store import (
    load_login_jobs as storage_load_login_jobs,
    upsert_login_job as storage_upsert_login_job,
)
from storage.workspace import (
    file_item_count as storage_file_item_count,
    load_json_file as storage_load_json_file,
    normalize_workspace_id as storage_normalize_workspace_id,
    parse_workspace_id as storage_parse_workspace_id,
    workspace_counts as storage_workspace_counts,
    workspace_dir as storage_workspace_dir,
    workspace_file as storage_workspace_file,
    write_json_file as storage_write_json_file,
)
from storage.file_lock import locked_path as storage_locked_path
from dashboard_stats import (
    dashboard_message_recipient as build_dashboard_message_recipient,
    dashboard_stats_response as build_dashboard_stats_response,
)
from cpa_http_handlers import CpaHttpHandlers
from http_handlers import HttpHandlers
from cpa_client import CpaClient
from refresh_lifecycle_service import RefreshLifecycleService
from message_query_service import MessageQueryService
from mail_fetch_service import MailFetchService
from mailbox_workspace_service import MailboxWorkspaceService
from workspace_state import WorkspaceState
from workspace_views import WorkspaceViews, json_row_fallback_key


class RequestHandled(BaseException):
    pass


def normalize_base_url(value: str) -> str:
    clean = str(value or "").strip()
    if clean and not re.match(r"^https?://", clean, flags=re.I):
        clean = f"https://{clean}"
    return clean.rstrip("/")


def normalize_cpa_base_url(value: str) -> str:
    clean = normalize_base_url(value)
    if not clean:
        return ""
    parsed = urllib.parse.urlparse(clean)
    if not parsed.scheme or not parsed.netloc:
        return clean
    path = parsed.path or ""
    if path in {"", "/"}:
        return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))
    if "management.html" in path or path.startswith("/management"):
        return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))
    return clean


BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
STATIC_DIR = BUNDLE_ROOT / "static"
DATA_DIR = ROOT / "data"
WORKSPACES_DIR = DATA_DIR / "workspaces"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
MESSAGES_FILE = DATA_DIR / "messages.json"
TEMP_ADDRESSES_FILE = DATA_DIR / "temp_addresses.json"
GENERIC_ACCOUNTS_FILE = DATA_DIR / "generic_accounts.json"
REFRESH_RESULTS_FILE = DATA_DIR / "refresh_results.json"
LOGIN_HISTORY_FILE = DATA_DIR / "login_history.json"
LOGIN_DEBUG_DIR = DATA_DIR / "login_debug"
PACKAGE_FILE = BUNDLE_ROOT / "package.json"


def load_app_version() -> str:
    env_version = (os.environ.get("GPT_ACCOUNT_MANAGER_VERSION") or os.environ.get("APP_VERSION") or "").strip()
    if env_version:
        return env_version
    try:
        payload = json.loads(PACKAGE_FILE.read_text(encoding="utf-8"))
        version = str(payload.get("version") or "").strip()
        if version:
            return version
    except Exception:
        pass
    return "0.0.0"


APP_VERSION = load_app_version()

DEFAULT_HOST = os.environ.get("MAIL_PICKUP_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("MAIL_PICKUP_PORT", "8765"))


def detect_deploy_mode() -> str:
    explicit = os.environ.get("GPT_ACCOUNT_MANAGER_DEPLOY_MODE", "").strip().lower()
    if explicit in {"local", "server"}:
        return explicit
    if getattr(sys, "frozen", False):
        return "local"
    host = (os.environ.get("MAIL_PICKUP_HOST") or DEFAULT_HOST or "").strip().lower()
    if host in {"", "127.0.0.1", "localhost", "::1"}:
        return "local"
    return "server"
PUBLIC_APP_TITLE = (os.environ.get("GPT_ACCOUNT_MANAGER_APP_TITLE") or os.environ.get("CTGPTM_APP_TITLE", "GPT账号管理助手")).strip()
ANNOUNCEMENT_TEXT = os.environ.get("GPT_ACCOUNT_MANAGER_ANNOUNCEMENT", "").strip()
PORTABLE_DOWNLOAD_URL = (
    os.environ.get("GPT_ACCOUNT_MANAGER_PORTABLE_URL", "").strip()
    or "https://github.com/margetrp-hub/gpt-account-manager/releases/latest"
)
EXTRA_CORS_ORIGINS = {
    item.strip().rstrip("/")
    for item in os.environ.get("MAIL_PICKUP_CORS_ORIGINS", "").split(",")
    if item.strip()
}
LOCAL_ENGINE_CAPABILITIES = [
    "graph",
    "imap",
    "pop3",
    "temp",
    "icloud-api",
    "external-api",
    "cloudmail",
    "cpa",
    "refresh",
    "phone",
    "subscription",
    "converter",
    "pool-push",
    "mail-provision",
    "cf-fleet",
    "mail-pool-config",
    "entitlements",
    "promo-check",
    "post-refresh-probe",
    "token-probe",
]
DEFAULT_TEMP_WORKER_URL = ""
TEMP_WORKER_DNS_FALLBACK_IPS = [
    item.strip()
    for item in os.environ.get("GPT_ACCOUNT_MANAGER_TEMP_WORKER_FALLBACK_IPS", "").split(",")
    if item.strip()
]
TEMP_WORKER_DNS_FALLBACK_HOST = urllib.parse.urlparse(DEFAULT_TEMP_WORKER_URL).hostname or ""
OPENAI_STATIC_FALLBACK_IPS = {
    "chatgpt.com": ["104.18.32.47", "172.64.155.209"],
    "auth.openai.com": ["104.18.41.241", "172.64.146.15"],
    "auth0.openai.com": ["172.65.90.20", "172.65.90.21", "172.65.90.22", "172.65.90.23"],
}
MICROSOFT_DNS_FALLBACK_HOSTS = {
    "login.microsoftonline.com",
    "graph.microsoft.com",
    "outlook.office.com",
    "outlook.live.com",
    "outlook.office365.com",
    "login.live.com",
}
MICROSOFT_STATIC_FALLBACK_IPS: dict[str, list[str]] = {}
STATIC_DNS_FALLBACK_IPS = {
    **({TEMP_WORKER_DNS_FALLBACK_HOST: TEMP_WORKER_DNS_FALLBACK_IPS} if TEMP_WORKER_DNS_FALLBACK_HOST and TEMP_WORKER_DNS_FALLBACK_IPS else {}),
    **OPENAI_STATIC_FALLBACK_IPS,
    **MICROSOFT_STATIC_FALLBACK_IPS,
}
DNS_FALLBACK_HOSTS = set(STATIC_DNS_FALLBACK_IPS) | MICROSOFT_DNS_FALLBACK_HOSTS
DNS_FALLBACK_CACHE: dict[str, list[str]] = {}
DNS_OVERRIDE_LOCK = threading.RLock()
LEGACY_TEMP_WORKER_URLS: set[str] = set()


def sanitize_process_proxy_env() -> None:
    disabled_values = {"", "none", "direct", "off", "false", "0", "no_proxy", "noproxy"}
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        value = os.environ.get(key)
        if value is not None and value.strip().lower() in disabled_values:
            os.environ.pop(key, None)


sanitize_process_proxy_env()


def normalize_temp_worker_url(value: str) -> str:
    clean = normalize_base_url(value or DEFAULT_TEMP_WORKER_URL)
    return DEFAULT_TEMP_WORKER_URL if clean in LEGACY_TEMP_WORKER_URLS else clean


TEMP_WORKER_URL = normalize_temp_worker_url(os.environ.get("GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL") or os.environ.get("CTGPTM_TEMP_WORKER_URL", DEFAULT_TEMP_WORKER_URL))
TEMP_SITE_PASSWORD = (os.environ.get("GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD") or os.environ.get("CTGPTM_TEMP_SITE_PASSWORD", "")).strip()
ALLOW_PRIVATE_URLS = os.environ.get("MAIL_PICKUP_ALLOW_PRIVATE_URLS", "").lower() in {"1", "true", "yes"}
CPA_ALLOW_REMOTE = os.environ.get("MAIL_PICKUP_CPA_ALLOW_REMOTE", "").lower() in {"1", "true", "yes"}
LOGIN_STRATEGY = "protocol"
LOGIN_FALLBACK_PLAYWRIGHT = False
LOGIN_NODE_BIN = os.environ.get("MAIL_PICKUP_NODE_BIN", "node").strip() or "node"
OPENAI_SENTINEL_HELPER = BUNDLE_ROOT / "openai_sentinel_token.cjs"
OPENAI_OAUTH_AUTHORIZE_URL = "https://auth.openai.com/oauth/authorize"
OPENAI_OAUTH_TOKEN_URL = "https://auth.openai.com/oauth/token"
OPENAI_CODEX_CLIENT_ID = os.environ.get("OPENAI_CODEX_CLIENT_ID", "app_EMoamEEZ73f0CkXaXp7hrann").strip()
OPENAI_OAUTH_SCOPE = os.environ.get("OPENAI_OAUTH_SCOPE", "openid profile email offline_access").strip()
OPENAI_OAUTH_REFRESH_SCOPE = os.environ.get("OPENAI_OAUTH_REFRESH_SCOPE", "openid profile email").strip()
OPENAI_OAUTH_REDIRECT_URI = os.environ.get(
    "OPENAI_OAUTH_REDIRECT_URI",
    "http://localhost:1455/auth/callback",
).strip() or "http://localhost:1455/auth/callback"
CHATGPT_CHECK_ROUTE = "/backend-api/accounts/check/v4-2023-04-27"
CHATGPT_CHECK_URL = "https://chatgpt.com/backend-api/accounts/check/v4-2023-04-27?timezone_offset_min=-480"
CHATGPT_COUPON_ROUTE = "/backend-api/promo_campaign/check_coupon"
CHATGPT_COUPON_URL = "https://chatgpt.com/backend-api/promo_campaign/check_coupon"
CHATGPT_WHAM_USAGE_ROUTE = "/backend-api/wham/usage"
CHATGPT_WHAM_USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CHATGPT_DEFAULT_PROMO_COUPONS = ("plus-1-month-free", "team-1-month-free")
CHATGPT_SESSION_URL = "https://chatgpt.com/api/auth/session"
CHATGPT_LOGIN_URL = os.environ.get("MAIL_PICKUP_CHATGPT_LOGIN_URL", "https://chatgpt.com/auth/login").strip() or "https://chatgpt.com/auth/login"

GRAPH_FOLDERS = ["inbox", "junkemail"]
IMAP_FOLDERS = ["INBOX", "Junk", "Junk Email"]
CODE_PATTERNS = [
    r"(?<![\d#])(\d{6,8})(?!\d)",
    r"\b([A-Z0-9]{2,4}-[A-Z0-9]{2,4})\b",
    r"(?<![A-Za-z0-9#])([A-Z0-9]{6,8})(?![A-Za-z0-9])",
]
MAIL_TYPE_LABELS = {
    "verification": "verification",
    "invite": "invite",
    "security": "security",
    "promotion": "promotion",
    "banned": "banned",
    "other": "other",
}
MAIL_SERVICE_LABELS = {
    "openai": "OpenAI",
    "microsoft": "Microsoft",
    "google": "Google",
    "apple": "Apple",
    "github": "GitHub",
    "cloudflare": "Cloudflare",
    "amazon": "Amazon / AWS",
    "discord": "Discord",
    "other": "其他",
}
DEFAULT_HTTP_HEADERS = {
    "Accept": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/145.0.0.0 Safari/537.36"
    ),
}
OPENAI_SEC_CH_UA = '"Google Chrome";v="145", "Not?A_Brand";v="8", "Chromium";v="145"'
OPENAI_SEC_CH_UA_FULL_VERSION_LIST = '"Chromium";v="145.0.0.0", "Not:A-Brand";v="99.0.0.0", "Google Chrome";v="145.0.0.0"'
CPA_PROBE_USER_AGENT = "codex_cli_rs/0.76.0 (Debian 13.0.0; x86_64) WindowsTerminal"
LOGIN_JOBS: dict[str, dict[str, Any]] = {}
LOGIN_JOBS_LOCK = threading.Lock()
LOGIN_LOG_LIMIT = 400
LOGIN_JOB_LIMIT = 400
MAIL_FETCH_JOBS: dict[str, dict[str, Any]] = {}
MAIL_FETCH_JOBS_LOCK = threading.Lock()
MAIL_FETCH_JOB_LIMIT = 120
LOCAL_OAUTH_FLOWS: dict[str, dict[str, Any]] = {}
LOCAL_OAUTH_LOCK = threading.Lock()
LOCAL_OAUTH_SERVER: ThreadingHTTPServer | None = None
LOCAL_OAUTH_THREAD: threading.Thread | None = None
LOCAL_OAUTH_PORT = int(os.environ.get("MAIL_PICKUP_LOCAL_OAUTH_PORT", "1455") or 1455)
PLAYWRIGHT_MAX_CONCURRENCY = max(1, min(int(os.environ.get("MAIL_PICKUP_PLAYWRIGHT_MAX_CONCURRENCY", "2") or 2), 2))
PLAYWRIGHT_SEMAPHORE = threading.BoundedSemaphore(PLAYWRIGHT_MAX_CONCURRENCY)
MAIL_FETCH_MAX_CONCURRENCY = max(1, min(int(os.environ.get("MAIL_PICKUP_FETCH_CONCURRENCY", "8") or 8), 16))
MICROSOFT_PROVIDER_RETRIES = max(0, min(int(os.environ.get("MAIL_PICKUP_PROVIDER_RETRIES", "2") or 2), 3))


@dataclass
class MailAccount:
    email: str
    client_id: str
    refresh_token: str
    password: str = ""
    label: str = ""
    created_at: str = field(default_factory=lambda: iso_now())
    updated_at: str = field(default_factory=lambda: iso_now())
    last_check_at: str = ""
    last_status: str = "idle"
    last_error: str = ""
    last_error_code: str = ""
    last_error_label: str = ""
    last_error_hint: str = ""
    last_message_count: int = 0

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        data["password"] = mask_secret(self.password)
        data["refresh_token"] = mask_secret(self.refresh_token)
        data["client_id"] = mask_secret(self.client_id, keep=8)
        return data


@dataclass
class TempAddress:
    email: str
    jwt: str = ""
    base_url: str = ""
    site_password: str = ""
    label: str = ""
    created_at: str = field(default_factory=lambda: iso_now())
    updated_at: str = field(default_factory=lambda: iso_now())
    last_check_at: str = ""
    last_status: str = "idle"
    last_error: str = ""
    last_error_code: str = ""
    last_error_label: str = ""
    last_error_hint: str = ""
    last_message_count: int = 0

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        data["jwt"] = mask_secret(self.jwt)
        data["site_password"] = mask_secret(self.site_password)
        return data


@dataclass
class GenericMailAccount:
    email: str
    password: str = ""
    username: str = ""
    mode: str = "auto"
    imap_host: str = ""
    imap_port: int = 993
    pop3_host: str = ""
    pop3_port: int = 995
    label: str = ""
    created_at: str = field(default_factory=lambda: iso_now())
    updated_at: str = field(default_factory=lambda: iso_now())
    last_check_at: str = ""
    last_status: str = "idle"
    last_error: str = ""
    last_error_code: str = ""
    last_error_label: str = ""
    last_error_hint: str = ""
    last_message_count: int = 0

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        data["password"] = mask_secret(self.password)
        return data


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


STARTED_AT = iso_now()


def mask_secret(value: str, keep: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= keep * 2:
        return "*" * len(value)
    return f"{value[:keep]}...{value[-keep:]}"


def is_masked_secret(value: Any) -> bool:
    text = coerce_text(value)
    return bool(text and (set(text) <= {"*"} or "..." in text))


def usable_secret(value: Any) -> bool:
    text = coerce_text(value)
    return bool(text and not is_masked_secret(text))


def coerce_port(value: Any, default: int) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return default
    return port if 1 <= port <= 65535 else default


def normalize_generic_mail_mode(value: Any) -> str:
    return provider_normalize_generic_mail_mode(value)


def infer_generic_mail_config(email_addr: str) -> dict[str, Any]:
    return provider_infer_generic_mail_config(email_addr)


HTTP_API_GENERIC_MODES = {"cloudmail", "luckmail", "inbucket", "icloud-api", "external-api"}


def public_top_links() -> list[dict[str, str]]:
    candidates = [
        (os.environ.get("GPT_ACCOUNT_MANAGER_GROUP_LABEL", "").strip() or "交流群", os.environ.get("GPT_ACCOUNT_MANAGER_GROUP_URL", "").strip()),
        (os.environ.get("GPT_ACCOUNT_MANAGER_DOCS_LABEL", "").strip() or "文档", os.environ.get("GPT_ACCOUNT_MANAGER_DOCS_URL", "").strip()),
        (os.environ.get("GPT_ACCOUNT_MANAGER_CUSTOM_LINK_LABEL", "").strip() or "链接", os.environ.get("GPT_ACCOUNT_MANAGER_CUSTOM_LINK_URL", "").strip()),
    ]
    links: list[dict[str, str]] = []
    for label, url in candidates:
        normalized = normalize_base_url(url)
        if normalized:
            links.append({"label": label, "url": normalized})
    return links


def healthz_payload() -> dict[str, Any]:
    return {
        "ok": True,
        "app": "gpt-account-manager",
        "version": APP_VERSION,
        "mode": "personal",
        "engine": "local",
        "deploy_mode": detect_deploy_mode(),
        "capabilities": list(LOCAL_ENGINE_CAPABILITIES),
    }


def public_config_payload() -> dict[str, Any]:
    return {
        "title": PUBLIC_APP_TITLE,
        "version": APP_VERSION,
        "mode": "personal",
        "engine": "local",
        "deploy_mode": detect_deploy_mode(),
        "capabilities": list(LOCAL_ENGINE_CAPABILITIES),
        "announcement": ANNOUNCEMENT_TEXT,
        "top_links": public_top_links(),
        "portable_download_url": PORTABLE_DOWNLOAD_URL,
    }


def normalize_generic_account(account: GenericMailAccount) -> GenericMailAccount:
    account.email = coerce_text(account.email).lower()
    account.password = coerce_text(account.password)
    account.mode = normalize_generic_mail_mode(account.mode)
    account.username = coerce_text(account.username)
    if account.mode not in HTTP_API_GENERIC_MODES:
        account.username = account.username or account.email
    inferred = infer_generic_mail_config(account.email)
    account.imap_host = coerce_text(account.imap_host or ("" if account.mode in HTTP_API_GENERIC_MODES else inferred.get("imap_host")))
    account.pop3_host = coerce_text(account.pop3_host or ("" if account.mode in HTTP_API_GENERIC_MODES else inferred.get("pop3_host")))
    if account.mode not in HTTP_API_GENERIC_MODES:
        account.imap_host = account.imap_host.lower()
        account.pop3_host = account.pop3_host.lower()
    account.imap_port = coerce_port(account.imap_port, 993)
    account.pop3_port = coerce_port(account.pop3_port, 995)
    account.label = coerce_text(account.label)
    return account


def file_item_count(path: Path, key: str) -> int:
    return storage_file_item_count(path, key)


def load_json_file(path: Path, fallback: Any) -> Any:
    return storage_load_json_file(path, fallback)


def write_json_file(path: Path, payload: Any) -> None:
    storage_write_json_file(path, payload)


def normalize_workspace_id(value: Any) -> str:
    return storage_normalize_workspace_id(value)


def parse_workspace_id(value: Any) -> str | None:
    return storage_parse_workspace_id(value)


def request_workspace_id(header_value: Any, query_value: Any) -> str:
    header_text = str(header_value or "").strip()
    if header_text:
        return parse_workspace_id(header_text) or "public"
    query_text = str(query_value or "").strip()
    if query_text:
        return parse_workspace_id(query_text) or "public"
    return "public"


def workspace_dir(workspace_id: str) -> Path:
    return storage_workspace_dir(WORKSPACES_DIR, workspace_id)


def workspace_file(workspace_id: str, filename: str) -> Path:
    return storage_workspace_file(WORKSPACES_DIR, workspace_id, filename)


def workspace_counts(workspace_id: str) -> dict[str, int]:
    return storage_workspace_counts(WORKSPACES_DIR, workspace_id)


def workspace_message_row_key(row: dict[str, Any]) -> str:
    key = message_key(row)
    return key if key.replace("|", "").strip() else json_row_fallback_key(row)


def load_accounts(path: Path = ACCOUNTS_FILE) -> dict[str, MailAccount]:
    return storage_load_accounts_map(path, account_cls=MailAccount)


def save_accounts(accounts: dict[str, MailAccount], path: Path = ACCOUNTS_FILE) -> None:
    storage_save_accounts_map(path, accounts)


def load_temp_addresses(path: Path = TEMP_ADDRESSES_FILE) -> dict[str, TempAddress]:
    return storage_load_temp_addresses_map(
        path,
        address_cls=TempAddress,
        default_base_url=TEMP_WORKER_URL,
        normalize_temp_worker_url=normalize_temp_worker_url,
    )


def save_temp_addresses(addresses: dict[str, TempAddress], path: Path = TEMP_ADDRESSES_FILE) -> None:
    storage_save_temp_addresses_map(path, addresses)


def load_generic_accounts(path: Path = GENERIC_ACCOUNTS_FILE) -> dict[str, GenericMailAccount]:
    return storage_load_generic_accounts_map(
        path,
        account_cls=GenericMailAccount,
        normalize_generic_mail_mode=normalize_generic_mail_mode,
        coerce_port=coerce_port,
        normalize_generic_account=normalize_generic_account,
    )


def save_generic_accounts(accounts: dict[str, GenericMailAccount], path: Path = GENERIC_ACCOUNTS_FILE) -> None:
    storage_save_generic_accounts_map(path, accounts)


def message_key(message: dict[str, Any]) -> str:
    return storage_message_key(message)


def load_messages(path: Path = MESSAGES_FILE) -> list[dict[str, Any]]:
    return storage_load_messages_rows(
        path,
        coerce_text=coerce_text,
        normalize_mail_type=normalize_mail_type,
        mail_type_labels=MAIL_TYPE_LABELS,
    )


def save_messages(messages: list[dict[str, Any]], path: Path = MESSAGES_FILE) -> None:
    storage_save_messages_rows(messages, path, sort_key=message_sort_value)


def upsert_messages(incoming: list[dict[str, Any]], path: Path = MESSAGES_FILE) -> None:
    storage_upsert_messages_rows(
        incoming,
        path,
        coerce_text=coerce_text,
        normalize_mail_type=normalize_mail_type,
        mail_type_labels=MAIL_TYPE_LABELS,
        sort_key=message_sort_value,
    )


def cached_workspace_messages_response(workspace_id: str, payload: dict[str, Any], *, limit: int = 80, offset: int = 0) -> dict[str, Any]:
    return MESSAGE_QUERY_SERVICE.workspace_messages_response(
        workspace_id,
        payload,
        limit=limit,
        offset=offset,
    )


def parse_message_query_params(params: dict[str, list[str]]) -> tuple[dict[str, Any], str, str]:
    return MESSAGE_QUERY_SERVICE.parse_query_params(params)


def workspace_messages_response_from_params(workspace_id: str, params: dict[str, list[str]]) -> dict[str, Any]:
    return MESSAGE_QUERY_SERVICE.workspace_messages_response_from_params(
        workspace_id,
        params,
    )


def workspace_messages_response_from_payload(
    workspace_id: str,
    payload: dict[str, Any],
    *,
    limit: Any = 80,
    offset: Any = 0,
) -> dict[str, Any]:
    return cached_workspace_messages_response(
        workspace_id,
        payload,
        limit=limit,
        offset=offset,
    )


def workspace_messages_response_from_request_payload(
    workspace_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return MESSAGE_QUERY_SERVICE.workspace_messages_response_from_request_payload(
        workspace_id,
        payload,
    )


def send_workspace_messages_json(
    handler: Any,
    workspace_id: str,
    *,
    params: dict[str, list[str]] | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    if payload is not None:
        handler.send_json(workspace_messages_response_from_request_payload(workspace_id, payload))
        return
    handler.send_json(workspace_messages_response_from_params(workspace_id, params or {}))


def search_workspace_messages_response(
    workspace_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    preview_payload = dict(payload)
    preview_payload.pop("offset", None)
    response = workspace_messages_response_from_request_payload(workspace_id, preview_payload)
    return {
        "messages": response.get("messages", []),
        "count": len(response.get("messages", [])),
        "types": response.get("types", MAIL_TYPE_LABELS),
    }


def workspace_mail_code_response(
    workspace_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    email_addr = first_text(payload.get("email"), payload.get("account"))
    if "@" not in email_addr:
        raise RuntimeError("缺少有效邮箱地址")
    live = bool(payload.get("live") or payload.get("refresh") or payload.get("fetch_live"))
    limit = max(1, min(int(payload.get("limit") or 20), 50))
    if live:
        fetch_saved_workspace_mail({
            "source": first_text(payload.get("source"), "all"),
            "provider": first_text(payload.get("provider"), "auto"),
            "emails": [email_addr],
            "sender_filter": first_text(payload.get("sender"), payload.get("sender_filter")),
            "limit": limit,
        }, workspace_id)
    messages = MESSAGE_QUERY_SERVICE.workspace_messages(workspace_id, {
        "query": first_text(payload.get("query")),
        "sender": first_text(payload.get("sender"), payload.get("sender_filter")),
        "source": first_text(payload.get("source"), "all"),
        "mail_type": "verification",
        "category": first_text(payload.get("category"), "all"),
        "account": email_addr,
        "accounts": [email_addr],
    })
    codes: list[str] = []
    seen_codes: set[str] = set()
    for message in messages:
        for code in message_six_digit_codes(message):
            if code not in seen_codes:
                seen_codes.add(code)
                codes.append(code)
    latest_message = messages[0] if messages else {}
    latest_code = find_latest_code(messages)
    return {
        "success": True,
        "workspace_id": normalize_workspace_id(workspace_id),
        "email": email_addr,
        "found": bool(latest_code),
        "code": latest_code,
        "codes": codes[:10],
        "message_count": len(messages),
        "latest_message": normalize_message_for_code_api(latest_message) if latest_message else {},
        "source_mode": "live" if live else "cache",
    }


def fetch_saved_workspace_mail(payload: dict[str, Any], workspace_id: str) -> dict[str, Any]:
    accounts = load_workspace_accounts(workspace_id)
    temp_addresses = load_workspace_temp_addresses(workspace_id)
    generic_accounts = load_workspace_generic_accounts(workspace_id)
    fetched = MAIL_FETCH_SERVICE.fetch_saved_workspace(
        payload,
        accounts=accounts,
        temp_addresses=temp_addresses,
        generic_accounts=generic_accounts,
    )
    return persist_workspace_mail_fetch_result(
        workspace_id,
        fetched.result,
        accounts=fetched.accounts,
        temp_addresses=fetched.temp_addresses,
        generic_accounts=fetched.generic_accounts,
    )


def lightweight_mail_fetch_result(result: dict[str, Any]) -> dict[str, Any]:
    clean = dict(result)
    messages = clean.get("messages") if isinstance(clean.get("messages"), list) else []
    codes: list[str] = []
    has_verification_code = False
    for message in messages:
        if not isinstance(message, dict):
            continue
        message_codes = [coerce_text(code) for code in message.get("codes", []) if coerce_text(code)]
        codes.extend(message_codes)
        message_text = " ".join(
            coerce_text(message.get(key))
            for key in ["sender", "subject", "preview", "body", "html_body", "mail_type_label"]
        )
        if message_codes or normalize_mail_type(message.get("mail_type"), message_text) == "verification":
            has_verification_code = True
    clean["message_count"] = int(clean.get("message_count") or len(messages))
    clean["codes"] = list(dict.fromkeys(codes))[:10]
    clean["first_code"] = clean["codes"][0] if clean["codes"] else ""
    clean["has_verification_code"] = has_verification_code
    clean["messages"] = []
    return clean


def lightweight_fetch_result(result: dict[str, Any], *, cached_count: int = 0) -> dict[str, Any]:
    clean = dict(result)
    clean["results"] = [
        lightweight_mail_fetch_result(item) if isinstance(item, dict) else item
        for item in (clean.get("results") or [])
    ]
    clean["messages"] = []
    clean["cached_messages"] = cached_count
    return clean


def persist_workspace_mail_fetch_result(
    workspace_id: str,
    result: dict[str, Any],
    *,
    accounts: dict[str, MailAccount] | None = None,
    temp_addresses: dict[str, TempAddress] | None = None,
    generic_accounts: dict[str, GenericMailAccount] | None = None,
) -> dict[str, Any]:
    messages = result.get("messages", []) if isinstance(result.get("messages"), list) else []
    workspace_state().upsert_messages_state(workspace_id, messages)
    if accounts is not None:
        save_workspace_accounts_state(workspace_id, accounts)
    if temp_addresses is not None:
        save_workspace_temp_addresses_state(workspace_id, temp_addresses)
    if generic_accounts is not None:
        save_workspace_generic_accounts_state(workspace_id, generic_accounts)
    return lightweight_fetch_result(result, cached_count=len(messages))


def parse_message_datetime(value: Any) -> datetime | None:
    text = coerce_text(value)
    if not text:
        return None
    try:
        parsed = parsedate_to_datetime(text)
        if parsed:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def message_sort_value(message: dict[str, Any]) -> str:
    value = message.get("received_at") or message.get("cached_at") or ""
    parsed = parse_message_datetime(value)
    return parsed.isoformat() if parsed else str(value)


def dashboard_message_recipient(message: dict[str, Any]) -> str:
    return build_dashboard_message_recipient(message, first_text=first_text)


def dashboard_stats_response(
    workspace_id: str,
    *,
    days: int = 30,
    limit: int = 300,
    tz_offset_minutes: int = 480,
) -> dict[str, Any]:
    return build_dashboard_stats_response(
        workspace_id,
        days=days,
        limit=limit,
        tz_offset_minutes=tz_offset_minutes,
        app_version=APP_VERSION,
        iso_now=iso_now,
        load_workspace_accounts=load_workspace_accounts,
        load_workspace_temp_addresses=load_workspace_temp_addresses,
        load_workspace_generic_accounts=load_workspace_generic_accounts,
        load_workspace_refresh_results=load_workspace_refresh_results,
        load_workspace_messages=load_workspace_messages,
        parse_message_datetime=parse_message_datetime,
        normalize_mail_type=normalize_mail_type,
        coerce_text=coerce_text,
        classify_mail=classify_mail,
        first_text=first_text,
    )


REFRESH_RESULTS_LIMIT = 500
LOGIN_HISTORY_LIMIT = 300
LOGIN_JOBS_FILE = DATA_DIR / "login_jobs.sqlite3"


def load_refresh_results(path: Path = REFRESH_RESULTS_FILE) -> list[dict[str, Any]]:
    return storage_load_refresh_result_rows(path)


def save_refresh_results(results: list[dict[str, Any]], path: Path = REFRESH_RESULTS_FILE) -> None:
    storage_save_refresh_result_rows(path, results, limit=REFRESH_RESULTS_LIMIT)

def load_login_history(path: Path = LOGIN_HISTORY_FILE) -> list[dict[str, Any]]:
    return storage_load_login_history_rows(path)


def save_login_history(history: list[dict[str, Any]], path: Path = LOGIN_HISTORY_FILE) -> None:
    storage_save_login_history_rows(path, history, limit=LOGIN_HISTORY_LIMIT)


def persist_login_job(job: dict[str, Any]) -> None:
    storage_upsert_login_job(LOGIN_JOBS_FILE, job, limit=LOGIN_JOB_LIMIT)


def load_persisted_login_jobs() -> list[dict[str, Any]]:
    return storage_load_login_jobs(LOGIN_JOBS_FILE)


WORKSPACE_VIEWS = WorkspaceViews(
    normalize_workspace_id=normalize_workspace_id,
    workspace_file=workspace_file,
    public_accounts_file=ACCOUNTS_FILE,
    public_temp_addresses_file=TEMP_ADDRESSES_FILE,
    public_generic_accounts_file=GENERIC_ACCOUNTS_FILE,
    public_messages_file=MESSAGES_FILE,
    public_refresh_results_file=REFRESH_RESULTS_FILE,
    public_login_history_file=LOGIN_HISTORY_FILE,
    load_accounts_map=load_accounts,
    load_temp_addresses_map=load_temp_addresses,
    load_generic_accounts_map=load_generic_accounts,
    load_messages_rows=load_messages,
    load_refresh_results_rows=load_refresh_results,
    load_login_history_rows=load_login_history,
    message_row_key=workspace_message_row_key,
    row_fallback_key=json_row_fallback_key,
)

WORKSPACE_STATE: WorkspaceState | None = None


def workspace_state() -> WorkspaceState:
    state = WORKSPACE_STATE
    if state is None:
        raise RuntimeError("workspace state is not initialized")
    return state


def workspace_accounts_path(workspace_id: str) -> Path:
    return workspace_state().accounts_path(workspace_id)


def workspace_temp_addresses_path(workspace_id: str) -> Path:
    return workspace_state().temp_addresses_path(workspace_id)


def workspace_generic_accounts_path(workspace_id: str) -> Path:
    return workspace_state().generic_accounts_path(workspace_id)


def save_workspace_accounts_state(workspace_id: str, accounts: dict[str, MailAccount]) -> None:
    workspace_state().save_accounts_state(workspace_id, accounts)


def save_workspace_temp_addresses_state(workspace_id: str, addresses: dict[str, TempAddress]) -> None:
    workspace_state().save_temp_addresses_state(workspace_id, addresses)


def save_workspace_generic_accounts_state(workspace_id: str, accounts: dict[str, GenericMailAccount]) -> None:
    workspace_state().save_generic_accounts_state(workspace_id, accounts)


def load_workspace_accounts(workspace_id: str) -> dict[str, MailAccount]:
    return workspace_state().load_accounts(workspace_id)


def load_workspace_temp_addresses(workspace_id: str) -> dict[str, TempAddress]:
    return workspace_state().load_temp_addresses(workspace_id)


def load_workspace_generic_accounts(workspace_id: str) -> dict[str, GenericMailAccount]:
    return workspace_state().load_generic_accounts(workspace_id)


def load_workspace_messages(workspace_id: str) -> list[dict[str, Any]]:
    return workspace_state().load_messages(workspace_id)


def load_refresh_results_for_workspace(workspace_id: str) -> list[dict[str, Any]]:
    return load_workspace_refresh_results(workspace_id)


def load_login_history_for_workspace(workspace_id: str) -> list[dict[str, Any]]:
    return load_workspace_login_history(workspace_id)


def load_workspace_refresh_results(workspace_id: str) -> list[dict[str, Any]]:
    return workspace_state().load_refresh_results(workspace_id)


def load_workspace_login_history(workspace_id: str) -> list[dict[str, Any]]:
    return workspace_state().load_login_history(workspace_id)


def startup_login_history_entries() -> list[dict[str, Any]]:
    return workspace_state().startup_login_history_entries()


def parse_account_lines(text: str) -> tuple[list[MailAccount], list[str]]:
    accounts: list[MailAccount] = []
    errors: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        clean = line.strip().lstrip("\ufeff")
        if not clean or clean.startswith("#"):
            continue
        if "----" in clean:
            parts = [part.strip() for part in clean.split("----")]
        else:
            parts = [part.strip() for part in clean.split(",")]
        if len(parts) < 4:
            errors.append(f"Line {idx}: expected email----password----client_id----refresh_token")
            continue
        email_addr, password, client_id, refresh_token = parts[:4]
        if "@" not in email_addr or not client_id or not refresh_token:
            errors.append(f"Line {idx}: invalid account fields")
            continue
        accounts.append(MailAccount(
            email=email_addr,
            password=password,
            client_id=client_id,
            refresh_token=refresh_token,
            label=parts[4] if len(parts) >= 5 else "",
        ))
    return accounts, errors


def parse_temp_address_lines(text: str) -> tuple[list[TempAddress], list[str]]:
    addresses: list[TempAddress] = []
    errors: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        clean = line.strip().lstrip("\ufeff")
        if not clean or clean.startswith("#"):
            continue
        if "----" in clean:
            parts = [part.strip() for part in clean.split("----")]
        else:
            parts = [part.strip() for part in clean.split(",")]
        email_addr = parts[0] if parts else ""
        if "@" not in email_addr:
            errors.append(f"Line {idx}: invalid temp email")
            continue
        addresses.append(TempAddress(
            email=email_addr,
            jwt=parts[1] if len(parts) >= 2 else "",
            base_url=parts[2] if len(parts) >= 3 else "",
            site_password=parts[3] if len(parts) >= 4 else "",
            label=parts[4] if len(parts) >= 5 else "",
        ))
    return addresses, errors


def infer_url_generic_mode(url_value: str) -> str:
    lowered = str(url_value or "").strip().lower()
    if any(token in lowered for token in ("/api/share/", "/api/user/mail", "/api/user/email", "/s/", "/m/")):
        return "icloud-api"
    return "external-api"


def parse_generic_account_lines(text: str) -> tuple[list[GenericMailAccount], list[str]]:
    accounts: list[GenericMailAccount] = []
    errors: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        clean = line.strip().lstrip("\ufeff")
        if not clean or clean.startswith("#"):
            continue
        if "----" in clean:
            parts = [part.strip() for part in clean.split("----")]
        else:
            parts = [part.strip() for part in clean.split(",")]
        email_addr = parts[0] if parts else ""
        second = parts[1] if len(parts) >= 2 else ""
        if "@" not in email_addr:
            errors.append(f"Line {idx}: invalid generic email")
            continue
        if second.lower().startswith(("http://", "https://")):
            third = parts[2] if len(parts) >= 3 else ""
            fourth = parts[3] if len(parts) >= 4 else ""
            mode = normalize_generic_mail_mode(third if third and looks_like_provider_token(third) else infer_url_generic_mode(second))
            label = fourth if third and looks_like_provider_token(third) else third
            accounts.append(normalize_generic_account(GenericMailAccount(
                email=email_addr,
                password="",
                username="",
                mode=mode,
                imap_host=second,
                label=label,
            )))
            continue
        password = second
        if not password:
            errors.append(f"Line {idx}: missing password/token")
            continue
        third = parts[2] if len(parts) >= 3 else ""
        fourth = parts[3] if len(parts) >= 4 else ""
        fifth = parts[4] if len(parts) >= 5 else ""
        sixth = parts[5] if len(parts) >= 6 else ""
        mode = normalize_generic_mail_mode(fourth if fourth and not fourth.isdigit() else fifth)
        if mode == "auto" and third and looks_like_provider_token(third):
            mode = normalize_generic_mail_mode(third)
            third = ""
        if mode == "auto" and third.lower().startswith(("http://", "https://")):
            mode = infer_url_generic_mode(third)
        host_value = third if third and not third.isdigit() else ""
        imap_host = host_value if mode != "pop3" else ""
        pop3_host = host_value if mode == "pop3" else ""
        imap_port = coerce_port(fourth if fourth.isdigit() else "", 993)
        pop3_port = coerce_port(fourth if fourth.isdigit() else "", 995)
        username = fifth if mode == "luckmail" and fifth else ""
        label = ""
        if fourth.isdigit():
            label = sixth if looks_like_provider_token(fifth) else fifth
        elif mode in HTTP_API_GENERIC_MODES:
            label = (sixth if mode == "luckmail" else fifth)
        elif fifth:
            label = fifth
        account = GenericMailAccount(
            email=email_addr,
            password=password,
            username=username,
            mode=mode,
            imap_host=imap_host,
            imap_port=imap_port,
            pop3_host=pop3_host,
            pop3_port=pop3_port,
            label=label,
        )
        accounts.append(normalize_generic_account(account))
    return accounts, errors


def looks_like_provider_token(value: Any) -> bool:
    return normalize_generic_mail_mode(value) in HTTP_API_GENERIC_MODES


def http_json(url: str, *, method: str = "GET", data: dict[str, Any] | None = None,
              headers: dict[str, str] | None = None, timeout: int = 30) -> dict[str, Any]:
    body = None
    final_headers = dict(DEFAULT_HTTP_HEADERS)
    if headers:
        final_headers.update(headers)
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        final_headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=final_headers, method=method)
    try:
        with urlopen_with_dns_retry(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="ignore")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"error": text}
        message = payload.get("detail") or payload.get("error_description") or payload.get("error") or text
        raise RuntimeError(str(message)[:300]) from exc
    except urllib.error.URLError as exc:
        if is_dns_error(exc):
            try:
                return http_json_via_cached_ip_fallback(url, method=method, body=body, headers=final_headers, timeout=timeout)
            except Exception:
                pass
        raise RuntimeError(network_error_message(url, exc)) from exc


def http_text(url: str, *, headers: dict[str, str] | None = None, timeout: int = 30) -> tuple[int, str]:
    final_headers = dict(DEFAULT_HTTP_HEADERS)
    final_headers["Accept"] = "application/json,text/plain,*/*"
    if headers:
        final_headers.update(headers)
    req = urllib.request.Request(url, headers=final_headers, method="GET")
    try:
        with urlopen_with_dns_retry(req, timeout=timeout) as resp:
            raw = resp.read()
            return int(getattr(resp, "status", 200) or 200), raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {text[:240]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(network_error_message(url, exc)) from exc


SMS_CODE_PATTERN = re.compile(r"\b\d{4,8}\b")
SMS_EMPTY_PATTERN = re.compile(r"^(?:no\s*(?:sms|message)|empty|none|null|暂无|没有|未收到)$", re.I)
SMS_GENERIC_OK_PATTERN = re.compile(r"^(?:ok|success|successful|true|请求成功|成功)$", re.I)
SMS_MESSAGE_FIELDS = {
    "data",
    "message",
    "msg",
    "content",
    "text",
    "body",
    "sms",
    "otp",
    "code",
    "verifycode",
    "verificationcode",
    "captcha",
    "result",
    "value",
}
SMS_IGNORE_FIELDS = {
    "status", "statuscode", "httpstatus", "ret", "errno", "errorcode",
    "id", "activationid", "orderid", "requestid", "phone", "phonenumber", "number",
    "country", "countrycode", "operator", "service", "servicecode", "cost",
    "activationcost", "balance", "currency", "createdat", "updatedat", "expiresat",
}


def normalize_sms_field_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def collect_sms_candidates(value: Any, key: str = "", depth: int = 0) -> list[dict[str, Any]]:
    if value is None or depth > 6:
        return []
    key_norm = normalize_sms_field_name(key)
    if key_norm in SMS_IGNORE_FIELDS:
        return []
    if isinstance(value, str):
        text = value.strip()
        candidates = []
        if text and len(text) <= 800:
            candidates.append({
                "text": text,
                "key": key_norm,
                "depth": depth,
                "preferred": key_norm in SMS_MESSAGE_FIELDS,
            })
        if text and text[:1] in "{[":
            try:
                candidates.extend(collect_sms_candidates(json.loads(text), key, depth + 1))
            except Exception:
                pass
        return candidates
    if isinstance(value, (int, float)):
        if key_norm in {"otp", "smscode", "verifycode", "verificationcode", "captcha", "code"}:
            return [{
                "text": str(int(value)),
                "key": key_norm,
                "depth": depth,
                "preferred": True,
            }]
        return []
    if isinstance(value, list):
        out: list[dict[str, Any]] = []
        for item in value:
            out.extend(collect_sms_candidates(item, key, depth + 1))
        return out
    if isinstance(value, dict):
        out: list[dict[str, Any]] = []
        for child_key, child_value in value.items():
            out.extend(collect_sms_candidates(child_value, str(child_key), depth + 1))
        return out
    return []


def extract_sms_code_payload(raw_payload: Any) -> dict[str, str]:
    candidates = collect_sms_candidates(raw_payload)
    scored: list[tuple[int, dict[str, Any], str]] = []
    for candidate in candidates:
        text = coerce_text(candidate.get("text"))
        if not text or SMS_EMPTY_PATTERN.fullmatch(text) or SMS_GENERIC_OK_PATTERN.fullmatch(text):
            continue
        code_match = SMS_CODE_PATTERN.search(text)
        code = code_match.group(0) if code_match else ""
        score = (100 if code else 0) + (30 if candidate.get("preferred") else 0)
        if re.search(r"code|verify|verification|otp|openai|chatgpt|验证码|安全", text, re.I):
            score += 20
        score -= int(candidate.get("depth") or 0)
        scored.append((score, candidate, code))
    if scored:
        scored.sort(key=lambda item: item[0], reverse=True)
        _, candidate, code = scored[0]
        return {"code": code, "message": coerce_text(candidate.get("text"))}
    fallback = next((coerce_text(item.get("text")) for item in candidates if coerce_text(item.get("text"))), "")
    return {"code": "", "message": fallback}


def phone_api_url(template: str, *, phone: str, account_email: str, since: str = "") -> str:
    raw = coerce_text(template)
    if not raw:
        raise RuntimeError("接码 API URL 不能为空")
    replacements = {
        "{phone}": urllib.parse.quote(phone, safe=""),
        "{email}": urllib.parse.quote(account_email, safe=""),
        "{account}": urllib.parse.quote(account_email, safe=""),
        "{since}": urllib.parse.quote(since),
        "{ts}": str(int(time.time())),
    }
    for token, value in replacements.items():
        raw = raw.replace(token, value)
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RuntimeError("接码 API URL 必须是 http/https 地址")
    validate_remote_base_url(raw)
    return raw


PHONE_PROVIDER_ENDPOINTS = {
    "herosms": "https://hero-sms.com/stubs/handler_api.php",
    "smsbower": "https://smsbower.page/stubs/handler_api.php",
}

PHONE_PROVIDER_ACTIONS = {
    "herosms": {
        "balance": "getBalance",
        "status": "getStatusV2",
        "active": "getActiveActivations",
        "activation_action": "setStatus",
    },
    "smsbower": {
        "balance": "getBalance",
        "status": "getStatus",
        "active": "getActiveActivations",
        "activation_action": "setStatus",
    },
}


class PhoneProviderError(RuntimeError):
    def __init__(self, message: str, error_code: str = "phone_provider_request_failed") -> None:
        super().__init__(message)
        self.error_code = error_code


def normalize_phone_provider(value: Any) -> str:
    provider = re.sub(r"[^a-z0-9]+", "", coerce_text(value).lower())
    aliases = {
        "": "custom",
        "custom": "custom",
        "api": "custom",
        "url": "custom",
        "herosms": "herosms",
        "hero": "herosms",
        "smsbower": "smsbower",
        "bower": "smsbower",
    }
    if provider not in aliases:
        raise PhoneProviderError("不支持的接码平台", "phone_provider_unsupported")
    return aliases[provider]


def phone_provider_url(
    provider: str,
    *,
    endpoint: str,
    api_key: str,
    operation: str,
    activation_id: str = "",
    params: dict[str, Any] | None = None,
) -> str:
    actions = PHONE_PROVIDER_ACTIONS.get(provider)
    action = actions.get(operation) if actions else ""
    if not action:
        raise PhoneProviderError("接码平台不支持此操作", "phone_provider_operation_unsupported")
    base_url = coerce_text(endpoint) or PHONE_PROVIDER_ENDPOINTS[provider]
    parsed = urllib.parse.urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PhoneProviderError("接码平台地址必须是 http/https 地址", "phone_provider_endpoint_invalid")
    validate_remote_base_url(base_url)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query.extend([("api_key", api_key), ("action", action)])
    if activation_id:
        query.append(("id", activation_id))
    for key, value in (params or {}).items():
        if value is None:
            continue
        text = coerce_text(value)
        if text or value == 0:
            query.append((coerce_text(key), text or "0"))
    return urllib.parse.urlunsplit((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        urllib.parse.urlencode(query),
        parsed.fragment,
    ))


def phone_provider_response_text(raw: str) -> str:
    text = coerce_text(raw)
    try:
        payload = json.loads(text)
    except Exception:
        return text
    if not isinstance(payload, dict):
        return text
    fragments: list[str] = []
    for key in ("title", "message", "detail", "error", "error_description", "response", "result", "status"):
        value = payload.get(key)
        if isinstance(value, (str, int, float)):
            fragment = coerce_text(value)
            if fragment:
                fragments.append(fragment)
    data = payload.get("data")
    if isinstance(data, (str, int, float)):
        fragment = coerce_text(data)
        if fragment:
            fragments.append(fragment)
    return " ".join(fragments) or text


def phone_provider_failure(raw: str) -> PhoneProviderError | None:
    status = phone_provider_response_text(raw).upper()
    if not status:
        return PhoneProviderError("接码平台没有返回结果", "phone_provider_response_invalid")
    if re.search(r"(?:ACCESS_(?:BALANCE|NUMBER|RETRY_GET|ACTIVATION|CANCEL|READY)|STATUS_(?:OK|WAIT|WAIT_CODE|WAIT_RETRY|WAIT_RESEND|PREPARE|RECEIVED))", status):
        return None
    if re.search(r"BAD[_ ]?KEY|INVALID[_ ]?(?:API[_ ]?)?KEY|KEY[_ ]?INVALID|NO[_ ]?ACCESS|UNAUTHORIZED", status):
        return PhoneProviderError("接码平台密钥无效", "phone_provider_key_invalid")
    if re.search(r"NO[_ ]?BALANCE|INSUFFICIENT[_ ]?BALANCE", status):
        return PhoneProviderError("接码平台余额不足", "phone_provider_no_balance")
    if re.search(r"NO[_ ]?ACTIVATION|WRONG[_ ]?ACTIVATION|ACTIVATION[_ ]?(?:NOT[_ ]?FOUND|CANCEL)|STATUS_CANCEL", status):
        return PhoneProviderError("接码订单不存在或已失效", "phone_activation_missing")
    if re.search(r"BAD[_ ]?ACTION|UNSUPPORTED[_ ]?ACTION", status):
        return PhoneProviderError("接码平台不支持此操作", "phone_provider_operation_unsupported")
    if re.search(r"SIM[_ ]?(?:TEMPORARY[_ ]?)?OFFLINE|NUMBER[_ ]?(?:NOT[_ ]?)?AVAILABLE", status):
        return PhoneProviderError("接码号码暂时不可用", "phone_number_unavailable")
    if re.search(r"ACTIVATION[_ ]?NOT[_ ]?ACTIVE|(?:STATUS[_ ]?)?(?:CANCEL|REFUNDED|FINISHED)", status):
        return PhoneProviderError("接码订单已结束", "phone_activation_closed")
    if re.search(r"(?:ACCESS|ERROR|FAILED|DENIED|FORBIDDEN)", status) and not re.search(r"WAIT|PENDING|STATUS_OK", status):
        return PhoneProviderError("接码平台返回异常", "phone_provider_response_invalid")
    return None


def request_standard_phone_provider(
    provider: str,
    *,
    endpoint: str,
    api_key: str,
    operation: str,
    activation_id: str = "",
    params: dict[str, Any] | None = None,
) -> tuple[int, str, Any]:
    if not api_key:
        raise PhoneProviderError("缺少接码平台密钥", "phone_provider_key_missing")
    url = phone_provider_url(
        provider,
        endpoint=endpoint,
        api_key=api_key,
        operation=operation,
        activation_id=activation_id,
        params=params,
    )
    try:
        http_status, text = http_text(url, timeout=30)
    except Exception as exc:
        raise PhoneProviderError("接码平台请求失败", "phone_provider_request_failed") from exc
    failure = phone_provider_failure(text)
    if failure:
        raise failure
    try:
        raw_payload: Any = json.loads(text)
    except Exception:
        raw_payload = text
    return http_status, text, raw_payload


def poll_standard_phone_provider(
    provider: str,
    *,
    endpoint: str,
    api_key: str,
    activation_id: str,
) -> dict[str, Any]:
    if not activation_id:
        raise PhoneProviderError("缺少接码订单 ID", "phone_activation_missing")
    http_status, text, raw_payload = request_standard_phone_provider(
        provider,
        endpoint=endpoint,
        api_key=api_key,
        operation="status",
        activation_id=activation_id,
    )
    extracted = extract_sms_code_payload(raw_payload)
    code = extracted.get("code", "")
    status_text = f"{text} {phone_provider_response_text(text)}"
    pending = bool(re.search(r"WAIT|PENDING|NO[_ ]?(?:SMS|CODE)|STATUS_WAIT", status_text, re.I))
    if not code and not pending and not isinstance(raw_payload, (dict, list)):
        raise PhoneProviderError("接码平台响应格式无法识别", "phone_provider_response_invalid")
    return {
        "found": bool(code),
        "code": code,
        "message": extracted.get("message", "")[:500] if code else "等待验证码",
        "status": "found" if code else "pending",
        "http_status": http_status,
    }


def parse_phone_provider_balance(raw_payload: Any, raw_text: str) -> str:
    candidates: list[Any] = []
    if isinstance(raw_payload, dict):
        candidates.extend(raw_payload.get(key) for key in ("balance", "amount", "value"))
        data = raw_payload.get("data")
        if isinstance(data, dict):
            candidates.extend(data.get(key) for key in ("balance", "amount", "value"))
    for candidate in candidates:
        value = coerce_text(candidate)
        if re.fullmatch(r"\d+(?:[.,]\d+)?", value):
            return value.replace(",", ".")
    match = re.search(r"(?:ACCESS_)?BALANCE\s*[:=]\s*(\d+(?:[.,]\d+)?)", raw_text, flags=re.I)
    return match.group(1).replace(",", ".") if match else ""


def phone_provider_balance(payload: dict[str, Any]) -> dict[str, Any]:
    provider = normalize_phone_provider(payload.get("provider") or payload.get("phone_provider"))
    if provider == "custom":
        raise PhoneProviderError("自定义 API 不支持平台余额校验", "phone_provider_operation_unsupported")
    api_key = coerce_text(payload.get("api_key") or payload.get("apiKey") or payload.get("phone_api_key"))
    endpoint = coerce_text(payload.get("endpoint") or payload.get("provider_endpoint") or payload.get("phone_provider_endpoint"))
    http_status, text, raw_payload = request_standard_phone_provider(
        provider,
        endpoint=endpoint,
        api_key=api_key,
        operation="balance",
    )
    balance = parse_phone_provider_balance(raw_payload, text)
    if not balance:
        raise PhoneProviderError("接码平台余额响应无法识别", "phone_provider_response_invalid")
    return {
        "success": True,
        "provider": provider,
        "balance": balance,
        "http_status": http_status,
        "checked_at": iso_now(),
    }


def normalize_phone_activation_items(raw_payload: Any) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    def visit(value: Any, fallback_id: str = "", depth: int = 0) -> None:
        if depth > 5 or len(items) >= 500:
            return
        if isinstance(value, list):
            for child in value:
                visit(child, "", depth + 1)
            return
        if not isinstance(value, dict):
            return
        activation_id = coerce_text(first_text(value.get("activationId"), value.get("activation_id"), value.get("id"), fallback_id))
        phone = coerce_text(first_text(value.get("phoneNumber"), value.get("phone"), value.get("number")))
        if activation_id and phone:
            can_receive_more_raw = next((value.get(key) for key in ("canGetAnotherSms", "can_receive_more", "canReceiveMore") if key in value), None)
            can_receive_more = "true" if can_receive_more_raw is True else ("false" if can_receive_more_raw is False else coerce_text(can_receive_more_raw))
            key = f"{activation_id}:{normalize_phone_digits(phone)}"
            if key not in seen:
                seen.add(key)
                items.append({
                    "activation_id": activation_id,
                    "phone": phone,
                    "status": coerce_text(first_text(value.get("activationStatus"), value.get("status"))),
                    "service": coerce_text(first_text(value.get("serviceCode"), value.get("service"))),
                    "country": coerce_text(first_text(value.get("countryName"), value.get("country"), value.get("countryCode"))),
                    "operator": coerce_text(first_text(value.get("activationOperator"), value.get("operatorName"), value.get("operator"))),
                    "cost": coerce_text(first_text(value.get("activationCost"), value.get("cost"), value.get("price"))),
                    "currency": coerce_text(first_text(value.get("currency"), value.get("currencyCode"))),
                    "expires_at": coerce_text(first_text(value.get("expiresAt"), value.get("expires_at"), value.get("expirationDate"))),
                    "can_receive_more": can_receive_more,
                    "code": coerce_text(first_text(value.get("smsCode"), value.get("sms_code"), value.get("code"), value.get("otp"))),
                    "message": coerce_text(first_text(value.get("smsText"), value.get("sms_text"), value.get("fullSms"), value.get("message"), value.get("text"))),
                    "created_at": coerce_text(first_text(value.get("createdAt"), value.get("created_at"))),
                })
            return
        for key, child in value.items():
            visit(child, str(key), depth + 1)

    visit(raw_payload)
    return items


def phone_provider_active_activations(payload: dict[str, Any]) -> dict[str, Any]:
    provider = normalize_phone_provider(payload.get("provider") or payload.get("phone_provider"))
    if provider == "custom":
        raise PhoneProviderError("自定义 API 不支持订单同步", "phone_provider_operation_unsupported")
    api_key = coerce_text(payload.get("api_key") or payload.get("apiKey") or payload.get("phone_api_key"))
    endpoint = coerce_text(payload.get("endpoint") or payload.get("provider_endpoint") or payload.get("phone_provider_endpoint"))
    try:
        limit = int(payload.get("limit") or 100)
    except (TypeError, ValueError):
        limit = 100
    limit = min(100, max(1, limit))
    try:
        max_pages = int(payload.get("max_pages") or payload.get("maxPages") or 5)
    except (TypeError, ValueError):
        max_pages = 5
    max_pages = min(10, max(1, max_pages))

    http_status = 200
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    start = 0
    page_count = 0
    for _ in range(max_pages):
        http_status, _, raw_payload = request_standard_phone_provider(
            provider,
            endpoint=endpoint,
            api_key=api_key,
            operation="active",
            params={"start": start, "limit": limit},
        )
        page_items = normalize_phone_activation_items(raw_payload)
        page_count += 1
        added = 0
        for item in page_items:
            key = f"{item.get('activation_id', '')}:{normalize_phone_digits(item.get('phone', ''))}"
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
            added += 1
        if len(page_items) < limit or not added:
            break
        start += len(page_items)
    return {
        "success": True,
        "provider": provider,
        "items": items,
        "pages": page_count,
        "http_status": http_status,
        "checked_at": iso_now(),
    }


def phone_provider_activation_action(payload: dict[str, Any]) -> dict[str, Any]:
    provider = normalize_phone_provider(payload.get("provider") or payload.get("phone_provider"))
    if provider == "custom":
        raise PhoneProviderError("自定义 API 不支持订单状态操作", "phone_provider_operation_unsupported")
    action = coerce_text(payload.get("action")).strip().lower()
    status_by_action = {
        "resend": ("3", "已请求下一条短信", False),
        "complete": ("6", "订单已完成", True),
        "cancel": ("8", "订单已取消", True),
    }
    if action not in status_by_action:
        raise PhoneProviderError("不支持的订单操作", "phone_provider_operation_unsupported")
    activation_id = coerce_text(payload.get("activation_id") or payload.get("activationId"))
    if not activation_id:
        raise PhoneProviderError("缺少接码订单 ID", "phone_activation_missing")
    api_key = coerce_text(payload.get("api_key") or payload.get("apiKey") or payload.get("phone_api_key"))
    endpoint = coerce_text(payload.get("endpoint") or payload.get("provider_endpoint") or payload.get("phone_provider_endpoint"))
    status, message, terminal = status_by_action[action]
    http_status, text, _ = request_standard_phone_provider(
        provider,
        endpoint=endpoint,
        api_key=api_key,
        operation="activation_action",
        activation_id=activation_id,
        params={"status": status},
    )
    return {
        "success": True,
        "provider": provider,
        "activation_id": activation_id,
        "action": action,
        "message": message,
        "provider_response": phone_provider_response_text(text)[:500],
        "terminal": terminal,
        "http_status": http_status,
        "checked_at": iso_now(),
    }


def poll_phone_code(payload: dict[str, Any]) -> dict[str, Any]:
    phone = coerce_text(payload.get("phone") or payload.get("phone_number") or payload.get("phoneNumber"))
    account_email = coerce_text(payload.get("account_email") or payload.get("email") or payload.get("account"))
    api_url = coerce_text(payload.get("api_url") or payload.get("apiUrl"))
    provider = normalize_phone_provider(payload.get("provider") or payload.get("phone_provider"))
    api_key = coerce_text(payload.get("api_key") or payload.get("apiKey") or payload.get("phone_api_key"))
    activation_id = coerce_text(payload.get("activation_id") or payload.get("activationId") or payload.get("phone_activation_id"))
    endpoint = coerce_text(payload.get("endpoint") or payload.get("provider_endpoint") or payload.get("phone_provider_endpoint"))
    since = coerce_text(payload.get("since"))
    if not phone:
        raise RuntimeError("手机号不能为空")
    if provider == "custom":
        url = phone_api_url(api_url, phone=phone, account_email=account_email, since=since)
        status, text = http_text(url, timeout=30)
        try:
            raw_payload: Any = json.loads(text)
        except Exception:
            raw_payload = text
        extracted = extract_sms_code_payload(raw_payload)
        code = extracted.get("code", "")
        result = {
            "found": bool(code),
            "code": code,
            "message": extracted.get("message", "")[:500] or ("等待验证码" if not code else "已收到验证码"),
            "status": "found" if code else "pending",
            "http_status": status,
        }
    else:
        result = poll_standard_phone_provider(
            provider,
            endpoint=endpoint,
            api_key=api_key,
            activation_id=activation_id,
        )
    return {
        "success": True,
        "found": result["found"],
        "code": result["code"],
        "phone": phone,
        "account_email": account_email,
        "provider": provider,
        "message": result["message"],
        "status": result["status"],
        "http_status": result["http_status"],
        "checked_at": iso_now(),
    }


def normalize_phone_digits(value: Any) -> str:
    return re.sub(r"\D+", "", coerce_text(value))


def extract_phone_hint_from_text(value: Any) -> str:
    text = coerce_text(value)
    if not text:
        return ""
    patterns = [
        r"(?:ending\s+in|ends\s+in|last\s+\d*\s*digits?|尾号|末尾|手机|手机号|电话|phone|mobile|sms)[^\d+*xX•]{0,40}(\+?\d[\d\s().-]{1,22}\d|[*xX•]{2,}\s*\d{2,6}|\d{2,6})",
        r"(\+\d[\d\s().-]{6,22}\d)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            digits = normalize_phone_digits(match.group(1))
            if len(digits) >= 2:
                return digits
    return ""


def extract_phone_hint_from_step(data: Any, continue_url: str = "") -> str:
    texts: list[str] = []
    seen = 0

    def visit(value: Any, key_hint: str = "") -> None:
        nonlocal seen
        if seen > 120:
            return
        seen += 1
        if isinstance(value, dict):
            for key, item in value.items():
                key_text = coerce_text(key)
                if re.search(r"phone|mobile|sms|mfa|factor|verification|otp|channel|手机|号码", key_text, re.I):
                    texts.append(f"{key_text}: {coerce_text(item)}")
                visit(item, key_text)
        elif isinstance(value, list):
            for item in value[:80]:
                visit(item, key_hint)
        elif isinstance(value, str):
            if key_hint or re.search(r"phone|mobile|sms|mfa|otp|channel|手机|号码|\+\d|尾号|ending\s+in", value, re.I):
                texts.append(value)

    visit(data)
    if continue_url:
        texts.append(continue_url)
    for text in texts:
        hint = extract_phone_hint_from_text(text)
        if hint:
            return hint
    return ""


def phone_pool_entries_from_payload(payload: dict[str, Any]) -> list[dict[str, str]]:
    raw_entries = payload.get("phone_pool") or payload.get("phonePool") or []
    if not isinstance(raw_entries, list):
        return []
    entries: list[dict[str, str]] = []
    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        phone = coerce_text(item.get("phone") or item.get("phone_number") or item.get("phoneNumber"))
        api_url = coerce_text(item.get("api_url") or item.get("apiUrl") or item.get("phone_api_url") or item.get("phoneApiUrl"))
        try:
            provider = normalize_phone_provider(item.get("provider") or item.get("phone_provider"))
        except PhoneProviderError:
            continue
        api_key = coerce_text(item.get("api_key") or item.get("apiKey") or item.get("phone_api_key"))
        activation_id = coerce_text(item.get("activation_id") or item.get("activationId") or item.get("phone_activation_id"))
        endpoint = coerce_text(item.get("endpoint") or item.get("provider_endpoint") or item.get("phone_provider_endpoint"))
        valid_source = bool(api_url) if provider == "custom" else bool(api_key and activation_id)
        if not phone or not valid_source:
            continue
        entries.append({
            "id": coerce_text(item.get("id")),
            "mode": coerce_text(item.get("mode")),
            "phone": phone,
            "phone_digits": normalize_phone_digits(phone),
            "provider": provider,
            "api_url": api_url,
            "api_key": api_key,
            "activation_id": activation_id,
            "endpoint": endpoint,
            "account_email": coerce_text(item.get("account_email") or item.get("accountEmail")).lower(),
        })
    return entries


def phone_pool_match_by_hint(entries: list[dict[str, str]], hint: str) -> dict[str, str] | None:
    hint_digits = normalize_phone_digits(hint)
    if len(hint_digits) < 2:
        return None
    exact = [entry for entry in entries if entry["phone_digits"] == hint_digits]
    if len(exact) == 1:
        return exact[0]
    if len(hint_digits) >= 4:
        suffix = [entry for entry in entries if entry["phone_digits"].endswith(hint_digits)]
        if len(suffix) == 1:
            return suffix[0]
    if len(hint_digits) >= 2:
        suffix = [entry for entry in entries if entry["phone_digits"].endswith(hint_digits)]
        if len(suffix) == 1:
            return suffix[0]
    return None


def manual_phone_code_for_payload(payload: dict[str, Any]) -> str:
    code = clean_manual_email_code(first_text(
        payload.get("manual_phone_code"),
        payload.get("phone_code"),
        payload.get("sms_code"),
    ))
    if code:
        return code
    job_id = coerce_text(payload.get("job_id"))
    if not job_id:
        return ""
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            return ""
        return clean_manual_email_code(job.get("manual_phone_code"))


def set_login_manual_phone_code(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    job_id = coerce_text(payload.get("job_id") or payload.get("jobId"))
    code = clean_manual_email_code(first_text(
        payload.get("manual_phone_code"),
        payload.get("phone_code"),
        payload.get("sms_code"),
    ))
    if not job_id:
        raise RuntimeError("登录任务不存在")
    if not code:
        raise RuntimeError("请输入 4-8 位手机验证码")
    expected_workspace = normalize_workspace_id(workspace_id)
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            raise RuntimeError("登录任务不存在")
        job_workspace = normalize_workspace_id(job.get("workspace_id"))
        if expected_workspace and job_workspace != expected_workspace:
            raise RuntimeError("登录任务不属于当前工作区")
        job["manual_phone_code"] = code
        job["updated_at"] = iso_now()
        job_snapshot = dict(job)
    try:
        persist_login_job(job_snapshot)
    except Exception:
        pass
    append_login_log(job_id, "已收到手动手机验证码", "info", "manual_phone_code")
    return {"success": True, "job_id": job_id}


def network_error_message(url: str, exc: BaseException) -> str:
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or url
    reason = getattr(exc, "reason", exc)
    text = str(reason or exc)
    lowered = text.lower()
    if "Temporary failure in name resolution" in text or "Name or service not known" in text:
        return f"服务器 DNS 解析失败：{host}。服务端请求由 VPS 发起，不是用户浏览器直接访问；请检查 VPS DNS、代理或目标 API 域名。原始错误：{text}"
    if "nodename nor servname provided" in text or "getaddrinfo failed" in text:
        return f"服务器 DNS 解析失败：{host}。服务端请求由 VPS 发起，不是用户浏览器直接访问；请检查 VPS DNS、代理或目标 API 域名。原始错误：{text}"
    if "unexpected_eof_while_reading" in lowered or "eof occurred in violation of protocol" in lowered:
        return f"代理 TLS 连接被中断：{host}。当前代理出口没有稳定完成 HTTPS 握手，请更换代理或稍后重试。原始错误：{text}"
    if "connection reset" in lowered or "connection refused" in lowered or "remote end closed connection" in lowered:
        return f"代理连接失败：{host}。当前代理出口连接被关闭或拒绝，请更换代理。原始错误：{text}"
    if "timed out" in lowered or "timeout" in lowered:
        return f"代理连接超时：{host}。当前代理出口响应太慢，请更换代理或降低批量。原始错误：{text}"
    return f"服务器网络请求失败：{host}。原始错误：{text}"


def is_dns_error(exc: BaseException) -> bool:
    """Check if an exception is caused by DNS resolution failure."""
    text = str(getattr(exc, "reason", exc))
    return any(phrase in text for phrase in [
        "Temporary failure in name resolution",
        "Name or service not known",
        "nodename nor servname provided",
        "getaddrinfo failed",
    ])


def set_dns_fallback_cache(host: str, addresses: list[str]) -> None:
    clean_host = str(host or "").strip().lower()
    if not clean_host:
        return
    ipv4_first = sorted(set(addresses), key=lambda value: (":" in value, value))
    if ipv4_first:
        DNS_FALLBACK_CACHE[clean_host] = ipv4_first[:8]


def cached_fallback_ips(host: str) -> list[str]:
    clean_host = str(host or "").strip().lower()
    if clean_host not in DNS_FALLBACK_HOSTS:
        return []
    cached = DNS_FALLBACK_CACHE.get(clean_host, [])
    if cached:
        return cached
    static = STATIC_DNS_FALLBACK_IPS.get(clean_host, [])
    if static:
        return static
    resolved = resolve_host_with_doh(clean_host)
    if resolved:
        set_dns_fallback_cache(clean_host, resolved)
        return resolved
    return []


def resolve_host_with_doh(host: str) -> list[str]:
    clean_host = str(host or "").strip().lower()
    if clean_host not in DNS_FALLBACK_HOSTS:
        return []
    query = urllib.parse.urlencode({"name": clean_host, "type": "A"})
    queries = [
        ("cloudflare-dns.com", "1.1.1.1", f"/dns-query?{query}"),
        ("cloudflare-dns.com", "1.0.0.1", f"/dns-query?{query}"),
        ("dns.google", "8.8.8.8", f"/resolve?{query}"),
        ("dns.google", "8.8.4.4", f"/resolve?{query}"),
    ]
    addresses: list[str] = []
    for doh_host, doh_ip, path in queries:
        conn: HostHeaderHTTPSConnection | None = None
        try:
            conn = HostHeaderHTTPSConnection(doh_ip, doh_host, timeout=8)
            conn.request("GET", path, headers={**DEFAULT_HTTP_HEADERS, "Accept": "application/dns-json", "Host": doh_host})
            resp = conn.getresponse()
            payload = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue
        finally:
            if conn:
                conn.close()
        answers = payload.get("Answer") or []
        for item in answers:
            if item.get("type") == 1 and item.get("data"):
                addresses.append(str(item["data"]))
    return sorted(set(addresses))


def dns_overrides_for_url(url: str) -> dict[str, list[str]]:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    ips = cached_fallback_ips(host)
    return {host: ips} if host and ips else {}


@contextlib.contextmanager
def temporary_dns_overrides(overrides: dict[str, list[str]]):
    clean_overrides = {
        host.lower(): list(ips)
        for host, ips in overrides.items()
        if host and ips
    }
    if not clean_overrides:
        yield
        return

    original_getaddrinfo = socket.getaddrinfo

    def fast_getaddrinfo(host: str, port: int, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0):
        clean_host = str(host or "").strip().lower()
        ips = clean_overrides.get(clean_host)
        if not ips:
            return original_getaddrinfo(host, port, family, type, proto, flags)
        rows = []
        for ip in ips:
            socket_family = socket.AF_INET6 if ":" in ip else socket.AF_INET
            if family not in {0, socket.AF_UNSPEC, socket_family}:
                continue
            sockaddr = (ip, port, 0, 0) if socket_family == socket.AF_INET6 else (ip, port)
            rows.append((socket_family, type or socket.SOCK_STREAM, proto or socket.IPPROTO_TCP, "", sockaddr))
        return rows or original_getaddrinfo(host, port, family, type, proto, flags)

    with DNS_OVERRIDE_LOCK:
        socket.getaddrinfo = fast_getaddrinfo
        try:
            yield
        finally:
            socket.getaddrinfo = original_getaddrinfo


def open_with_fast_dns(open_call: Any, req: urllib.request.Request, *, timeout: int = 30, use_cache: bool = True):
    if not use_cache:
        return open_call(req, timeout=timeout)
    try:
        return open_call(req, timeout=timeout)
    except urllib.error.URLError as exc:
        if not is_dns_error(exc):
            raise
        overrides = dns_overrides_for_url(req.full_url)
        if not overrides:
            raise
        with temporary_dns_overrides(overrides):
            return open_call(req, timeout=timeout)


def urlopen_with_dns_retry(req: urllib.request.Request, *, timeout: int = 30, retries: int = 1):
    """urlopen with automatic retry on transient DNS failures (e.g. Cloudflare domains on VPS)."""
    last_exc: BaseException | None = None
    for attempt in range(1 + retries):
        try:
            return open_with_fast_dns(urllib.request.urlopen, req, timeout=timeout)
        except urllib.error.URLError as exc:
            if attempt < retries and is_dns_error(exc):
                time.sleep(1.5)
                last_exc = exc
                continue
            raise
    raise last_exc  # type: ignore[misc]


def create_ip_connection(host: str, port: int, timeout: float | None, source_address: tuple[str, int] | None = None):
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return socket.create_connection((host, port), timeout, source_address)
    family = socket.AF_INET6 if ip.version == 6 else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if timeout is not None:
            sock.settimeout(timeout)
        if source_address:
            sock.bind(source_address)
        sockaddr = (host, port, 0, 0) if family == socket.AF_INET6 else (host, port)
        sock.connect(sockaddr)
        return sock
    except Exception:
        sock.close()
        raise


class HostHeaderHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, ip: str, host_header: str, *args: Any, **kwargs: Any):
        self._host_header = host_header
        super().__init__(ip, *args, **kwargs)

    def connect(self) -> None:
        sock = create_ip_connection(self.host, self.port, self.timeout, self.source_address)
        context = self._context
        self.sock = context.wrap_socket(sock, server_hostname=self._host_header)


class HostHeaderIMAP4SSL(imaplib.IMAP4_SSL):
    def __init__(self, host: str, connect_host: str, port: int = 993, *, timeout: int = 30):
        self._sni_host = host
        super().__init__(connect_host, port, ssl_context=ssl.create_default_context(), timeout=timeout)

    def _create_socket(self, timeout: float | None):
        sock = create_ip_connection(self.host, self.port, timeout)
        return self.ssl_context.wrap_socket(sock, server_hostname=self._sni_host)


def http_json_via_ip_fallback(url: str, *, headers: dict[str, str], timeout: int = 30) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or not TEMP_WORKER_DNS_FALLBACK_HOST
        or parsed.hostname != TEMP_WORKER_DNS_FALLBACK_HOST
        or not TEMP_WORKER_DNS_FALLBACK_IPS
    ):
        raise RuntimeError("No IP fallback configured for this host")
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    last_error = ""
    for ip in TEMP_WORKER_DNS_FALLBACK_IPS:
        conn: HostHeaderHTTPSConnection | None = None
        try:
            conn = HostHeaderHTTPSConnection(ip, parsed.hostname, timeout=timeout, context=ssl.create_default_context())
            conn.request("GET", path, headers={**headers, "Host": parsed.hostname})
            resp = conn.getresponse()
            text = resp.read().decode("utf-8", errors="ignore")
            if resp.status >= 400:
                raise urllib.error.HTTPError(url, resp.status, resp.reason, resp.headers, None)
            return json.loads(text)
        except Exception as exc:
            last_error = str(exc)
        finally:
            if conn:
                conn.close()
    raise RuntimeError(f"临时邮箱 API DNS 兜底也失败：{last_error}")


def http_json_via_cached_ip_fallback(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RuntimeError("No cached IP fallback configured for this URL")
    ips = cached_fallback_ips(parsed.hostname)
    if not ips:
        raise RuntimeError("No cached IP fallback available for this host")
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    last_error = ""
    for ip in ips:
        conn: HostHeaderHTTPSConnection | None = None
        try:
            conn = HostHeaderHTTPSConnection(ip, parsed.hostname, timeout=timeout, context=ssl.create_default_context())
            conn.request(method, path, body=body, headers={**(headers or {}), "Host": parsed.hostname})
            resp = conn.getresponse()
            data = resp.read()
            text = data.decode("utf-8", errors="ignore")
            if resp.status >= 400:
                raise urllib.error.HTTPError(url, resp.status, resp.reason, resp.headers, io.BytesIO(data))
            return json.loads(text)
        except Exception as exc:
            last_error = str(exc)
        finally:
            if conn:
                conn.close()
    raise RuntimeError(f"DNS IP fallback failed: {last_error}")


def mail_network_probe_hosts() -> list[tuple[str, int, str]]:
    hosts = [
        ("auth.openai.com", 443, "OpenAI 授权"),
        ("chatgpt.com", 443, "ChatGPT 登录"),
        ("login.microsoftonline.com", 443, "Microsoft Graph 登录"),
        ("graph.microsoft.com", 443, "Microsoft Graph 收件"),
        ("outlook.office.com", 443, "Microsoft IMAP token"),
        ("outlook.live.com", 993, "Microsoft IMAP 收件"),
        ("outlook.office365.com", 993, "Microsoft IMAP 备用"),
        ("login.live.com", 443, "Microsoft Live 备用"),
    ]
    temp_host = urllib.parse.urlparse(TEMP_WORKER_URL).hostname
    if temp_host:
        hosts.append((temp_host, 443 if TEMP_WORKER_URL.startswith("https://") else 80, "临时邮箱 API"))
    return hosts


def apply_microsoft_token_response(account: MailAccount, payload: dict[str, Any]) -> str:
    refreshed_token = coerce_text(payload.get("refresh_token"))
    if refreshed_token and refreshed_token != account.refresh_token:
        account.refresh_token = refreshed_token
        account.updated_at = iso_now()
    return coerce_text(payload.get("access_token"))


def get_graph_token(account: MailAccount) -> str:
    attempts = [
        ("https://login.microsoftonline.com/consumers/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://graph.microsoft.com/Mail.Read offline_access",
        }),
        ("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://graph.microsoft.com/Mail.Read offline_access",
        }),
    ]
    last_error = ""
    for url, data in attempts:
        try:
            payload = http_json(url, method="POST", data=data)
            token = apply_microsoft_token_response(account, payload)
            if token:
                return token
            last_error = str(payload)
        except Exception as exc:
            last_error = str(exc)
    raise RuntimeError(f"Graph token failed: {last_error}")


def refresh_microsoft_access_token(
    account: MailAccount,
    attempts: list[tuple[str, dict[str, str]]],
    label: str,
) -> str:
    last_error = ""
    for url, data in attempts:
        try:
            payload = http_json(url, method="POST", data=data)
            token = apply_microsoft_token_response(account, payload)
            if token:
                return token
            last_error = str(payload)
        except Exception as exc:
            last_error = str(exc)
    raise RuntimeError(f"{label} token failed: {last_error}")


def get_imap_token(account: MailAccount) -> tuple[str, str]:
    attempts = [
        ("https://login.microsoftonline.com/consumers/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access",
        }, "outlook.live.com"),
        ("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access",
        }, "outlook.office365.com"),
        # Legacy personal-account endpoint. It is retained for older RTs that
        # were minted without an explicit scope, after the canonical IMAP flow.
        ("https://login.live.com/oauth20_token.srf", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
        }, "outlook.office365.com"),
        # Some older Thunderbird credentials were issued with this resource
        # scope. Keep it as a compatibility fallback, never as the primary path.
        ("https://login.microsoftonline.com/consumers/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://graph.microsoft.com/IMAP.AccessAsUser.All offline_access",
        }, "outlook.live.com"),
        ("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "https://graph.microsoft.com/IMAP.AccessAsUser.All offline_access",
        }, "outlook.office365.com"),
    ]
    last_error = ""
    for url, data, server in attempts:
        try:
            return refresh_microsoft_access_token(account, [(url, data)], "IMAP"), server
        except Exception as exc:
            last_error = str(exc)
    raise RuntimeError(f"IMAP token failed: {last_error}")


def microsoft_api_message_body(item: dict[str, Any]) -> tuple[str, str]:
    body_value = item.get("body") or item.get("Body") or {}
    if isinstance(body_value, dict):
        content = first_text(body_value.get("content"), body_value.get("Content"))
        content_type = first_text(body_value.get("contentType"), body_value.get("ContentType")).lower()
    else:
        content = coerce_text(body_value)
        content_type = ""
    preview = first_text(item.get("bodyPreview"), item.get("BodyPreview"))
    is_html = content_type == "html" or bool(re.search(r"<\s*[a-z][^>]*>", content, re.I))
    html_body = content if is_html else ""
    plain_body = (preview or strip_html(content)) if is_html else (content or preview)
    return plain_body, html_body


def fetch_graph_messages(account: MailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    token = get_graph_token(account)
    messages: list[dict[str, Any]] = []
    for folder in GRAPH_FOLDERS:
        params = urllib.parse.urlencode({
            "$select": "id,subject,body,bodyPreview,from,receivedDateTime,webLink",
            "$orderby": "receivedDateTime desc",
            "$top": str(max(limit, 1)),
        })
        url = f"https://graph.microsoft.com/v1.0/me/mailFolders/{folder}/messages?{params}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Prefer": 'outlook.body-content-type="html"',
        })
        try:
            with urlopen_with_dns_retry(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and folder == "junkemail":
                continue
            text = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Graph fetch failed: {exc.code} {text[:220]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(network_error_message(url, exc)) from exc
        for item in payload.get("value", []):
            sender = item.get("from", {}).get("emailAddress", {}).get("address", "")
            subject = item.get("subject", "")
            body, html_body = microsoft_api_message_body(item)
            if sender_filter and sender_filter.lower() not in f"{sender} {subject} {body} {strip_html(html_body)}".lower():
                continue
            messages.append(normalize_message(
                account=account.email,
                provider="graph",
                folder=folder,
                mid=item.get("id", ""),
                sender=sender,
                subject=subject,
                body=body,
                html_body=html_body,
                received_at=item.get("receivedDateTime", ""),
                web_link=item.get("webLink", ""),
            ))
    return messages[:limit]


def fetch_outlook_api_messages(account: MailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    token = refresh_microsoft_access_token(account, [
        ("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
        }),
        ("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
            "client_id": account.client_id,
            "grant_type": "refresh_token",
            "refresh_token": account.refresh_token,
            "scope": "offline_access https://graph.microsoft.com/Mail.Read https://graph.microsoft.com/User.Read",
        }),
    ], "Outlook API")
    messages: list[dict[str, Any]] = []
    for folder in GRAPH_FOLDERS:
        params = urllib.parse.urlencode({
            "$select": "Id,Subject,Body,BodyPreview,From,ReceivedDateTime,WebLink",
            "$orderby": "ReceivedDateTime desc",
            "$top": str(max(limit, 1)),
        })
        url = f"https://outlook.office.com/api/v2.0/me/mailfolders/{folder}/messages?{params}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Prefer": 'outlook.body-content-type="html"',
        })
        try:
            with urlopen_with_dns_retry(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and folder == "junkemail":
                continue
            text = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Outlook API fetch failed: {exc.code} {text[:220]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(network_error_message(url, exc)) from exc
        for item in payload.get("value", []):
            sender_info = item.get("From") or item.get("from") or {}
            sender_addr = sender_info.get("EmailAddress") or sender_info.get("emailAddress") or {}
            sender = sender_addr.get("Address") or sender_addr.get("address") or ""
            subject = item.get("Subject") or item.get("subject") or ""
            body, html_body = microsoft_api_message_body(item)
            if sender_filter and sender_filter.lower() not in f"{sender} {subject} {body} {strip_html(html_body)}".lower():
                continue
            messages.append(normalize_message(
                account=account.email,
                provider="outlook",
                folder=folder,
                mid=item.get("Id") or item.get("id") or "",
                sender=sender,
                subject=subject,
                body=body,
                html_body=html_body,
                received_at=item.get("ReceivedDateTime") or item.get("receivedDateTime") or "",
                web_link=item.get("WebLink") or item.get("webLink") or "",
            ))
    return messages[:limit]


def fetch_imap_messages(account: MailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    token, server = get_imap_token(account)
    auth = f"user={account.email}\x01auth=Bearer {token}\x01\x01"
    messages: list[dict[str, Any]] = []
    try:
        with open_imap_ssl(server) as imap:
            return fetch_imap_messages_with_connection(imap, account, auth, limit, sender_filter)
    except OSError as exc:
        if is_dns_error(exc):
            for ip in cached_fallback_ips(server):
                try:
                    with HostHeaderIMAP4SSL(server, ip, 993, timeout=30) as imap:
                        return fetch_imap_messages_with_connection(imap, account, auth, limit, sender_filter)
                except OSError:
                    continue
                except imaplib.IMAP4.error:
                    continue
        raise RuntimeError(network_error_message(f"imaps://{server}:993", exc)) from exc
    return messages


def open_imap_ssl(server: str):
    return imaplib.IMAP4_SSL(server, 993, ssl_context=ssl.create_default_context(), timeout=30)


def open_imap_ssl_port(server: str, port: int):
    return imaplib.IMAP4_SSL(server, port, ssl_context=ssl.create_default_context(), timeout=30)


def append_imap_raw_message(
    messages: list[dict[str, Any]],
    *,
    account_email: str,
    provider: str,
    folder: str,
    mid: str,
    raw: bytes,
) -> None:
    msg = email_lib.message_from_bytes(raw)
    subject = decode_mime_header(msg.get("Subject", ""))
    sender = decode_mime_header(msg.get("From", ""))
    body, html_body = extract_body_parts(msg)
    if not body and html_body:
        body = strip_html(html_body)
    messages.append(normalize_message(
        account=account_email,
        source="generic",
        provider=provider,
        folder=folder,
        mid=mid,
        sender=sender,
        subject=subject,
        body=body,
        html_body=html_body,
        received_at=msg.get("Date", ""),
    ))


def fetch_imap_messages_with_connection(
    imap: imaplib.IMAP4_SSL,
    account: MailAccount,
    auth: str,
    limit: int,
    sender_filter: str,
) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    imap.authenticate("XOAUTH2", lambda _: auth.encode("utf-8"))
    for folder in IMAP_FOLDERS:
        try:
            status, _ = imap.select(f'"{folder}"', readonly=True)
            if status != "OK":
                continue
            if sender_filter:
                status, ids_raw = imap.uid("search", None, f'(OR FROM "{sender_filter}" TEXT "{sender_filter}")')
            else:
                status, ids_raw = imap.uid("search", None, "ALL")
            if status != "OK" or not ids_raw or not ids_raw[0]:
                continue
            ids = ids_raw[0].split()[-limit:]
            for mid in reversed(ids):
                status, msg_data = imap.uid("fetch", mid, "(RFC822)")
                if status != "OK" or not msg_data or not msg_data[0]:
                    continue
                raw = msg_data[0][1]
                msg = email_lib.message_from_bytes(raw)
                subject = decode_mime_header(msg.get("Subject", ""))
                sender = decode_mime_header(msg.get("From", ""))
                body, html_body = extract_body_parts(msg)
                if not body and html_body:
                    body = strip_html(html_body)
                received_at = msg.get("Date", "")
                messages.append(normalize_message(
                    account=account.email,
                    provider="imap",
                    folder=folder,
                    mid=mid.decode("utf-8", errors="ignore"),
                    imap_id_type="uid",
                    sender=sender,
                    subject=subject,
                    body=body,
                    html_body=html_body,
                    received_at=received_at,
                ))
                if len(messages) >= limit:
                    return messages
        except imaplib.IMAP4.error:
            continue
    return messages


def fetch_generic_imap_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    account = normalize_generic_account(account)
    if not account.imap_host:
        raise RuntimeError("generic IMAP host missing")
    if not usable_secret(account.password):
        raise RuntimeError("generic mail password missing")
    messages: list[dict[str, Any]] = []
    try:
        with open_imap_ssl_port(account.imap_host, account.imap_port) as imap:
            imap.login(account.username or account.email, account.password)
            for folder in IMAP_FOLDERS:
                try:
                    status, _ = imap.select(f'"{folder}"', readonly=True)
                    if status != "OK":
                        continue
                    if sender_filter:
                        status, ids_raw = imap.uid("search", None, f'(OR FROM "{sender_filter}" TEXT "{sender_filter}")')
                    else:
                        status, ids_raw = imap.uid("search", None, "ALL")
                    if status != "OK" or not ids_raw or not ids_raw[0]:
                        continue
                    ids = ids_raw[0].split()[-limit:]
                    for mid in reversed(ids):
                        status, msg_data = imap.uid("fetch", mid, "(RFC822)")
                        if status != "OK" or not msg_data or not msg_data[0]:
                            continue
                        append_imap_raw_message(
                            messages,
                            account_email=account.email,
                            provider="imap",
                            folder=folder,
                            mid=mid.decode("utf-8", errors="ignore"),
                            raw=msg_data[0][1],
                        )
                        if len(messages) >= limit:
                            return messages
                except imaplib.IMAP4.error:
                    continue
    except OSError as exc:
        raise RuntimeError(network_error_message(f"imaps://{account.imap_host}:{account.imap_port}", exc)) from exc
    except imaplib.IMAP4.error as exc:
        raise RuntimeError(f"generic IMAP auth/fetch failed: {exc}") from exc
    return messages


def fetch_generic_pop3_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    account = normalize_generic_account(account)
    if not account.pop3_host:
        raise RuntimeError("generic POP3 host missing")
    if not usable_secret(account.password):
        raise RuntimeError("generic mail password missing")
    messages: list[dict[str, Any]] = []
    try:
        with poplib.POP3_SSL(account.pop3_host, account.pop3_port, timeout=30) as pop:
            pop.user(account.username or account.email)
            pop.pass_(account.password)
            count = len(pop.list()[1])
            ids = list(range(max(1, count - max(limit * 2, limit) + 1), count + 1))
            for msg_num in reversed(ids):
                _, lines, _ = pop.retr(msg_num)
                raw = b"\r\n".join(lines)
                msg = email_lib.message_from_bytes(raw)
                subject = decode_mime_header(msg.get("Subject", ""))
                sender = decode_mime_header(msg.get("From", ""))
                body, html_body = extract_body_parts(msg)
                combined = f"{sender} {subject} {body} {strip_html(html_body)}".lower()
                if sender_filter and sender_filter.lower() not in combined:
                    continue
                messages.append(normalize_message(
                    account=account.email,
                    source="generic",
                    provider="pop3",
                    folder="POP3",
                    mid=str(msg_num),
                    sender=sender,
                    subject=subject,
                    body=body or strip_html(html_body),
                    html_body=html_body,
                    received_at=msg.get("Date", ""),
                ))
                if len(messages) >= limit:
                    return messages
    except OSError as exc:
        raise RuntimeError(network_error_message(f"pop3s://{account.pop3_host}:{account.pop3_port}", exc)) from exc
    except poplib.error_proto as exc:
        raise RuntimeError(f"generic POP3 auth/fetch failed: {exc}") from exc
    return messages


def normalize_cloudmail_messages(payload: Any, account: GenericMailAccount, limit: int) -> list[dict[str, Any]]:
    rows = []
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        for candidate in (
            payload.get("data"),
            payload.get("list"),
            payload.get("items"),
            payload.get("rows"),
            payload.get("records"),
            (payload.get("data") or {}).get("list") if isinstance(payload.get("data"), dict) else None,
            (payload.get("data") or {}).get("records") if isinstance(payload.get("data"), dict) else None,
        ):
            if isinstance(candidate, list):
                rows = candidate
                break
    messages: list[dict[str, Any]] = []
    for row in rows[: max(limit * 2, limit)]:
        if not isinstance(row, dict):
            continue
        address = first_text(row.get("toEmail"), row.get("to_email"), row.get("recipient"), row.get("address"), row.get("email")).lower()
        if address and address != account.email.lower():
            continue
        html_body = first_text(row.get("content"), row.get("html"), row.get("raw"))
        body = first_text(row.get("text"), row.get("plainText"), row.get("content_text")) or strip_html(html_body)
        messages.append(normalize_message(
            account=account.email,
            source="generic",
            provider="cloudmail",
            folder="api",
            mid=first_text(row.get("emailId"), row.get("id"), row.get("mailId"), row.get("mail_id")),
            sender=first_text(row.get("sendEmail"), row.get("send_email"), row.get("from"), row.get("sender"), row.get("mailFrom")),
            subject=first_text(row.get("subject"), row.get("title")),
            body=body,
            html_body=html_body,
            received_at=first_text(row.get("createTime"), row.get("create_time"), row.get("createdAt"), row.get("created_at"), row.get("receivedDateTime"), row.get("date")),
        ))
        if len(messages) >= limit:
            break
    return messages


def fetch_cloudmail_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    base_url = normalize_base_url(account.imap_host)
    token = account.password
    if not base_url or not usable_secret(token):
        raise RuntimeError("Cloud Mail requires API URL and token")
    payload = http_request_json(
        f"{base_url}/api/public/emailList",
        method="POST",
        json_data={
            "toEmail": account.email,
            "type": 0,
            "isDel": 0,
            "timeSort": "desc",
            "num": 1,
            "size": max(limit, 20),
        },
        headers={"Authorization": token},
        timeout=30,
    )
    messages = normalize_cloudmail_messages(payload, account, limit)
    if sender_filter:
        needle = sender_filter.lower()
        messages = [message for message in messages if needle in f"{message.get('sender', '')} {message.get('subject', '')} {message.get('body', '')}".lower()]
    return messages[:limit]


def normalize_luckmail_messages(payload: Any, account: GenericMailAccount, limit: int) -> list[dict[str, Any]]:
    mails = []
    if isinstance(payload, dict):
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        for candidate in (payload.get("mails"), data.get("mails"), payload.get("items"), data.get("items"), payload.get("list"), data.get("list")):
            if isinstance(candidate, list):
                mails = candidate
                break
    elif isinstance(payload, list):
        mails = payload
    if not isinstance(mails, list):
        mails = []
    messages: list[dict[str, Any]] = []
    for row in mails[: max(limit * 2, limit)]:
        if not isinstance(row, dict):
            continue
        html_body = first_text(row.get("html_body"), row.get("body_html"), row.get("html"))
        body = first_text(row.get("body"), row.get("body_text"), row.get("text")) or strip_html(html_body)
        messages.append(normalize_message(
            account=account.email,
            source="generic",
            provider="luckmail",
            folder="api",
            mid=first_text(row.get("message_id"), row.get("id")),
            sender=first_text(row.get("from"), row.get("sender")),
            subject=first_text(row.get("subject"), row.get("title")),
            body=body,
            html_body=html_body,
            received_at=first_text(row.get("received_at"), row.get("receivedAt"), row.get("created_at")),
        ))
        if len(messages) >= limit:
            break
    return messages


def fetch_luckmail_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    base_url = normalize_base_url(account.imap_host) or "https://mails.luckyous.com"
    token = account.password
    headers = {}
    if account.username:
        headers["X-API-Key"] = account.username
    payload = http_request_json(
        f"{base_url}/api/v1/openapi/email/token/{urllib.parse.quote(token)}/mails",
        headers=headers,
        timeout=30,
    )
    messages = normalize_luckmail_messages(payload, account, limit)
    if sender_filter:
        needle = sender_filter.lower()
        messages = [message for message in messages if needle in f"{message.get('sender', '')} {message.get('subject', '')} {message.get('body', '')}".lower()]
    return messages[:limit]


def normalize_inbucket_messages(payload: Any, account: GenericMailAccount, limit: int) -> list[dict[str, Any]]:
    rows: list[Any] = []
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        for candidate in (
            payload.get("messages"),
            payload.get("mails"),
            payload.get("mailbox"),
            payload.get("items"),
            (payload.get("data") or {}).get("messages") if isinstance(payload.get("data"), dict) else None,
            (payload.get("data") or {}).get("items") if isinstance(payload.get("data"), dict) else None,
        ):
            if isinstance(candidate, list):
                rows = candidate
                break
    messages: list[dict[str, Any]] = []
    for row in rows[: max(limit * 2, limit)]:
        if not isinstance(row, dict):
            continue
        html_body = first_text(row.get("html"), row.get("bodyHtml"), row.get("body_html"))
        body = first_text(row.get("body"), row.get("text"), row.get("bodyText"), row.get("body_text"), row.get("preview")) or strip_html(html_body)
        sender_value = row.get("from")
        sender = sender_value.get("address") if isinstance(sender_value, dict) else sender_value
        messages.append(normalize_message(
            account=account.email,
            source="generic",
            provider="inbucket",
            folder="api",
            mid=first_text(row.get("id"), row.get("messageId"), row.get("message_id"), row.get("mailId")),
            sender=first_text(sender, row.get("sender"), row.get("fromAddress")),
            subject=first_text(row.get("subject"), row.get("title")),
            body=body,
            html_body=html_body,
            received_at=first_text(row.get("date"), row.get("created"), row.get("created_at"), row.get("receivedAt"), row.get("received_at")),
        ))
        if len(messages) >= limit:
            break
    return messages


def fetch_inbucket_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    base_url = normalize_base_url(account.imap_host)
    mailbox = coerce_text(account.username) or account.email.split("@", 1)[0]
    if not base_url:
        raise RuntimeError("Inbucket requires base URL")
    if not mailbox:
        raise RuntimeError("Inbucket mailbox missing")
    attempts = [
        f"{base_url}/api/v1/mailbox/{urllib.parse.quote(mailbox)}",
        f"{base_url}/api/v1/mailbox/{urllib.parse.quote(mailbox)}/messages",
        f"{base_url}/api/mailbox/{urllib.parse.quote(mailbox)}",
        f"{base_url}/api/messages?mailbox={urllib.parse.quote(mailbox)}",
    ]
    last_error = ""
    for url in attempts:
        try:
            payload = http_request_json(url, timeout=30)
            messages = normalize_inbucket_messages(payload, account, limit)
            if sender_filter:
                needle = sender_filter.lower()
                messages = [message for message in messages if needle in f"{message.get('sender', '')} {message.get('subject', '')} {message.get('body', '')}".lower()]
            return messages[:limit]
        except Exception as exc:
            last_error = str(exc)
    raise RuntimeError(f"Inbucket API fetch failed: {last_error}")


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise RuntimeError(f"外部 API 禁止重定向（HTTP {code}）")


def _safe_external_http_text(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
    max_bytes: int = 262144,
    allow_redirects: bool = False,
    allow_private: bool = False,
) -> tuple[int, str]:
    if allow_private:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise RuntimeError("目标地址仅支持 http 或 https")
    else:
        validate_remote_base_url(url)
    req_headers = {
        **DEFAULT_HTTP_HEADERS,
        "Accept": "application/json, text/plain, text/html",
        "Cache-Control": "no-cache, no-store",
        "Pragma": "no-cache",
        **(headers or {}),
    }
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method.upper())
    try:
        if allow_redirects:
            with urlopen_with_dns_retry(req, timeout=timeout) as resp:
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise RuntimeError("外部 API 响应体积超出 256KB 上限")
                return getattr(resp, "status", 200), raw.decode("utf-8", errors="replace")
        opener = urllib.request.build_opener(_NoRedirectHandler)
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise RuntimeError("外部 API 响应体积超出 256KB 上限")
            return getattr(resp, "status", 200), raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(network_error_message(url, exc)) from exc


def _pool_format_account_line(item: dict[str, Any]) -> str:
    email_addr = coerce_text(item.get("email"))
    source = coerce_text(item.get("source") or "generic").lower()
    if source == "microsoft":
        parts = [
            email_addr,
            coerce_text(item.get("password")),
            coerce_text(item.get("client_id")),
            coerce_text(item.get("refresh_token")),
            coerce_text(item.get("category")),
        ]
        while len(parts) > 4 and not parts[-1]:
            parts.pop()
        return "----".join(parts)
    if source == "temp":
        parts = [
            email_addr,
            coerce_text(item.get("jwt")),
            coerce_text(item.get("base_url")),
            coerce_text(item.get("site_password")),
            coerce_text(item.get("category")),
        ]
        while len(parts) > 2 and not parts[-1]:
            parts.pop()
        return "----".join(parts)
    parts = [
        email_addr,
        coerce_text(item.get("password")),
        coerce_text(item.get("imap_host") or item.get("pop3_host")),
        coerce_text(item.get("mode") or "auto"),
        coerce_text(item.get("category")),
    ]
    while len(parts) > 3 and not parts[-1]:
        parts.pop()
    return "----".join(parts)


def _build_sub2api_data_account(item: Any, index: int) -> dict[str, Any]:
    row = item if isinstance(item, dict) else {"access_token": str(item or "")}
    if coerce_text(row.get("platform")) and coerce_text(row.get("type")) and isinstance(row.get("credentials"), dict) and row["credentials"]:
        out: dict[str, Any] = {
            "name": first_text(row.get("name"), row.get("email"), f"account-{index + 1}"),
            "platform": coerce_text(row.get("platform")).lower(),
            "type": coerce_text(row.get("type")).lower(),
            "credentials": dict(row["credentials"]),
            "concurrency": int(row.get("concurrency") or 10),
            "priority": int(row.get("priority") or 1),
        }
        if isinstance(row.get("extra"), dict) and row["extra"]:
            out["extra"] = dict(row["extra"])
        if row.get("expires_at") is not None:
            out["expires_at"] = row["expires_at"]
        if row.get("auto_pause_on_expired") is not None:
            out["auto_pause_on_expired"] = bool(row["auto_pause_on_expired"])
        return out

    auth_obj = row.get("auth_file") if isinstance(row.get("auth_file"), dict) else (
        row.get("auth_json") if isinstance(row.get("auth_json"), dict) else row
    )
    tokens = auth_obj.get("tokens") if isinstance(auth_obj.get("tokens"), dict) else {}
    access_token = first_text(auth_obj.get("access_token"), auth_obj.get("accessToken"), tokens.get("access_token"), row.get("access_token"))
    refresh_token = first_text(auth_obj.get("refresh_token"), auth_obj.get("refreshToken"), tokens.get("refresh_token"), row.get("refresh_token"))
    id_token = first_text(auth_obj.get("id_token"), auth_obj.get("idToken"), tokens.get("id_token"), row.get("id_token"))
    account_id = first_text(auth_obj.get("chatgpt_account_id"), auth_obj.get("account_id"), tokens.get("account_id"), row.get("account_id"))
    email = first_text(auth_obj.get("email"), row.get("email"), access_token_email(access_token))
    plan_type = first_text(auth_obj.get("plan_type"), row.get("plan_type"), access_token_plan_type(access_token))
    credentials: dict[str, Any] = {}
    if access_token:
        credentials["access_token"] = access_token
    if refresh_token:
        credentials["refresh_token"] = refresh_token
    if id_token:
        credentials["id_token"] = id_token
    if account_id:
        credentials["chatgpt_account_id"] = account_id
    if email:
        credentials["email"] = email
    if plan_type:
        credentials["plan_type"] = plan_type
    if not credentials:
        credentials = dict(auth_obj)
    return {
        "name": first_text(row.get("name"), auth_obj.get("name"), email, f"account-{index + 1}"),
        "platform": "openai",
        "type": "oauth",
        "credentials": credentials,
        "concurrency": 10,
        "priority": 1,
    }


def push_items_to_pool(payload: dict[str, Any]) -> dict[str, Any]:
    target_type = coerce_text(payload.get("target_type") or payload.get("targetType") or "webhook").lower()
    payload_format = coerce_text(payload.get("payload_format") or payload.get("payloadFormat") or target_type).lower()
    raw_endpoint = normalize_base_url(coerce_text(payload.get("endpoint") or payload.get("base_url") or payload.get("url")))
    if not raw_endpoint:
        raise RuntimeError("请填写目标推送地址")
    parsed = urllib.parse.urlparse(raw_endpoint)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RuntimeError("推池目标地址仅支持 http 或 https")
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    if not items:
        raise RuntimeError("没有可推送的账号或凭证条目")
    if len(items) > 200:
        raise RuntimeError("单次一键推池最多支持 200 条")

    token = coerce_text(payload.get("token") or payload.get("management_key") or payload.get("api_key"))
    headers: dict[str, str] = {}
    if token:
        header_name = coerce_text(payload.get("header_name") or payload.get("headerName")) or "Authorization"
        raw_prefix = payload.get("header_prefix") if "header_prefix" in payload else payload.get("headerPrefix")
        prefix = "Bearer" if raw_prefix is None else coerce_text(raw_prefix)
        headers[header_name] = f"{prefix} {token}" if prefix else token
        if header_name.lower() == "authorization" and target_type == "cpa":
            headers["X-Management-Key"] = token

    if target_type == "cpa":
        if not token:
            raise RuntimeError("推送到 CPA 需要管理密钥")
        base = re.sub(r"/management\.html.*$", "", re.sub(r"/v0/management.*$", "", raw_endpoint, flags=re.I), flags=re.I)
        results: list[dict[str, Any]] = []
        pushed = 0
        failed = 0
        for idx, item in enumerate(items):
            row = item if isinstance(item, dict) else {"value": item}
            raw_name = first_text(row.get("name"), row.get("file_name"), row.get("email"), row.get("id"), f"account-{idx + 1}")
            clean_name = re.sub(r"[^A-Za-z0-9._@-]+", "_", raw_name)
            if not clean_name.lower().endswith(".json"):
                clean_name = f"{clean_name}.json"
            body_obj = row.get("auth_file") if isinstance(row.get("auth_file"), dict) else (
                row.get("auth_json") if isinstance(row.get("auth_json"), dict) else row
            )
            try:
                target_url = f"{base}/v0/management/auth-files?name={urllib.parse.quote(clean_name, safe='')}"
                status_code, _ = _safe_external_http_text(
                    target_url,
                    method="POST",
                    data=json.dumps(body_obj, ensure_ascii=False).encode("utf-8"),
                    headers={**headers, "Content-Type": "application/json", "Accept": "application/json"},
                    timeout=25,
                    max_bytes=262144,
                    allow_private=True,
                )
                pushed += 1
                results.append({"name": clean_name, "ok": True, "status": status_code})
            except Exception as exc:
                failed += 1
                results.append({"name": clean_name, "ok": False, "status": 0, "error": str(exc)[:160]})
        return {
            "success": pushed > 0 or failed == 0,
            "target_type": target_type,
            "payload_format": payload_format,
            "total": len(items),
            "pushed": pushed,
            "failed": failed,
            "results": results,
            "message": f"已推送 {pushed}/{len(items)} 条至 CPA",
        }

    if target_type == "sub2api":
        if not token:
            raise RuntimeError("推送到 Sub2API 需要管理员 Token / API Key")
        target_url = raw_endpoint
        if "/api/v1/admin/accounts/data" not in target_url.lower():
            base = re.sub(r"/api/v1/admin.*$", "", target_url, flags=re.I).rstrip("/")
            target_url = f"{base}/api/v1/admin/accounts/data"
        group_ids = payload.get("group_ids") if isinstance(payload.get("group_ids"), list) else []
        sub2_req = {
            "data": {
                "type": "sub2api-data",
                "version": 1,
                "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "proxies": [],
                "accounts": [_build_sub2api_data_account(item, idx) for idx, item in enumerate(items)],
            },
            "skip_default_group_bind": False,
            "group_ids": group_ids,
        }
        status_code, resp_text = _safe_external_http_text(
            target_url,
            method="POST",
            data=json.dumps(sub2_req, ensure_ascii=False).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json; charset=utf-8", "Accept": "application/json"},
            timeout=25,
            max_bytes=262144,
            allow_private=True,
        )
        parsed_resp: dict[str, Any] = {}
        try:
            parsed_resp = json.loads(resp_text) if resp_text.strip() else {}
        except Exception:
            parsed_resp = {}
        if isinstance(parsed_resp, dict) and "code" in parsed_resp:
            try:
                code_val = int(parsed_resp.get("code"))
            except (TypeError, ValueError):
                code_val = -1
            if code_val != 0:
                raise RuntimeError(first_text(parsed_resp.get("message"), parsed_resp.get("error"), f"Sub2API 返回错误 code={code_val}"))
        data_obj = parsed_resp.get("data") if isinstance(parsed_resp, dict) and isinstance(parsed_resp.get("data"), dict) else (parsed_resp if isinstance(parsed_resp, dict) else {})
        created = int(data_obj.get("account_created") if data_obj.get("account_created") is not None else len(items))
        failed = int(data_obj.get("account_failed") or 0)
        return {
            "success": created > 0 or failed == 0,
            "target_type": target_type,
            "payload_format": "sub2api",
            "total": len(items),
            "pushed": created,
            "failed": failed,
            "http_status": status_code,
            "results": data_obj.get("errors") if isinstance(data_obj.get("errors"), list) else [{"name": target_url, "ok": True, "status": status_code}],
            "message": f"Sub2API 导入完成：成功 {created}，失败 {failed}",
        }

    content_type = "application/json; charset=utf-8"
    if payload_format == "txt-lines":
        content_type = "text/plain; charset=utf-8"
        body_text = "\n".join(
            item if isinstance(item, str) else _pool_format_account_line(item)
            for item in items
            if isinstance(item, (str, dict))
        )
    elif payload_format == "sub2api":
        body_text = json.dumps({
            "data": {
                "type": "sub2api-data",
                "version": 1,
                "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "proxies": [],
                "accounts": [_build_sub2api_data_account(item, idx) for idx, item in enumerate(items)],
            },
            "skip_default_group_bind": False,
            "group_ids": [],
        }, ensure_ascii=False)
    else:
        body_text = json.dumps({"format": payload_format or "json-items", "count": len(items), "items": items}, ensure_ascii=False)

    status_code, _ = _safe_external_http_text(
        raw_endpoint,
        method="POST",
        data=body_text.encode("utf-8"),
        headers={**headers, "Content-Type": content_type, "Accept": "application/json, text/plain"},
        timeout=25,
        max_bytes=262144,
        allow_private=True,
    )
    return {
        "success": True,
        "target_type": target_type,
        "payload_format": payload_format,
        "total": len(items),
        "pushed": len(items),
        "failed": 0,
        "http_status": status_code,
        "results": [{"name": raw_endpoint, "ok": True, "status": status_code}],
        "message": f"已批量推送 {len(items)} 条到目标池",
    }


def provision_mailbox_address(payload: dict[str, Any]) -> dict[str, Any]:
    provider = coerce_text(payload.get("provider") or "icloud").lower()
    if provider in {"icloud", "icloud-api"}:
        raw_base = normalize_base_url(coerce_text(payload.get("base_url") or payload.get("api_url") or payload.get("imap_host")))
        if not raw_base:
            raise RuntimeError("请先填写 iCloud API 接口地址")
        root, query = _icloud_base_and_query(raw_base)
        api_key = coerce_text(payload.get("api_key") or payload.get("apikey") or payload.get("password") or query.get("apikey"))
        if not api_key:
            raise RuntimeError("请先填写 iCloud API Key")
        mail_type_raw = coerce_text(payload.get("mail_type") or query.get("type") or "icloud-code").lower()
        mail_type = "icloud" if mail_type_raw == "icloud" else "icloud-code"
        service = coerce_text(payload.get("service") or query.get("service") or "openai").lower() or "openai"
        params = {"type": mail_type, "apikey": api_key, "share": "1"}
        if mail_type == "icloud-code":
            params["service"] = service
        target_url = f"{root}/api/user/email?{urllib.parse.urlencode(params)}"
        try:
            _, text = _safe_external_http_text(target_url, timeout=25, max_bytes=262144)
        except Exception as exc:
            raise RuntimeError(f"iCloud 建址失败（{type(exc).__name__}）") from exc
        try:
            data = json.loads(text) if text.strip() else {}
        except Exception as exc:
            raise RuntimeError("iCloud 建址返回非 JSON") from exc
        body = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else (data if isinstance(data, dict) else {})
        email_addr = first_text(body.get("email"), body.get("address"), data.get("email") if isinstance(data, dict) else "", data.get("address") if isinstance(data, dict) else "").lower()
        if "@" not in email_addr:
            raise RuntimeError("iCloud 建址未返回有效邮箱地址")
        share_token = first_text(body.get("share_token"), body.get("shareToken"), data.get("share_token") if isinstance(data, dict) else "", data.get("shareToken") if isinstance(data, dict) else "")
        share_url = first_text(body.get("share_url"), body.get("shareUrl"), body.get("share_link"), body.get("shareLink"), data.get("share_url") if isinstance(data, dict) else "", data.get("shareUrl") if isinstance(data, dict) else "")
        if share_token:
            share_url = f"{root}/api/share/{urllib.parse.quote(share_token, safe='')}"
        elif share_url.startswith("/"):
            share_url = f"{root}{share_url}"
        final_host = share_url or root
        category = coerce_text(payload.get("category"))
        line = (
            f"{email_addr}----{final_host}----icloud-api" + (f"----{category}" if category else "")
            if share_url
            else f"{email_addr}----{api_key}----{root}----icloud-api" + (f"----{category}" if category else "")
        )
        return {
            "success": True,
            "provider": "icloud-api",
            "account": {
                "source": "generic",
                "mode": "icloud-api",
                "email": email_addr,
                "password": "" if share_url else api_key,
                "imap_host": final_host,
                "category": category,
                "line": line,
            },
        }

    if provider in {"cfmail", "temp"}:
        base_url = normalize_base_url(coerce_text(payload.get("base_url") or TEMP_WORKER_URL))
        if not base_url:
            raise RuntimeError("请先填写 CFMail Worker 地址")
        admin_password = coerce_text(payload.get("admin_password"))
        site_password = coerce_text(payload.get("site_password"))
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if site_password:
            headers["x-custom-auth"] = site_password
        if admin_password:
            headers["x-admin-auth"] = admin_password
        req_body: dict[str, Any] = {}
        if coerce_text(payload.get("name")):
            req_body["name"] = coerce_text(payload.get("name"))
        if coerce_text(payload.get("domain")):
            req_body["domain"] = coerce_text(payload.get("domain"))
        endpoint = f"{base_url}/admin/new_address" if admin_password else f"{base_url}/api/new_address"
        _, text = _safe_external_http_text(
            endpoint,
            method="POST",
            data=json.dumps(req_body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            timeout=25,
            max_bytes=262144,
        )
        try:
            data = json.loads(text) if text.strip() else {}
        except Exception as exc:
            raise RuntimeError("CFMail 建址返回非 JSON") from exc
        nested = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else {}
        email_addr = first_text(data.get("address") if isinstance(data, dict) else "", data.get("email") if isinstance(data, dict) else "", nested.get("address"), nested.get("email")).lower()
        jwt = first_text(data.get("jwt") if isinstance(data, dict) else "", data.get("token") if isinstance(data, dict) else "", nested.get("jwt"), nested.get("token"))
        if "@" not in email_addr or not jwt:
            raise RuntimeError("CFMail 建址未返回完整邮箱或 JWT")
        category = coerce_text(payload.get("category"))
        line = f"{email_addr}----{jwt}----{base_url}" + (f"----{site_password}" if site_password else "") + (f"----{category}" if category else "")
        return {
            "success": True,
            "provider": "cfmail",
            "account": {
                "source": "temp",
                "email": email_addr,
                "jwt": jwt,
                "base_url": base_url,
                "site_password": site_password,
                "category": category,
                "line": line,
            },
        }

    raise RuntimeError(f"暂不支持的一键建址服务：{provider}")


CF_API_BASE = "https://api.cloudflare.com/client/v4"
CF_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
CF_SCRIPT_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _cf_assert_id(value: Any, label: str = "ID") -> str:
    clean = coerce_text(value)
    if not CF_ID_RE.fullmatch(clean):
        raise RuntimeError(f"{label} 格式无效")
    return clean


def _cf_assert_script_name(value: Any) -> str:
    clean = coerce_text(value)
    if not CF_SCRIPT_RE.fullmatch(clean) or ".." in clean:
        raise RuntimeError("Worker 脚本名称格式无效")
    return clean


def _cf_api_error_message(data: Any, fallback: str = "Cloudflare API 请求失败") -> str:
    if isinstance(data, dict):
        errors = data.get("errors")
        if isinstance(errors, list) and errors:
            msgs = [
                first_text(err.get("message") if isinstance(err, dict) else "", f"Error {err.get('code')}" if isinstance(err, dict) and err.get("code") else "")
                for err in errors
            ]
            joined = "；".join(m for m in msgs if m)
            if joined:
                return joined
        return first_text(data.get("error"), data.get("message"), fallback)
    return fallback


def _cf_multipart_form_settings(settings_json: str) -> tuple[bytes, str]:
    boundary = f"----GamCfBoundary{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="settings"\r\n'
        f"Content-Type: application/json\r\n\r\n"
        f"{settings_json}\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"


def _cf_api_request(
    api_token: str,
    path: str,
    *,
    method: str = "GET",
    json_body: Any = None,
    raw_body: bytes | None = None,
    content_type: str = "",
    allow_statuses: set[int] | None = None,
) -> tuple[bool, int, dict[str, Any]]:
    clean_path = str(path or "")
    if not clean_path.startswith("/") or ".." in clean_path:
        raise RuntimeError("非法 Cloudflare API 路径")
    url = f"{CF_API_BASE}{clean_path}"
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Accept": "application/json",
    }
    data_bytes = None
    if raw_body is not None:
        data_bytes = raw_body
        if content_type:
            headers["Content-Type"] = content_type
    elif json_body is not None:
        data_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    status = 0
    raw_text = ""
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            status = int(resp.status)
            raw_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        raw_text = exc.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"连接 Cloudflare API 失败：{exc.reason}") from exc
    try:
        parsed = json.loads(raw_text) if raw_text.strip() else {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cloudflare 返回非 JSON（HTTP {status}）") from exc
    if not isinstance(parsed, dict):
        parsed = {"result": parsed}
    ok = 200 <= status < 300 and parsed.get("success") is not False
    if not ok:
        if allow_statuses and status in allow_statuses:
            return False, status, parsed
        raise RuntimeError(_cf_api_error_message(parsed, f"Cloudflare API HTTP {status}"))
    return True, status, parsed


def _cf_summarize_bindings(bindings: Any) -> list[dict[str, Any]]:
    if not isinstance(bindings, list):
        return []
    summarized: list[dict[str, Any]] = []
    for item in bindings:
        if not isinstance(item, dict):
            continue
        b_type = coerce_text(item.get("type"))
        name = coerce_text(item.get("name"))
        if b_type == "plain_text":
            summarized.append({"name": name, "type": b_type, "text": str(item.get("text") or ""), "masked": False})
        elif b_type == "json":
            summarized.append({"name": name, "type": b_type, "text": json.dumps(item.get("json")), "masked": False})
        else:
            summarized.append({"name": name, "type": b_type, "text": "", "masked": True})
    return summarized


def _cf_resolve_account_id(api_token: str, raw_account_id: Any) -> tuple[str, list[dict[str, str]]]:
    provided = coerce_text(raw_account_id)
    if provided:
        return _cf_assert_id(provided, "Account ID"), []
    _, _, data = _cf_api_request(api_token, "/accounts?per_page=20")
    raw_accounts = data.get("result") if isinstance(data.get("result"), list) else []
    accounts = [
        {
            "id": coerce_text(item.get("id")),
            "name": coerce_text(item.get("name")),
            "type": coerce_text(item.get("type")),
        }
        for item in raw_accounts
        if isinstance(item, dict) and coerce_text(item.get("id"))
    ]
    if not accounts:
        raise RuntimeError("该 API Token 下未查到 Cloudflare Account ID，请检查权限或手动填写 Account ID")
    return _cf_assert_id(accounts[0]["id"], "Account ID"), accounts


def cf_fleet_action(payload: dict[str, Any]) -> dict[str, Any]:
    action = coerce_text(payload.get("action")).lower()
    api_token = coerce_text(payload.get("api_token") or payload.get("apiToken"))
    if not api_token:
        raise RuntimeError("缺少 Cloudflare API Token")

    if action == "verify":
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_verify = pool.submit(_cf_api_request, api_token, "/user/tokens/verify", allow_statuses={400, 401, 403})
            f_accounts = pool.submit(_cf_api_request, api_token, "/accounts?per_page=20", allow_statuses={401, 403})
            v_ok, _, v_data = f_verify.result()
            _, _, a_data = f_accounts.result()
        raw_accounts = a_data.get("result") if isinstance(a_data.get("result"), list) else []
        accounts = [
            {
                "id": coerce_text(item.get("id")),
                "name": coerce_text(item.get("name")),
                "type": coerce_text(item.get("type")),
            }
            for item in raw_accounts
            if isinstance(item, dict) and coerce_text(item.get("id"))
        ]
        v_res = v_data.get("result") if isinstance(v_data.get("result"), dict) else {}
        token_status = coerce_text(v_res.get("status")) or ("active" if (accounts or v_ok) else "invalid")
        if not v_ok and not accounts:
            raise RuntimeError(_cf_api_error_message(v_data, "API Token 无效或缺少权限"))
        return {
            "success": True,
            "action": action,
            "token_status": token_status,
            "expires_on": coerce_text(v_res.get("expires_on")),
            "accounts": accounts,
            "default_account_id": accounts[0]["id"] if accounts else coerce_text(payload.get("account_id") or payload.get("accountId")),
        }

    if action == "overview":
        account_id, accounts = _cf_resolve_account_id(api_token, payload.get("account_id") or payload.get("accountId"))
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            f_scripts = pool.submit(_cf_api_request, api_token, f"/accounts/{account_id}/workers/scripts", allow_statuses={403, 404})
            f_sub = pool.submit(_cf_api_request, api_token, f"/accounts/{account_id}/workers/subdomain", allow_statuses={403, 404})
            f_dom = pool.submit(_cf_api_request, api_token, f"/accounts/{account_id}/workers/domains", allow_statuses={403, 404})
            f_zones = pool.submit(_cf_api_request, api_token, f"/zones?account.id={urllib.parse.quote(account_id)}&per_page=50", allow_statuses={403, 404})
            s_ok, _, s_data = f_scripts.result()
            _, _, sub_data = f_sub.result()
            _, _, dom_data = f_dom.result()
            z_ok, _, z_data = f_zones.result()
        if not s_ok and not z_ok:
            raise RuntimeError(_cf_api_error_message(s_data if isinstance(s_data, dict) else z_data, "读取账号 Workers 与域名失败，请确认 Token 权限"))
        sub_res = sub_data.get("result") if isinstance(sub_data.get("result"), dict) else {}
        subdomain = coerce_text(sub_res.get("subdomain"))
        workers_raw = s_data.get("result") if isinstance(s_data.get("result"), list) else []
        domains_raw = dom_data.get("result") if isinstance(dom_data.get("result"), list) else []
        zones_raw = z_data.get("result") if isinstance(z_data.get("result"), list) else []
        workers = []
        for item in workers_raw:
            if not isinstance(item, dict):
                continue
            wid = coerce_text(item.get("id") or item.get("script"))
            workers.append({
                "id": wid,
                "created_on": coerce_text(item.get("created_on")),
                "modified_on": coerce_text(item.get("modified_on")),
                "usage_model": coerce_text(item.get("usage_model") or "bundled"),
                "etag": coerce_text(item.get("etag")),
                "workers_dev_url": f"https://{wid}.{subdomain}.workers.dev" if (subdomain and wid) else "",
            })
        domains = [
            {
                "id": coerce_text(item.get("id")),
                "hostname": coerce_text(item.get("hostname")),
                "service": coerce_text(item.get("service")),
                "environment": coerce_text(item.get("environment") or "production"),
                "zone_id": coerce_text(item.get("zone_id")),
                "zone_name": coerce_text(item.get("zone_name")),
            }
            for item in domains_raw
            if isinstance(item, dict)
        ]
        zones = [
            {
                "id": coerce_text(item.get("id")),
                "name": coerce_text(item.get("name")),
                "status": coerce_text(item.get("status")),
                "paused": bool(item.get("paused")),
                "plan": coerce_text(item.get("plan", {}).get("name") if isinstance(item.get("plan"), dict) else ""),
                "name_servers": item.get("name_servers") if isinstance(item.get("name_servers"), list) else [],
            }
            for item in zones_raw
            if isinstance(item, dict)
        ]
        return {
            "success": True,
            "action": action,
            "account_id": account_id,
            "accounts": accounts,
            "subdomain": subdomain,
            "workers": workers,
            "domains": domains,
            "zones": zones,
            "summary": {
                "workers_count": len(workers),
                "domains_count": len(domains),
                "zones_count": len(zones),
            },
        }

    if action == "list-dns":
        zone_id = _cf_assert_id(payload.get("zone_id") or payload.get("zoneId"), "Zone ID")
        _, _, data = _cf_api_request(api_token, f"/zones/{zone_id}/dns_records?per_page=100")
        raw_records = data.get("result") if isinstance(data.get("result"), list) else []
        records = [
            {
                "id": coerce_text(rec.get("id")),
                "type": coerce_text(rec.get("type")),
                "name": coerce_text(rec.get("name")),
                "content": coerce_text(rec.get("content")),
                "proxied": bool(rec.get("proxied")),
                "proxiable": bool(rec.get("proxiable")),
                "ttl": int(rec.get("ttl") or 1),
                "comment": coerce_text(rec.get("comment")),
                "modified_on": coerce_text(rec.get("modified_on")),
            }
            for rec in raw_records
            if isinstance(rec, dict)
        ]
        return {"success": True, "action": action, "zone_id": zone_id, "records": records}

    if action == "upsert-dns":
        zone_id = _cf_assert_id(payload.get("zone_id") or payload.get("zoneId"), "Zone ID")
        rec = payload.get("record") if isinstance(payload.get("record"), dict) else payload
        record_id = coerce_text(rec.get("id") or rec.get("record_id") or rec.get("recordId"))
        r_type = coerce_text(rec.get("type") or "A").upper()
        name = coerce_text(rec.get("name"))
        content = coerce_text(rec.get("content"))
        if not name or not content:
            raise RuntimeError("DNS 记录名称与内容不能为空")
        body: dict[str, Any] = {
            "type": r_type,
            "name": name,
            "content": content,
            "ttl": int(rec.get("ttl") or 1) or 1,
            "proxied": bool(rec.get("proxied")),
        }
        if coerce_text(rec.get("comment")):
            body["comment"] = coerce_text(rec.get("comment"))
        path = (
            f"/zones/{zone_id}/dns_records/{_cf_assert_id(record_id, 'Record ID')}"
            if record_id
            else f"/zones/{zone_id}/dns_records"
        )
        _, _, res_data = _cf_api_request(api_token, path, method="PUT" if record_id else "POST", json_body=body)
        return {"success": True, "action": action, "zone_id": zone_id, "record": res_data.get("result") or body}

    if action == "delete-dns":
        zone_id = _cf_assert_id(payload.get("zone_id") or payload.get("zoneId"), "Zone ID")
        record_id = _cf_assert_id(payload.get("record_id") or payload.get("recordId"), "Record ID")
        _cf_api_request(api_token, f"/zones/{zone_id}/dns_records/{record_id}", method="DELETE")
        return {"success": True, "action": action, "zone_id": zone_id, "record_id": record_id, "deleted": True}

    if action == "worker-settings":
        account_id, _ = _cf_resolve_account_id(api_token, payload.get("account_id") or payload.get("accountId"))
        script_name = _cf_assert_script_name(payload.get("script_name") or payload.get("scriptName"))
        _, _, res_data = _cf_api_request(
            api_token,
            f"/accounts/{account_id}/workers/scripts/{urllib.parse.quote(script_name, safe='')}/settings",
        )
        result_obj = res_data.get("result") if isinstance(res_data.get("result"), dict) else {}
        return {
            "success": True,
            "action": action,
            "account_id": account_id,
            "script_name": script_name,
            "bindings": _cf_summarize_bindings(result_obj.get("bindings")),
            "compatibility_date": coerce_text(result_obj.get("compatibility_date")),
        }

    if action == "update-worker-vars":
        account_id, _ = _cf_resolve_account_id(api_token, payload.get("account_id") or payload.get("accountId"))
        script_name = _cf_assert_script_name(payload.get("script_name") or payload.get("scriptName"))
        _, _, cur_data = _cf_api_request(
            api_token,
            f"/accounts/{account_id}/workers/scripts/{urllib.parse.quote(script_name, safe='')}/settings",
            allow_statuses={404},
        )
        cur_result = cur_data.get("result") if isinstance(cur_data.get("result"), dict) else {}
        existing_bindings = cur_result.get("bindings") if isinstance(cur_result.get("bindings"), list) else []
        preserved = []
        for b in existing_bindings:
            if not isinstance(b, dict):
                continue
            b_type = coerce_text(b.get("type"))
            if b_type == "plain_text":
                continue
            if b_type == "secret_text" and coerce_text(b.get("name")):
                preserved.append({"name": coerce_text(b.get("name")), "type": "secret_text"})
            else:
                preserved.append(b)

        raw_vars = payload.get("vars")
        next_plain: list[dict[str, str]] = []
        if isinstance(raw_vars, list):
            for item in raw_vars:
                if isinstance(item, dict) and coerce_text(item.get("name")):
                    next_plain.append({"name": coerce_text(item.get("name")), "type": "plain_text", "text": str(item.get("text") or "")})
        elif isinstance(raw_vars, dict):
            for k, v in raw_vars.items():
                key_name = coerce_text(k)
                if key_name:
                    next_plain.append({"name": key_name, "type": "plain_text", "text": "" if v is None else str(v)})
        else:
            raise RuntimeError("缺少 vars 环境变量对象")

        next_settings = {"bindings": [*preserved, *next_plain]}
        raw_body, content_type = _cf_multipart_form_settings(json.dumps(next_settings, ensure_ascii=False))
        _, _, patch_data = _cf_api_request(
            api_token,
            f"/accounts/{account_id}/workers/scripts/{urllib.parse.quote(script_name, safe='')}/settings",
            method="PATCH",
            raw_body=raw_body,
            content_type=content_type,
        )
        patch_res = patch_data.get("result") if isinstance(patch_data.get("result"), dict) else {}
        return {
            "success": True,
            "action": action,
            "account_id": account_id,
            "script_name": script_name,
            "bindings": _cf_summarize_bindings(patch_res.get("bindings") or next_settings["bindings"]),
        }

    raise RuntimeError(f"不支持的 Cloudflare 操作：{action or '(空)'}")


def extract_codes_from_structured_payload(raw_or_obj: Any) -> tuple[list[str], list[str]]:
    preferred: list[str] = []
    text_values: list[str] = []

    def visit(value: Any, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                lower = str(key).strip().lower()
                if lower in {"code", "otp", "verification_code", "verificationcode"}:
                    if isinstance(child, (str, int)):
                        cleaned = str(child).strip()
                        if cleaned and cleaned != "0" and re.fullmatch(r"[A-Za-z0-9-]{4,12}", cleaned):
                            preferred.append(cleaned)
                            continue
                if lower in {"text", "html", "body", "subject", "content", "message", "textbody", "htmlbody", "preview"}:
                    if isinstance(child, str) and child.strip():
                        text_values.append(child)
                visit(child, depth + 1)
            return
        if isinstance(value, list):
            for idx, child in enumerate(value):
                if idx >= 100:
                    break
                visit(child, depth + 1)
            return
        if isinstance(value, str) and value.strip():
            text_values.append(value)

    decoded = raw_or_obj
    if isinstance(raw_or_obj, str):
        try:
            decoded = json.loads(raw_or_obj)
        except Exception:
            decoded = raw_or_obj
    visit(decoded, 0)

    seen: set[str] = set()
    codes: list[str] = []
    for item in preferred:
        if item not in seen:
            seen.add(item)
            codes.append(item)
    for snippet in text_values:
        for code in extract_codes(snippet):
            if code not in seen:
                seen.add(code)
                codes.append(code)
    return codes[:10], text_values


def _icloud_base_and_query(raw_url: str) -> tuple[str, dict[str, str]]:
    clean = normalize_base_url(raw_url)
    parsed = urllib.parse.urlsplit(clean)
    path = parsed.path.rstrip("/")
    query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    for endpoint in ("/api/user/email", "/api/user/mail"):
        if path.lower().endswith(endpoint):
            path = path[:-len(endpoint)].rstrip("/")
            break
    root = urllib.parse.urlunsplit((parsed.scheme or "https", parsed.netloc, path, "", "")).rstrip("/")
    return root, query


def _normalize_external_api_rows(raw_text: str, *, default_sender: str = "", default_subject: str = "") -> list[dict[str, Any]]:
    try:
        data = json.loads(raw_text) if raw_text.strip() else {}
    except Exception:
        return [{"text": raw_text, "sender": default_sender, "subject": default_subject}]
    if isinstance(data, dict) and "data" not in data:
        has_body = any(
            data.get(k)
            for k in (
                "messages", "mails", "mail", "items", "results",
                "content", "text", "textBody", "html", "htmlBody", "body",
                "subject", "from", "from_address", "sender",
            )
        )
        if not has_body:
            vc = data.get("verificationCode")
            raw_code = data.get("code")
            code_val = vc if vc not in (None, "", 0) else raw_code
            if code_val in (None, "", 0):
                return []
            cleaned = str(code_val).strip()
            if not cleaned or cleaned == "0":
                return []
            return [{"code": cleaned, "subject": default_subject or f"验证码 {cleaned}", "text": f"验证码: {cleaned}", "sender": default_sender}]
    body = data.get("data") if isinstance(data, dict) and "data" in data else data
    if isinstance(body, dict):
        for key in ("messages", "mails", "mail", "items", "results", "content"):
            if isinstance(body.get(key), list):
                body = body[key]
                break
    if not body:
        return []
    if isinstance(body, list):
        return [dict(item) if isinstance(item, dict) else {"text": str(item)} for item in body if isinstance(item, (dict, str))]
    if isinstance(body, dict):
        return [dict(body)]
    return []


def fetch_icloud_api_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    raw_url = coerce_text(account.imap_host or account.pop3_host)
    if not raw_url:
        raise RuntimeError("iCloud API 取信需要配置接口地址或独立分享链接")
    if not raw_url.lower().startswith(("http://", "https://")):
        raw_url = f"https://{raw_url}"
    parsed_path = urllib.parse.urlsplit(raw_url).path.lower()
    if any(token in parsed_path for token in ("/s/", "/api/share/", "/m/")):
        try:
            _, text = _safe_external_http_text(raw_url, timeout=30)
        except Exception as exc:
            raise RuntimeError(f"iCloud Mail fetch failed: {exc}") from exc
        rows = _normalize_external_api_rows(text, default_sender="icloud-api", default_subject="iCloud 分享收信")
    else:
        base, pasted_query = _icloud_base_and_query(raw_url)
        api_key = coerce_text(account.password or pasted_query.get("apikey"))
        if not api_key or "@" not in account.email:
            raise RuntimeError("iCloud API 取信需要邮箱地址和 API 密钥，或独立取信链接")
        query = urllib.parse.urlencode({"email": account.email, "apikey": api_key})
        target_url = f"{base}/api/user/mail?{query}"
        try:
            _, text = _safe_external_http_text(target_url, timeout=30)
        except Exception as exc:
            # Never echo apikey in error text
            raise RuntimeError(f"iCloud Mail fetch failed: {exc}") from exc
        try:
            parsed_json = json.loads(text) if text.strip() else {}
        except Exception:
            parsed_json = {}
        if isinstance(parsed_json, dict) and parsed_json.get("code") == 0 and "data" not in parsed_json:
            rows = []
        else:
            rows = _normalize_external_api_rows(text, default_sender="icloud-api", default_subject="iCloud API 收信")

    messages: list[dict[str, Any]] = []
    for idx, item in enumerate(rows[:max(limit, 1)]):
        subject = first_text(item.get("subject"), item.get("title"), "iCloud 邮件")
        sender = first_text(item.get("from"), item.get("from_address"), item.get("sender"), "icloud-api")
        raw_html = first_text(item.get("htmlBody"), item.get("html"))
        raw_body = first_text(item.get("textBody"), item.get("text"), item.get("body"), item.get("content"))
        if not raw_body and item.get("code"):
            raw_body = f"验证码: {item.get('code')}"
        if not raw_body and not raw_html:
            raw_body = json.dumps(item, ensure_ascii=False)
        if sender_filter and sender_filter.lower() not in f"{sender} {subject} {raw_body}".lower():
            continue
        structured_codes, _ = extract_codes_from_structured_payload(item)
        normalized = normalize_message(
            source="generic",
            account=account.email,
            provider="icloud-api",
            folder="inbox",
            mid=first_text(item.get("id"), item.get("messageId"), f"icloud-{idx}"),
            sender=decode_mime_header(sender),
            subject=decode_mime_header(subject),
            body=raw_body,
            html_body=raw_html,
            received_at=first_text(item.get("created_at"), item.get("date"), item.get("received_at"), iso_now()),
            web_link=raw_url if any(token in parsed_path for token in ("/s/", "/api/share/", "/m/")) else base,
        )
        if structured_codes:
            existing_codes = list(normalized.get("codes") or [])
            for c in reversed(structured_codes):
                if c not in existing_codes:
                    existing_codes.insert(0, c)
            normalized["codes"] = existing_codes[:10]
        messages.append(normalized)
    return messages[:limit]


def fetch_external_api_messages(account: GenericMailAccount, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    raw_url = coerce_text(account.imap_host or account.pop3_host)
    if not raw_url:
        raise RuntimeError("外部 API 取码需要配置 API URL")
    if not raw_url.lower().startswith(("http://", "https://")):
        raw_url = f"https://{raw_url}"
    filled_url = raw_url
    for placeholder, replacement in (
        ("{email}", urllib.parse.quote(account.email or "", safe="")),
        ("{token}", urllib.parse.quote(account.password or "", safe="")),
        ("{username}", urllib.parse.quote(account.username or account.email or "", safe="")),
    ):
        if placeholder in filled_url:
            filled_url = filled_url.replace(placeholder, replacement)

    headers: dict[str, str] = {}
    secret = coerce_text(account.password)
    if secret and "{token}" not in raw_url:
        headers["Authorization"] = f"Bearer {secret}"
        headers["X-API-Key"] = secret
    try:
        _, text = _safe_external_http_text(filled_url, headers=headers, timeout=20, max_bytes=262144)
    except Exception as exc:
        raise RuntimeError(f"外部 API 取码失败: {exc}") from exc

    rows = _normalize_external_api_rows(text, default_sender="external-api", default_subject="外部 API 取码")
    if not rows and text.strip():
        structured_codes, _ = extract_codes_from_structured_payload(text)
        if structured_codes:
            rows = [{"code": structured_codes[0], "text": text[:4000], "subject": f"外部取码 {structured_codes[0]}"}]

    messages: list[dict[str, Any]] = []
    for idx, item in enumerate(rows[:max(limit, 1)]):
        subject = first_text(item.get("subject"), item.get("title"), "外部 API 邮件")
        sender = first_text(item.get("from"), item.get("from_address"), item.get("sender"), "external-api")
        raw_html = first_text(item.get("htmlBody"), item.get("html"))
        raw_body = first_text(item.get("textBody"), item.get("text"), item.get("body"), item.get("content"))
        if not raw_body and item.get("code"):
            raw_body = f"验证码: {item.get('code')}"
        if not raw_body and not raw_html:
            raw_body = json.dumps(item, ensure_ascii=False)
        if sender_filter and sender_filter.lower() not in f"{sender} {subject} {raw_body}".lower():
            continue
        structured_codes, _ = extract_codes_from_structured_payload(item)
        normalized = normalize_message(
            source="generic",
            account=account.email,
            provider="external-api",
            folder="inbox",
            mid=first_text(item.get("id"), item.get("messageId"), f"ext-{idx}"),
            sender=decode_mime_header(sender),
            subject=decode_mime_header(subject),
            body=raw_body,
            html_body=raw_html,
            received_at=first_text(item.get("created_at"), item.get("date"), item.get("received_at"), iso_now()),
            web_link=filled_url.split("?", 1)[0],
        )
        if structured_codes:
            existing_codes = list(normalized.get("codes") or [])
            for c in reversed(structured_codes):
                if c not in existing_codes:
                    existing_codes.insert(0, c)
            normalized["codes"] = existing_codes[:10]
        messages.append(normalized)
    return messages[:limit]


def fetch_generic_messages(account: GenericMailAccount, provider: str, *, limit: int, sender_filter: str = "") -> tuple[list[dict[str, Any]], str]:
    account = normalize_generic_account(account)
    mode = normalize_generic_mail_mode(provider if provider in {"imap", "pop3", "cloudmail", "luckmail", "inbucket", "icloud-api", "external-api"} else account.mode)
    if mode == "icloud-api":
        return fetch_icloud_api_messages(account, limit=limit, sender_filter=sender_filter), "icloud-api"
    if mode == "external-api":
        return fetch_external_api_messages(account, limit=limit, sender_filter=sender_filter), "external-api"
    if mode == "cloudmail":
        return fetch_cloudmail_messages(account, limit=limit, sender_filter=sender_filter), "cloudmail"
    if mode == "luckmail":
        return fetch_luckmail_messages(account, limit=limit, sender_filter=sender_filter), "luckmail"
    if mode == "inbucket":
        return fetch_inbucket_messages(account, limit=limit, sender_filter=sender_filter), "inbucket"
    if mode == "pop3":
        return fetch_generic_pop3_messages(account, limit=limit, sender_filter=sender_filter), "pop3"
    errors: list[str] = []
    try:
        return fetch_generic_imap_messages(account, limit=limit, sender_filter=sender_filter), "imap"
    except Exception as exc:
        errors.append(f"imap: {exc}")
        if mode == "imap":
            raise
    try:
        return fetch_generic_pop3_messages(account, limit=limit, sender_filter=sender_filter), "pop3"
    except Exception as exc:
        errors.append(f"pop3: {exc}")
    raise RuntimeError("; ".join(errors) or "generic mail fetch failed")


def decode_mime_header(value: str) -> str:
    pieces: list[str] = []
    for part, enc in decode_header(value):
        if isinstance(part, bytes):
            pieces.append(decode_bytes(part, enc))
        else:
            pieces.append(part)
    return "".join(pieces)


def decode_bytes(payload: bytes, charset: str | None = None) -> str:
    candidates = []
    if charset:
        candidates.append(charset)
    candidates.extend(["utf-8", "gb18030", "gbk", "big5", "latin-1"])
    seen: set[str] = set()
    for encoding in candidates:
        normalized = encoding.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        try:
            return payload.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return payload.decode(charset or "utf-8", errors="replace")


def decode_message_part(part: email_lib.message.Message) -> str:
    payload = part.get_payload(decode=True)
    if isinstance(payload, bytes):
        return decode_bytes(payload, part.get_content_charset())
    fallback = part.get_payload()
    return fallback if isinstance(fallback, str) else ""


def extract_body_parts(msg: email_lib.message.Message) -> tuple[str, str]:
    plain_chunks: list[str] = []
    html_chunks: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type not in ("text/plain", "text/html"):
                continue
            text = decode_message_part(part)
            if not text:
                continue
            if content_type == "text/plain":
                plain_chunks.append(text)
            else:
                html_chunks.append(text)
    else:
        text = decode_message_part(msg)
        if msg.get_content_type() == "text/html":
            html_chunks.append(text)
        else:
            plain_chunks.append(text)
    return "\n".join(plain_chunks), "\n".join(html_chunks)


def extract_body(msg: email_lib.message.Message) -> str:
    plain, html_body = extract_body_parts(msg)
    return plain or strip_html(html_body)


def normalize_raw_email(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if "\\r\\n" in text and "\r\n" not in text:
        text = text.replace("\\r\\n", "\r\n").replace("\\n", "\n")
    if re.search(r"^[A-Za-z0-9_-]+:", text, flags=re.M):
        return text
    compact = re.sub(r"\s+", "", text)
    if len(compact) >= 24 and len(compact) % 4 == 0 and re.fullmatch(r"[A-Za-z0-9+/=]+", compact):
        try:
            decoded = base64.b64decode(compact, validate=True)
            decoded_text = decode_bytes(decoded)
            if re.search(r"^[A-Za-z0-9_-]+:", decoded_text, flags=re.M):
                return decoded_text
        except Exception:
            pass
    return text


def parse_raw_email(raw: str) -> tuple[str, str, str, str, str]:
    normalized = normalize_raw_email(raw)
    if not normalized:
        return "", "", "", "", ""
    try:
        msg = email_lib.message_from_string(normalized)
    except Exception:
        return "", "", "", "", ""
    plain, html_body = extract_body_parts(msg)
    return (
        decode_mime_header(msg.get("Subject", "")),
        decode_mime_header(msg.get("From", "")),
        plain or strip_html(html_body),
        sanitize_email_html(html_body),
        msg.get("Date", ""),
    )


def first_text(*values: Any) -> str:
    for value in values:
        text = coerce_text(value)
        if text:
            return text
    return ""


def normalize_message(**kwargs: Any) -> dict[str, Any]:
    subject = coerce_text(kwargs.get("subject"))
    body_text = strip_html(coerce_text(kwargs.get("body")))
    html_body = sanitize_email_html(coerce_text(kwargs.get("html_body")))
    html_text = strip_html(html_body)
    if not body_text and html_body:
        body_text = html_text
    text = strip_html(f"{subject}\n{body_text}\n{html_text}")
    links = extract_links(f"{body_text}\n{html_body}")
    codes = extract_codes(text)
    classification_text = f"{kwargs.get('sender', '')} {subject} {text}"
    mail_type = normalize_mail_type("", classification_text)
    mail_service = normalize_mail_service("", classification_text)
    return {
        **kwargs,
        "source": kwargs.get("source", "microsoft"),
        "mail_type": mail_type,
        "mail_type_label": MAIL_TYPE_LABELS.get(mail_type, "other"),
        "mail_service": mail_service,
        "mail_service_label": MAIL_SERVICE_LABELS.get(mail_service, "其他"),
        "body": body_text[:6000],
        "html_body": html_body[:200000],
        "preview": " ".join((body_text or subject).split())[:260],
        "codes": codes,
        "links": links[:12],
    }


def normalize_mail_type(value: Any, text: str = "") -> str:
    raw = coerce_text(value).strip().lower()
    haystack = f"{raw} {coerce_text(text)}".lower()
    if any(word in haystack for word in [
        "access deactivated",
        "account deactivated",
        "deleted or deactivated",
        "deactivated",
        "disabled",
        "banned",
        "suspended",
        "封禁",
        "停用",
        "禁用",
    ]):
        return "banned"
    if (
        any(word in haystack for word in [
            "verify",
            "verification",
            "otp",
            "confirm",
            "验证码",
            "安全代码",
            "認証コード",
            "認証番号",
            "検証コード",
            "確認コード",
            "ワンタイム",
            "一時ログインコード",
        ])
        and re.search(r"\b\d{4,8}\b", haystack)
    ):
        return "verification"
    if any(word in haystack for word in ["invite", "invitation", "join", "team", "邀请"]):
        return "invite"
    if any(word in haystack for word in ["security", "alert", "sign-in", "login", "unusual", "安全", "登录", "multi-factor", "mfa"]):
        return "security"
    if any(word in haystack for word in [
        "images",
        "image",
        "reimagine",
        "plus plan",
        "start creating",
        "launch",
        "promo",
        "promotion",
        "newsletter",
        "digest",
        "update",
        "introducing",
        "通知",
        "订阅",
        "推广",
    ]):
        return "promotion"
    if raw == "reset":
        return "security"
    if raw in {"billing", "newsletter"}:
        return "promotion"
    return raw if raw in {"verification", "invite", "security", "promotion", "banned", "other"} else "other"


def normalize_mail_service(value: Any, text: str = "") -> str:
    raw = coerce_text(value).strip().lower()
    haystack = f"{raw} {coerce_text(text)}".lower()
    patterns = [
        ("openai", ["openai.com", "chatgpt.com", "chatgpt", "openai"]),
        ("microsoft", ["microsoft.com", "accountprotection.microsoft.com", "outlook.com", "office365", "microsoft"]),
        ("google", ["google.com", "gmail.com", "google"]),
        ("apple", ["apple.com", "icloud.com", "apple id", "icloud"]),
        ("github", ["github.com", "github"]),
        ("cloudflare", ["cloudflare.com", "cloudflare"]),
        ("amazon", ["amazon.com", "amazonaws.com", "aws.amazon.com", "amazon web services"]),
        ("discord", ["discord.com", "discord"]),
    ]
    for service, needles in patterns:
        if any(needle in haystack for needle in needles):
            return service
    return raw if raw in MAIL_SERVICE_LABELS else "other"


def sanitize_email_html(value: str) -> str:
    text = str(value or "")
    if not text:
        return ""
    text = re.sub(r"<\s*(script|iframe|object|embed|form|input|button|select|textarea)\b.*?</\s*\1\s*>", "", text, flags=re.I | re.S)
    text = re.sub(r"<\s*(script|iframe|object|embed|form|input|button|select|textarea|meta)\b[^>]*>", "", text, flags=re.I | re.S)
    text = re.sub(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", text, flags=re.I)
    text = re.sub(r"\s+(href|src)\s*=\s*(['\"])\s*javascript:[^'\"]*\2", "", text, flags=re.I)
    text = re.sub(r"\s+(href|src)\s*=\s*javascript:[^\s>]+", "", text, flags=re.I)
    return text


def strip_html(text: str) -> str:
    text = re.sub(r"<(script|style).*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def extract_links(text: str) -> list[str]:
    links = re.findall(r"https?://[^\s<>'\")]+", text)
    clean: list[str] = []
    seen: set[str] = set()
    for link in links:
        link = link.rstrip(".,;]")
        if link not in seen:
            seen.add(link)
            clean.append(link)
    return clean


def extract_codes(text: str) -> list[str]:
    clean = strip_html(text or "") if "<" in str(text or "") else str(text or "")
    found: list[str] = []
    seen: set[str] = set()
    for pattern in CODE_PATTERNS:
        for match in re.finditer(pattern, clean, flags=re.I):
            code = match.group(1)
            if code.lower() in {"ffffff", "000000"}:
                continue
            if "-" in code:
                if not (re.search(r"[A-Za-z]", code) and re.search(r"\d", code)):
                    continue
            elif not code.isdigit() and not (re.search(r"[A-Za-z]", code) and re.search(r"\d", code)):
                continue
            if code not in seen:
                seen.add(code)
                found.append(code)
    return found[:10]


def classify_mail(text: str) -> str:
    return normalize_mail_type("", text)



def filter_messages(messages: list[dict[str, Any]], payload: dict[str, Any]) -> list[dict[str, Any]]:
    query = str(payload.get("query", "")).strip().lower()
    sender = str(payload.get("sender", "")).strip().lower()
    source = str(payload.get("source", "all")).strip().lower()
    mail_type = str(payload.get("mail_type", "all")).strip().lower()
    service = str(payload.get("service", "all")).strip().lower()
    category = str(payload.get("category", "all")).strip().lower()
    account = str(payload.get("account", "")).strip().lower()
    accounts_filter = {
        coerce_text(item).lower()
        for item in payload.get("accounts", [])
        if "@" in coerce_text(item)
    } if isinstance(payload.get("accounts"), list) else set()
    filtered = []
    for message in messages:
        haystack = " ".join(str(message.get(key, "")) for key in [
            "account", "sender", "subject", "preview", "body", "folder", "provider", "mail_type_label", "mail_service_label"
        ]).lower()
        if query and query not in haystack:
            continue
        if sender and sender not in str(message.get("sender", "")).lower():
            continue
        if source != "all" and source != str(message.get("source", "")).lower():
            continue
        normalized_message_type = normalize_mail_type(
            message.get("mail_type"),
            " ".join(str(message.get(key, "")) for key in [
                "sender", "subject", "preview", "body", "html_body", "mail_type_label",
            ]),
        )
        if mail_type != "all" and mail_type != normalized_message_type:
            continue
        normalized_service = normalize_mail_service(
            message.get("mail_service"),
            " ".join(str(message.get(key, "")) for key in [
                "sender", "subject", "preview", "body", "html_body", "mail_service_label",
            ]),
        )
        message["mail_service"] = normalized_service
        message["mail_service_label"] = MAIL_SERVICE_LABELS.get(normalized_service, "其他")
        if service != "all" and service != normalized_service:
            continue
        if category != "all" and category != str(message.get("category", "")).lower():
            continue
        message_account = str(message.get("account", "")).strip().lower()
        if accounts_filter and message_account not in accounts_filter:
            continue
        if account and account not in message_account:
            continue
        filtered.append(message)
    return sorted(filtered, key=message_sort_value, reverse=True)


def temp_headers(address: TempAddress) -> dict[str, str]:
    headers = {
        **DEFAULT_HTTP_HEADERS,
        "Authorization": f"Bearer {address.jwt}",
    }
    if address.site_password:
        headers["x-custom-auth"] = address.site_password
    return headers


def _request_temp_mails_endpoint(url: str, address: TempAddress) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=temp_headers(address))
    try:
        with urlopen_with_dns_retry(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="ignore")
        if exc.code == 404:
            raise FileNotFoundError(f"HTTP 404: {text[:220]}") from exc
        if exc.code in {401, 403} and "Invalid address credential" in text:
            raise RuntimeError("临时邮箱 JWT/地址凭证无效：Invalid address credential") from exc
        raise RuntimeError(f"临时邮箱 API 返回 HTTP {exc.code}：{text[:220]}") from exc
    except urllib.error.URLError as exc:
        if is_dns_error(exc):
            try:
                return http_json_via_ip_fallback(url, headers=temp_headers(address), timeout=30)
            except urllib.error.HTTPError as fallback_http:
                text = fallback_http.read().decode("utf-8", errors="ignore")
                if fallback_http.code == 404:
                    raise FileNotFoundError(f"HTTP 404: {text[:220]}") from fallback_http
                if fallback_http.code in {401, 403} and "Invalid address credential" in text:
                    raise RuntimeError("临时邮箱 JWT/地址凭证无效：Invalid address credential") from fallback_http
                raise RuntimeError(f"临时邮箱 API 返回 HTTP {fallback_http.code}：{text[:220]}") from fallback_http
            except Exception as fallback_exc:
                raise RuntimeError(f"{network_error_message(url, exc)}；IP 兜底也失败：{fallback_exc}") from fallback_exc
        raise RuntimeError(network_error_message(url, exc)) from exc


def fetch_temp_messages(address: TempAddress, *, limit: int, sender_filter: str = "") -> list[dict[str, Any]]:
    if not address.base_url or not address.jwt:
        raise RuntimeError("Temp address requires base_url and jwt")
    base_url = normalize_temp_worker_url(address.base_url).rstrip("/")
    params = urllib.parse.urlencode({
        "limit": str(max(limit, 1)),
        "offset": "0",
    })
    parsed_url = f"{base_url}/api/parsed_mails?{params}"
    legacy_url = f"{base_url}/api/mails?{params}"
    try:
        payload = _request_temp_mails_endpoint(parsed_url, address)
    except FileNotFoundError:
        try:
            payload = _request_temp_mails_endpoint(legacy_url, address)
        except FileNotFoundError as exc:
            raise RuntimeError(f"临时邮箱 API 返回 HTTP 404：{exc}") from exc
    rows = payload.get("results", []) if isinstance(payload, dict) else []
    messages: list[dict[str, Any]] = []
    for item in rows:
        raw = str(item.get("raw") or item.get("raw_blob") or "")
        parsed_subject, parsed_sender, parsed_body, parsed_html, parsed_date = parse_raw_email(raw)
        subject = first_text(parsed_subject, item.get("subject"))
        sender = first_text(parsed_sender, item.get("source"), item.get("from"))
        body = first_text(parsed_body, item.get("body"), item.get("content"), item.get("html"), item.get("text"))
        html_body = first_text(parsed_html, item.get("html"))
        if not body:
            body = json.dumps(item, ensure_ascii=False)
        if sender_filter and sender_filter.lower() not in f"{sender} {subject} {body}".lower():
            continue
        messages.append(normalize_message(
            source="temp",
            account=address.email,
            provider="cf-temp",
            folder="inbox",
            mid=str(item.get("id", "")),
            sender=decode_mime_header(sender),
            subject=decode_mime_header(subject),
            body=body,
            html_body=html_body,
            received_at=first_text(item.get("created_at"), item.get("date"), parsed_date),
            web_link=f"{base_url}/?jwt={urllib.parse.quote(address.jwt)}",
        ))
    return messages[:limit]


def remove_cached_message(message: dict[str, Any], path: Path = MESSAGES_FILE) -> bool:
    key = message_key(message)
    messages = load_messages(path)
    kept = [item for item in messages if message_key(item) != key]
    if len(kept) == len(messages):
        return False
    save_messages(kept, path)
    return True


def delete_cached_mail_message(message: dict[str, Any], path: Path = MESSAGES_FILE) -> dict[str, Any]:
    if not isinstance(message, dict):
        raise RuntimeError("缺少要删除的邮件")
    email_addr = coerce_text(message.get("account"))
    if "@" not in email_addr:
        raise RuntimeError("邮件缺少所属邮箱，无法定位缓存")
    cache_removed = remove_cached_message(message, path)
    return {
        "success": True,
        "deleted": cache_removed,
        "cache_removed": cache_removed,
        "message": "已从工具缓存清理，不会删除远端真实邮箱邮件",
    }


def delete_cached_mail_messages(payload: dict[str, Any], path: Path = MESSAGES_FILE) -> dict[str, Any]:
    messages = load_messages(path)
    raw_messages = payload.get("messages")
    if isinstance(raw_messages, list) and raw_messages:
        targets = [item for item in raw_messages if isinstance(item, dict)]
    else:
        filter_payload = payload.get("filter")
        if not isinstance(filter_payload, dict):
            raise RuntimeError("缺少要删除的邮件筛选条件")
        targets = filter_messages(messages, filter_payload)
    target_keys = {message_key(item) for item in targets}
    if not target_keys:
        return {
            "success": True,
            "deleted": 0,
            "cache_removed": 0,
            "message": "没有匹配到需要清理的缓存邮件",
        }
    kept = [item for item in messages if message_key(item) not in target_keys]
    deleted = len(messages) - len(kept)
    if deleted:
        save_messages(kept, path)
    return {
        "success": True,
        "deleted": deleted,
        "cache_removed": deleted,
        "message": "已从工具缓存批量清理，不会删除远端真实邮箱邮件",
    }


def delete_transient_client_mail_message(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "success": True,
        "deleted": False,
        "cache_removed": False,
        "message": "当前浏览器缓存已在前端清理，不会删除远端真实邮箱邮件",
    }


def delete_stored_mail_message(payload: dict[str, Any], path: Path = MESSAGES_FILE) -> dict[str, Any]:
    if isinstance(payload.get("messages"), list) or isinstance(payload.get("filter"), dict):
        return delete_cached_mail_messages(payload, path)
    return delete_cached_mail_message(payload.get("message") or {}, path)


def delete_workspace_mail_messages(payload: dict[str, Any], workspace_id: str) -> dict[str, Any]:
    return workspace_state().delete_messages_state(
        workspace_id,
        payload,
        filter_messages=filter_messages,
    )


def extract_header_value(raw: str, header: str) -> str:
    if not raw:
        return ""
    match = re.search(rf"^{re.escape(header)}:\s*(.+?)(?:\r?\n(?![ \t])|\Z)", raw, flags=re.I | re.M | re.S)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()


def classify_mail_fetch_error(raw: str, source: str = "") -> dict[str, Any]:
    return provider_classify_mail_fetch_error(raw, source)


def apply_mail_fetch_result_fields(target: MailAccount | TempAddress | GenericMailAccount, result: dict[str, Any]) -> None:
    target.last_status = "ok" if result.get("ok") else "error"
    target.last_check_at = coerce_text(result.get("checked_at") or iso_now())
    target.last_message_count = int(result.get("message_count") or 0)
    target.last_error = coerce_text(result.get("error") or "")
    target.last_error_code = coerce_text(result.get("error_code") or "")
    target.last_error_label = coerce_text(result.get("error_label") or "")
    target.last_error_hint = coerce_text(result.get("error_hint") or "")


def mail_fetch_error_result(kind: str, target: MailAccount | TempAddress | GenericMailAccount, message: str, *, elapsed_ms: int = 0) -> dict[str, Any]:
    detail = classify_mail_fetch_error(f"{kind}: {message}", kind)
    result = {
        "source": kind,
        "provider": "temp" if kind == "temp" else getattr(target, "mode", "auto"),
        "email": getattr(target, "email", ""),
        "ok": False,
        "checked_at": iso_now(),
        "elapsed_ms": elapsed_ms,
        "message_count": 0,
        "messages": [],
        "errors": [f"{kind}: {message}"],
        "error": detail["error_detail"],
        "error_code": detail["error_code"],
        "error_label": detail["error_label"],
        "error_hint": detail["error_hint"],
        "retryable": detail["retryable"],
    }
    apply_mail_fetch_result_fields(target, result)
    return result


def microsoft_provider_sequence(provider: str) -> list[str]:
    return provider_microsoft_provider_sequence(provider)


def pick_microsoft_fetch_error_detail(errors: list[str]) -> dict[str, Any]:
    if not errors:
        return {}
    details = [classify_mail_fetch_error(item, "microsoft") for item in errors if coerce_text(item)]
    if not details:
        return {}
    priority = {
        "outlook_credential_format": 90,
        "outlook_client_mismatch": 85,
        "outlook_reauth_required": 80,
        "outlook_scope_missing": 75,
        "outlook_refresh_expired": 70,
        "graph_token_failed": 60,
        "imap_token_failed": 60,
        "graph_fetch_failed": 50,
        "imap_fetch_failed": 50,
        "network_tls_eof": 40,
        "network_failed": 35,
        "dns_failed": 30,
        "mail_fetch_timeout": 25,
        "mail_fetch_failed": 10,
    }
    best = max(details, key=lambda item: priority.get(coerce_text(item.get("error_code")), 0))
    if len(errors) > 1:
        attempted = " / ".join([
            "IMAP" if err.startswith("imap:") else
            "Graph" if err.startswith("graph:") else
            "Outlook API" if err.startswith("outlook:") else
            "Microsoft"
            for err in errors
        ])
        hint = coerce_text(best.get("error_hint"))
        best = dict(best)
        best["error_hint"] = f"已尝试 {attempted}。{hint}" if hint else f"已尝试 {attempted}。"
    return best


def fetch_for_account(account: MailAccount, provider: str, limit: int, sender_filter: str) -> dict[str, Any]:
    started = time.perf_counter()
    errors: list[str] = []
    messages: list[dict[str, Any]] = []
    checked_at = iso_now()
    used_provider = ""
    providers = microsoft_provider_sequence(provider)
    for current in providers:
        for attempt in range(MICROSOFT_PROVIDER_RETRIES + 1):
            try:
                if current == "graph":
                    messages = fetch_graph_messages(account, limit=limit, sender_filter=sender_filter)
                elif current == "imap":
                    messages = fetch_imap_messages(account, limit=limit, sender_filter=sender_filter)
                elif current == "outlook":
                    messages = fetch_outlook_api_messages(account, limit=limit, sender_filter=sender_filter)
                else:
                    raise RuntimeError(f"Unsupported provider: {current}")
                account.last_status = "ok"
                account.last_error = ""
                used_provider = current
                break
            except Exception as exc:
                error_text = str(exc)
                account.last_status = "error"
                account.last_error = error_text[:500]
                detail = classify_mail_fetch_error(error_text, "microsoft")
                if not detail.get("retryable") or attempt >= MICROSOFT_PROVIDER_RETRIES:
                    errors.append(f"{current}: {error_text}")
                    break
                time.sleep(0.75 * (attempt + 1))
        if used_provider:
            break
    account.last_check_at = checked_at
    detail = pick_microsoft_fetch_error_detail(errors) if account.last_status != "ok" else {}
    result = {
        "source": "microsoft",
        "provider": used_provider or provider,
        "email": account.email,
        "ok": account.last_status == "ok",
        "checked_at": checked_at,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "message_count": len(messages),
        "messages": messages,
        "errors": errors,
    }
    if detail:
        result.update({
            "error": detail["error_detail"],
            "error_code": detail["error_code"],
            "error_label": detail["error_label"],
            "error_hint": detail["error_hint"],
            "retryable": detail["retryable"],
        })
    apply_mail_fetch_result_fields(account, result)
    return result


def fetch_for_temp_address(address: TempAddress, limit: int, sender_filter: str) -> dict[str, Any]:
    started = time.perf_counter()
    checked_at = iso_now()
    try:
        messages = fetch_temp_messages(address, limit=limit, sender_filter=sender_filter)
        address.last_status = "ok"
        address.last_error = ""
    except Exception as exc:
        messages = []
        address.last_status = "error"
        address.last_error = str(exc)[:500]
    address.last_check_at = checked_at
    detail = classify_mail_fetch_error(address.last_error, "temp") if address.last_status != "ok" else {}
    result = {
        "source": "temp",
        "provider": "temp",
        "email": address.email,
        "ok": address.last_status == "ok",
        "checked_at": checked_at,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "message_count": len(messages),
        "messages": messages,
        "errors": [] if address.last_status == "ok" else [address.last_error],
    }
    if detail:
        result.update({
            "error": detail["error_detail"],
            "error_code": detail["error_code"],
            "error_label": detail["error_label"],
            "error_hint": detail["error_hint"],
            "retryable": detail["retryable"],
        })
    apply_mail_fetch_result_fields(address, result)
    return result


def fetch_for_generic_account(account: GenericMailAccount, provider: str, limit: int, sender_filter: str) -> dict[str, Any]:
    started = time.perf_counter()
    checked_at = iso_now()
    used_provider = normalize_generic_mail_mode(provider if provider not in {"auto", ""} else account.mode)
    try:
        messages, used_provider = fetch_generic_messages(account, provider, limit=limit, sender_filter=sender_filter)
        account.last_status = "ok"
        account.last_error = ""
    except Exception as exc:
        messages = []
        account.last_status = "error"
        account.last_error = str(exc)[:500]
    account.last_check_at = checked_at
    detail = classify_mail_fetch_error(account.last_error, "generic") if account.last_status != "ok" else {}
    result = {
        "source": "generic",
        "provider": used_provider or account.mode or "auto",
        "email": account.email,
        "ok": account.last_status == "ok",
        "checked_at": checked_at,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "message_count": len(messages),
        "messages": messages,
        "errors": [] if account.last_status == "ok" else [account.last_error],
    }
    if detail:
        result.update({
            "error": detail["error_detail"],
            "error_code": detail["error_code"],
            "error_label": detail["error_label"],
            "error_hint": detail["error_hint"],
            "retryable": detail["retryable"],
        })
    apply_mail_fetch_result_fields(account, result)
    return result


def run_mail_fetch_jobs(
    jobs: list[tuple[str, MailAccount | TempAddress | GenericMailAccount, str, int, str]],
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    def submit_job(kind: str, target: MailAccount | TempAddress | GenericMailAccount, provider: str, limit: int, sender_filter: str) -> dict[str, Any]:
        if kind == "microsoft" and isinstance(target, MailAccount):
            return fetch_for_account(target, provider, limit, sender_filter)
        if kind == "temp" and isinstance(target, TempAddress):
            return fetch_for_temp_address(target, limit, sender_filter)
        if kind == "generic" and isinstance(target, GenericMailAccount):
            return fetch_for_generic_account(target, provider, limit, sender_filter)
        return mail_fetch_error_result(kind, target, f"unsupported source: {kind}")

    return provider_run_mail_fetch_jobs(
        jobs,
        max_workers=MAIL_FETCH_MAX_CONCURRENCY,
        submit_job=submit_job,
        error_result=mail_fetch_error_result,
        progress_callback=progress_callback,
    )


def coerce_text(value: Any) -> str:
    return str(value or "").strip()


WORKSPACE_STATE = WorkspaceState(
    workspaces_dir=WORKSPACES_DIR,
    views=WORKSPACE_VIEWS,
    save_accounts_map=save_accounts,
    save_temp_addresses_map=save_temp_addresses,
    save_generic_accounts_map=save_generic_accounts,
    save_messages_rows=save_messages,
    append_refresh_result_row=lambda path, auth_file, email, job_id: storage_append_refresh_result(
        path,
        auth_file,
        email=email,
        job_id=job_id,
        limit=REFRESH_RESULTS_LIMIT,
    ),
    append_login_history_row=lambda path, job: storage_append_login_history_entry(
        path,
        job,
        limit=LOGIN_HISTORY_LIMIT,
    ),
    save_refresh_results_rows=lambda path, rows: storage_save_refresh_result_rows(
        path,
        rows,
        limit=REFRESH_RESULTS_LIMIT,
    ),
    save_login_history_rows=lambda path, rows: storage_save_login_history_rows(
        path,
        rows,
        limit=LOGIN_HISTORY_LIMIT,
    ),
    message_key=message_key,
    coerce_text=coerce_text,
    iso_now=iso_now,
    row_fallback_key=json_row_fallback_key,
)

def workspace_lock(workspace_id: str):
    # 按 workspace 目录加锁，把 service 层跨多个文件的"读-改-写"整段串行化。
    return storage_locked_path(workspace_dir(workspace_id))


MAILBOX_WORKSPACE_SERVICE = MailboxWorkspaceService(
    coerce_text=coerce_text,
    usable_secret=usable_secret,
    iso_now=iso_now,
    normalize_temp_worker_url=normalize_temp_worker_url,
    default_temp_worker_url=TEMP_WORKER_URL,
    load_workspace_accounts=load_workspace_accounts,
    load_workspace_temp_addresses=load_workspace_temp_addresses,
    load_workspace_generic_accounts=load_workspace_generic_accounts,
    save_workspace_accounts_state=save_workspace_accounts_state,
    save_workspace_temp_addresses_state=save_workspace_temp_addresses_state,
    save_workspace_generic_accounts_state=save_workspace_generic_accounts_state,
    parse_account_lines=parse_account_lines,
    parse_temp_address_lines=parse_temp_address_lines,
    parse_generic_account_lines=parse_generic_account_lines,
    normalize_generic_account=normalize_generic_account,
    temp_address_from_worker_row=lambda item: TempAddress(
        email=coerce_text(item.get("address") or item.get("email")).lower(),
        jwt=coerce_text(item.get("jwt")),
    ),
    workspace_lock=workspace_lock,
)

def parse_nested_json_value(value: Any, depth: int = 4) -> Any:
    current = value
    for _ in range(depth):
        if not isinstance(current, str):
            break
        text = current.strip()
        if not text or text[0] not in "{[\"":
            break
        try:
            current = json.loads(text)
        except json.JSONDecodeError:
            break
    return current


def collect_nested_error_texts(value: Any, texts: list[str] | None = None, depth: int = 0) -> list[str]:
    if texts is None:
        texts = []
    if depth > 6 or len(texts) >= 12:
        return texts
    current = parse_nested_json_value(value)
    if isinstance(current, dict):
        priority = ("detail", "message", "error_description", "error", "status", "body", "raw")
        for key in priority:
            if key in current:
                collect_nested_error_texts(current[key], texts, depth + 1)
        for key, item in current.items():
            if key not in priority:
                collect_nested_error_texts(item, texts, depth + 1)
        return texts
    if isinstance(current, list):
        for item in current[:8]:
            collect_nested_error_texts(item, texts, depth + 1)
        return texts
    text = coerce_text(current)
    if text and text not in texts:
        texts.append(text)
    return texts


def compact_raw_status(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)[:600]
    return coerce_text(value)[:600]


def cpa_status_message(value: Any, status_code: Any = None, action: str = "") -> tuple[str, str]:
    raw_parts = collect_nested_error_texts(value)
    raw_text = first_text(*raw_parts, compact_raw_status(value))
    haystack = " ".join(raw_parts + [coerce_text(status_code), coerce_text(action)]).lower()
    code = coerce_text(status_code)
    if action == "skipped" or "missing auth_index" in haystack:
        message = "缺少 auth_index，无法探测"
    elif "access deactivated" in haystack or "account deactivated" in haystack or "deactivated" in haystack:
        message = "Access Deactivated：账号已停用/封禁"
    elif code == "401" or re.search(r"\b401\b", haystack) or "unauthorized" in haystack:
        message = "授权已失效，需要重新登录"
    elif code == "403" or "forbidden" in haystack:
        message = "CPA 拒绝访问，检查管理密钥或权限"
    elif code == "422" or "unprocessable entity" in haystack:
        message = "CPA 请求参数不完整或格式不对"
    elif "invalid api key" in haystack or ("management" in haystack and "key" in haystack and "invalid" in haystack):
        message = "CPA 管理密钥无效或无权限"
    elif "temporary failure in name resolution" in haystack or "name or service not known" in haystack or "getaddrinfo" in haystack:
        message = "域名解析失败，检查服务器 DNS 或 CPA 地址"
    elif "connection refused" in haystack:
        message = "CPA 接口连接被拒绝，检查地址和端口"
    elif "network unreachable" in haystack:
        message = "网络不可达，检查 VPS 网络或代理"
    elif "timed out" in haystack or "timeout" in haystack:
        message = "CPA 请求超时"
    elif "missing status_code" in haystack:
        message = "CPA 探测没有返回状态码"
    elif "non-json" in haystack:
        message = "CPA 接口返回非 JSON"
    elif code:
        message = f"HTTP {code}"
    else:
        message = raw_text[:180] if raw_text else "-"
    return message, raw_text


def is_private_host(hostname: str) -> bool:
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return hostname.lower() in {"localhost"}
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast


def is_loopback_host(hostname: str) -> bool:
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return hostname.lower() in {"localhost"}
    return ip.is_loopback


def validate_remote_base_url(base_url: str) -> None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError("base_url must use http or https")
    hostname = parsed.hostname or ""
    if not hostname:
        raise RuntimeError("base_url host missing")
    if ALLOW_PRIVATE_URLS:
        return
    if is_private_host(hostname):
        raise RuntimeError("private or local base_url is blocked")
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except OSError:
        return
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise RuntimeError("private or local base_url is blocked")


def validate_configured_base_url(base_url: str) -> None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError("configured temp worker URL must use http or https")
    if not parsed.hostname:
        raise RuntimeError("configured temp worker URL host missing")


MAIL_FETCH_SERVICE = MailFetchService(
    coerce_text=coerce_text,
    coerce_port=coerce_port,
    usable_secret=usable_secret,
    normalize_temp_worker_url=normalize_temp_worker_url,
    normalize_base_url=normalize_base_url,
    normalize_generic_mail_mode=normalize_generic_mail_mode,
    validate_configured_base_url=validate_configured_base_url,
    parse_account_lines=parse_account_lines,
    parse_temp_address_lines=parse_temp_address_lines,
    parse_generic_account_lines=parse_generic_account_lines,
    mail_account_factory=MailAccount,
    temp_address_factory=TempAddress,
    generic_account_factory=GenericMailAccount,
    normalize_generic_account=normalize_generic_account,
    temp_worker_url=TEMP_WORKER_URL,
    temp_site_password=TEMP_SITE_PASSWORD,
    run_mail_fetch_jobs=run_mail_fetch_jobs,
    message_sort_value=message_sort_value,
    mail_type_labels=MAIL_TYPE_LABELS,
)

MESSAGE_QUERY_SERVICE = MessageQueryService(
    load_workspace_messages=load_workspace_messages,
    filter_messages=filter_messages,
    mail_type_labels=MAIL_TYPE_LABELS,
    load_messages_from_path=load_messages,
)


def validate_cpa_base_url(base_url: str) -> None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError("CPA 地址必须使用 http 或 https")
    hostname = parsed.hostname or ""
    if not hostname:
        raise RuntimeError("CPA 地址缺少主机名")
    if CPA_ALLOW_REMOTE or is_loopback_host(hostname):
        return
    if is_private_host(hostname):
        raise RuntimeError("CPA 内网地址默认关闭；如需访问内网 CPA，请设置 MAIL_PICKUP_CPA_ALLOW_REMOTE=1")
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except OSError:
        return
    for info in infos:
        address = info[4][0]
        if is_private_host(address):
            raise RuntimeError("CPA 地址解析到内网地址；如需访问内网 CPA，请设置 MAIL_PICKUP_CPA_ALLOW_REMOTE=1")


def normalize_proxy_url(value: str) -> str:
    raw = coerce_text(value)
    if not raw or raw.lower() in {"none", "direct", "off", "false", "0", "no_proxy", "noproxy"}:
        return ""
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, flags=re.I):
        raw = f"http://{raw}"
    parsed = urllib.parse.urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https", "socks4", "socks5", "socks5h"}:
        raise RuntimeError("代理只支持 http/https/socks4/socks5/socks5h")
    try:
        port = parsed.port
    except ValueError as exc:
        if "@" not in parsed.netloc and parsed.netloc.count(":") >= 3:
            raise RuntimeError("代理格式错误：请使用 http://用户名:密码@host:port，不能写成 http://host:port:用户名:密码") from exc
        raise RuntimeError("代理端口格式错误：端口必须是数字。正确格式是 http://用户名:密码@host:port") from exc
    if not parsed.hostname or not port:
        raise RuntimeError("代理地址需要包含主机和端口。正确格式是 http://用户名:密码@host:port")
    return raw


def sticky_proxy_url(proxy_url: str, job_id: str = "") -> str:
    raw = coerce_text(proxy_url)
    if not raw:
        return ""
    session_id = re.sub(r"[^a-zA-Z0-9]", "", job_id or uuid.uuid4().hex)[:12] or uuid.uuid4().hex[:12]
    for marker in ("{session}", "{SESSION}", "{{session}}", "{{SESSION}}", "$SESSION"):
        if marker in raw:
            raw = raw.replace(marker, session_id)
    parsed = urllib.parse.urlparse(raw)
    username = urllib.parse.unquote(parsed.username or "")
    if (
        parsed.scheme.lower() in {"http", "https"}
        and parsed.hostname
        and parsed.port
        and "rrp.bestgo.work" in parsed.hostname.lower()
        and "-session-" not in username
    ):
        username = f"{username}-session-{session_id}" if username else f"session-{session_id}"
        netloc = urllib.parse.quote(username, safe="-._~")
        if parsed.password is not None:
            netloc += f":{urllib.parse.quote(urllib.parse.unquote(parsed.password), safe='')}"
        netloc += f"@{parsed.hostname}:{parsed.port}"
        return urllib.parse.urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment))
    return raw


def socks_dependency_error() -> RuntimeError:
    return RuntimeError("SOCKS 代理需要安装 PySocks：sudo apt-get install -y python3-socks")


def request_proxy_url(payload: dict[str, Any] | None = None) -> str:
    payload = payload or {}
    enabled = bool(payload.get("use_proxy") or payload.get("useProxy"))
    raw = coerce_text(payload.get("proxy_url") or payload.get("proxyUrl"))
    if not enabled and not raw:
        return ""
    if enabled and not raw:
        raw = first_text(
            os.environ.get("HTTPS_PROXY"),
            os.environ.get("HTTP_PROXY"),
            os.environ.get("ALL_PROXY"),
        )
    return sticky_proxy_url(normalize_proxy_url(raw), coerce_text(
        payload.get("proxy_session")
        or payload.get("proxySession")
        or payload.get("job_id")
        or payload.get("jobId")
    ))


def require_login_proxy_url(payload: dict[str, Any]) -> str:
    raw = coerce_text(payload.get("proxy_url") or payload.get("proxyUrl"))
    if not raw:
        raise RuntimeError("凭证刷新必须填写代理 URL")
    payload["use_proxy"] = True
    payload["proxy_url"] = raw
    return request_proxy_url(payload)


def proxy_opener(proxy_url: str) -> urllib.request.OpenerDirector:
    parsed = urllib.parse.urlparse(proxy_url)
    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"}:
        return urllib.request.build_opener(urllib.request.ProxyHandler({
            "http": proxy_url,
            "https": proxy_url,
        }))
    try:
        import socks  # type: ignore
        import sockshandler  # type: ignore
    except Exception as exc:
        raise socks_dependency_error() from exc
    proxy_type = socks.SOCKS4 if scheme == "socks4" else socks.SOCKS5
    rdns = scheme == "socks5h"
    opener = urllib.request.build_opener(sockshandler.SocksiPyHandler(
        proxy_type,
        parsed.hostname,
        parsed.port,
        rdns,
        parsed.username,
        parsed.password,
    ))
    return opener


def playwright_proxy_options(proxy_url: str) -> dict[str, str]:
    parsed = urllib.parse.urlparse(proxy_url)
    scheme = "socks5" if parsed.scheme.lower() == "socks5h" else parsed.scheme.lower()
    host = parsed.hostname or ""
    port = parsed.port
    if not host or not port:
        raise RuntimeError("代理地址需要包含主机和端口")
    options = {"server": f"{scheme}://{host}:{port}"}
    if parsed.username:
        options["username"] = urllib.parse.unquote(parsed.username)
    if parsed.password:
        options["password"] = urllib.parse.unquote(parsed.password)
    return options


@contextlib.contextmanager
def temporary_socket_proxy(proxy_url: str):
    if not proxy_url:
        yield
        return
    parsed = urllib.parse.urlparse(proxy_url)
    scheme = parsed.scheme.lower()
    if scheme not in {"socks4", "socks5", "socks5h"}:
        yield
        return
    try:
        import socks  # type: ignore
    except Exception as exc:
        raise socks_dependency_error() from exc
    proxy_type = socks.SOCKS4 if scheme == "socks4" else socks.SOCKS5
    original_socket = socket.socket
    original_default = socks.get_default_proxy()
    socks.set_default_proxy(
        proxy_type,
        parsed.hostname,
        parsed.port,
        rdns=scheme == "socks5h",
        username=urllib.parse.unquote(parsed.username) if parsed.username else None,
        password=urllib.parse.unquote(parsed.password) if parsed.password else None,
    )
    socket.socket = socks.socksocket
    try:
        yield
    finally:
        socket.socket = original_socket
        if original_default:
            socks.set_default_proxy(*original_default)
        else:
            socks.set_default_proxy()


def http_request_json(
    url: str,
    *,
    method: str = "GET",
    json_data: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    proxy_url: str = "",
) -> dict[str, Any]:
    body = None
    final_headers = dict(DEFAULT_HTTP_HEADERS)
    if headers:
        final_headers.update(headers)
    if json_data is not None:
        body = json.dumps(json_data, ensure_ascii=False).encode("utf-8")
        final_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=final_headers, method=method)
    try:
        opener = proxy_opener(proxy_url) if proxy_url else None
        open_call = opener.open if opener else urllib.request.urlopen
        with temporary_socket_proxy(proxy_url), open_with_fast_dns(open_call, req, timeout=timeout, use_cache=not bool(proxy_url)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return {"status": "ok"}
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"body": raw}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="ignore")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"error": text}
        message = payload.get("detail") or payload.get("error_description") or payload.get("error") or text
        raise RuntimeError(f"HTTP {exc.code}: {str(message)[:260]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(network_error_message(url, exc)) from exc


def probe_egress_trace(proxy_url: str = "") -> dict[str, str]:
    url = "https://www.cloudflare.com/cdn-cgi/trace"
    req = urllib.request.Request(url, headers=DEFAULT_HTTP_HEADERS, method="GET")
    opener = proxy_opener(proxy_url) if proxy_url else None
    open_call = opener.open if opener else urllib.request.urlopen
    with temporary_socket_proxy(proxy_url), open_with_fast_dns(open_call, req, timeout=12, use_cache=not bool(proxy_url)) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data: dict[str, str] = {}
    for line in raw.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip()
    return data


def check_proxy_egress(payload: dict[str, Any]) -> dict[str, Any]:
    proxy_url = require_login_proxy_url(dict(payload))
    trace = probe_egress_trace(proxy_url)
    ip = coerce_text(trace.get("ip"))
    if not ip:
        raise RuntimeError("代理出口检测失败：没有返回出口 IP")
    return {
        "success": True,
        "ip": ip,
        "loc": coerce_text(trace.get("loc")),
        "colo": coerce_text(trace.get("colo")),
        "proxy_session": coerce_text(payload.get("proxy_session") or payload.get("proxySession")),
    }


def http_request_form_json(
    url: str,
    *,
    method: str = "POST",
    form_data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    proxy_url: str = "",
) -> tuple[int, dict[str, Any], str]:
    body = urllib.parse.urlencode(form_data or {}).encode("utf-8")
    final_headers = dict(DEFAULT_HTTP_HEADERS)
    final_headers["Content-Type"] = "application/x-www-form-urlencoded"
    if headers:
        final_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=final_headers, method=method)
    try:
        opener = proxy_opener(proxy_url) if proxy_url else None
        open_call = opener.open if opener else urllib.request.urlopen
        with temporary_socket_proxy(proxy_url), open_with_fast_dns(open_call, req, timeout=timeout, use_cache=not bool(proxy_url)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                payload = {"raw": raw}
            return int(resp.status), payload if isinstance(payload, dict) else {"data": payload}, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return int(exc.code), payload if isinstance(payload, dict) else {"data": payload}, raw
    except urllib.error.URLError as exc:
        raise RuntimeError(network_error_message(url, exc)) from exc


def http_get_json_status(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    proxy_url: str = "",
) -> tuple[int, dict[str, Any], str]:
    final_headers = dict(DEFAULT_HTTP_HEADERS)
    if headers:
        final_headers.update(headers)
    req = urllib.request.Request(url, headers=final_headers, method="GET")
    try:
        opener = proxy_opener(proxy_url) if proxy_url else None
        open_call = opener.open if opener else urllib.request.urlopen
        with temporary_socket_proxy(proxy_url), open_with_fast_dns(open_call, req, timeout=timeout, use_cache=not bool(proxy_url)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                payload = {"raw": raw}
            return int(resp.status), payload if isinstance(payload, dict) else {"data": payload}, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return int(exc.code), payload if isinstance(payload, dict) else {"data": payload}, raw
    except urllib.error.URLError as exc:
        raise RuntimeError(network_error_message(url, exc)) from exc


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


class LoginFlowError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "login_failed",
        hint: str = "",
        status: int | None = None,
        retryable: bool = True,
    ):
        super().__init__(message)
        self.code = code
        self.hint = hint
        self.status = status
        self.retryable = retryable


def openai_turnstile_error(hint: str = "") -> LoginFlowError:
    detail = coerce_text(hint).strip()
    message = "OpenAI 登录入口停在人机验证页，邮箱验证码尚未发送。"
    if detail:
        message = f"{message} 当前页面：{detail[:220]}"
    return LoginFlowError(
        message,
        code="openai_turnstile_challenge",
        hint="协议登录还没有进入邮箱输入/验证码阶段，也没有发码请求。请检查当前 CPA OAuth 授权入口、代理出口和 auth.openai.com 会话状态。",
        retryable=True,
    )


@dataclass
class ProtocolResponse:
    status: int
    url: str
    headers: Any
    text: str

    def json(self) -> dict[str, Any]:
        if not self.text.strip():
            return {}
        try:
            data = json.loads(self.text)
        except json.JSONDecodeError:
            return {"raw": self.text[:5000]}
        return data if isinstance(data, dict) else {"data": data}

    def location(self) -> str:
        return self.headers.get("Location") or self.headers.get("location") or ""


def read_response_text(resp: Any) -> tuple[str, bool]:
    try:
        return resp.read().decode("utf-8", errors="replace"), False
    except http.client.IncompleteRead as exc:
        partial = exc.partial or b""
        return partial.decode("utf-8", errors="replace"), True


def protocol_compact_error(data: Any) -> str:
    def auth_block_hint(value: str) -> str:
        if "Unable to load site" not in value and "using a VPN" not in value:
            return ""
        ip_match = re.search(r"\[IP:([^\]|]+)", value)
        ray_match = re.search(r"Ray ID:([a-zA-Z0-9]+)", value)
        suffix = []
        if ip_match:
            suffix.append(f"IP {ip_match.group(1).strip()}")
        if ray_match:
            suffix.append(f"Ray {ray_match.group(1).strip()}")
        extra = f" ({', '.join(suffix)})" if suffix else ""
        return f"OpenAI 登录端点拒绝了当前服务器/IP。协议登录不会自动切换其他方案，请换出口 IP 或配置稳定代理后重试。{extra}"

    if not data:
        return "empty response"
    if isinstance(data, str):
        hint = auth_block_hint(data)
        if hint:
            return hint
        if looks_like_html_challenge(data):
            return html_challenge_hint(data)
        clean = strip_html(data).strip()
        return (clean or data)[:260]
    if isinstance(data, dict):
        raw = coerce_text(data.get("raw"))
        if raw:
            hint = auth_block_hint(raw)
            if hint:
                return hint
            if looks_like_html_challenge(raw):
                return html_challenge_hint(raw)
            clean = strip_html(raw).strip()
        err = data.get("error")
        if isinstance(err, str):
            if looks_like_html_challenge(err):
                return html_challenge_hint(err)
            return err[:260]
        if isinstance(err, dict):
            parts = [err.get("message"), err.get("code"), err.get("type")]
            return " / ".join(str(item) for item in parts if item)[:260] or json.dumps(err, ensure_ascii=False)[:260]
        for key in ("message", "detail", "error_description", "raw"):
            if data.get(key):
                value = str(data.get(key))
                hint = auth_block_hint(value)
                if hint:
                    return hint
                if looks_like_html_challenge(value):
                    return html_challenge_hint(value)
                clean = strip_html(value).strip()
                return (clean or value)[:260]
    try:
        return json.dumps(data, ensure_ascii=False)[:260]
    except Exception:
        return str(data)[:260]


def looks_like_html_challenge(value: str) -> bool:
    text = coerce_text(value)
    if not text:
        return False
    lowered = text.lower()
    return bool(
        "<html" in lowered
        or "<body" in lowered
        or "body{font-family" in lowered
        or "cf-ray" in lowered
        or "cloudflare" in lowered
        or "csrf request failed" in lowered
        or "could not validate your token" in lowered
        or "access denied" in lowered
        or "unable to load site" in lowered
    )


def html_challenge_hint(value: str) -> str:
    clean = re.sub(r"<style.*?</style>", " ", value, flags=re.I | re.S)
    clean = re.sub(r"<script.*?</script>", " ", clean, flags=re.I | re.S)
    clean = strip_html(clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    lowered = value.lower()
    if "body{font-family" in lowered or "@keyframes" in lowered or ".container{" in lowered:
        return "ChatGPT 登录入口返回了风控/拒绝页。当前 VPS 或代理出口被目标站拦截，请更换稳定代理或干净出口后重试。"
    if "csrf request failed" in lowered or "could not validate your token" in lowered:
        return "CSRF 校验失败：登录会话的 cookie/state/token 不匹配或已失效。请保持同一代理出口后重试协议登录。"
    if "cloudflare" in lowered or "cf-ray" in lowered or "access denied" in lowered:
        return "目标站点返回了风控/Cloudflare 拒绝页。协议登录不会自动切换其他方案，请换干净出口 IP 或稳定代理后重试。"
    if "unable to load site" in lowered or "using a vpn" in lowered:
        return "目标站点拒绝当前网络出口。请换 VPS 出口 IP 或使用稳定代理。"
    return clean[:260] or "目标站点返回 HTML 拒绝页，未返回可用 JSON。"


def classify_login_exception(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, LoginFlowError):
        return {
            "message": str(exc),
            "code": exc.code,
            "hint": exc.hint,
            "status": exc.status,
            "retryable": exc.retryable,
        }
    message = str(exc)
    lowered = message.lower()
    code = "login_failed"
    hint = ""
    retryable = True
    status = None
    match = re.search(r"http\s+(\d{3})", lowered)
    if match:
        try:
            status = int(match.group(1))
        except ValueError:
            status = None
    if (
        "凭证刷新必须填写代理" in message
        or "proxy required" in lowered
    ):
        return {
            "message": "凭证刷新必须填写代理 URL",
            "code": "proxy_required",
            "hint": "示例：http://USER:PASS@host:port 或 socks5://USER:PASS@host:port；VPS 部署时要填 VPS 能访问到的代理地址。",
            "status": status,
            "retryable": False,
        }
    if (
        "代理格式错误" in message
        or "代理端口格式错误" in message
        or "port could not be cast" in lowered
        or "failed to parse" in lowered and "proxy" in lowered
    ):
        code = "proxy_format_invalid"
        message = "代理格式错误：请使用 http://用户名:密码@host:port，不能写成 http://host:port:用户名:密码。"
        hint = "例如：http://USER:PASS@us.rrp.bestgo.work:10000；如果用 SOCKS，则写 socks5://USER:PASS@host:port。"
        retryable = False
        return {
            "message": message,
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if (
        "服务器 dns 解析失败" in lowered
        or "temporary failure in name resolution" in lowered
        or "name or service not known" in lowered
        or "getaddrinfo failed" in lowered
    ):
        return {
            "message": "DNS 解析失败：VPS 或代理无法解析目标域名。",
            "code": "dns_failed",
            "hint": "这是网络基础问题，不是账号或邮箱问题。请检查 VPS DNS、代理 DNS 转发，或更换可解析 auth.openai.com / chatgpt.com 的代理出口。",
            "status": status,
            "retryable": True,
        }
    if (
        "unexpected_eof_while_reading" in lowered
        or "eof occurred in violation of protocol" in lowered
        or "代理 tls 连接被中断" in lowered
    ):
        return {
            "message": "代理 TLS 中断：代理出口没有稳定完成 HTTPS 握手。",
            "code": "proxy_tls_eof",
            "hint": "这不是账号失败，也不是邮箱收不到码；是代理到目标站的 TLS 连接被截断。请换代理出口，或检查代理协议/账号是否稳定。",
            "status": status,
            "retryable": True,
        }
    if (
        "代理连接超时" in lowered
        or "timed out" in lowered
        or "timeout" in lowered
        or "winerror 10060" in lowered
        or "没有正确答复" in message
        or "连接尝试失败" in message
    ):
        return {
            "message": "代理超时：代理出口响应太慢或不可用。",
            "code": "proxy_timeout",
            "hint": "请更换更稳定的代理，或降低批量数量后重试。",
            "status": status,
            "retryable": True,
        }
    if (
        "代理连接失败" in lowered
        or "connection reset" in lowered
        or "connection refused" in lowered
        or "remote end closed connection" in lowered
        or "without response" in lowered
        or "tunnel connection failed" in lowered
        or "cannot connect to proxy" in lowered
        or "proxy error" in lowered
        or "socks" in lowered and ("failed" in lowered or "error" in lowered)
    ):
        return {
            "message": "代理连接失败：当前代理出口不可用或被目标站断开。",
            "code": "proxy_connection_failed",
            "hint": "请确认代理 URL、用户名密码、协议类型正确，并更换稳定出口后重试。",
            "status": status,
            "retryable": True,
        }
    if "invalid_auth_step" in lowered or "invalid authorization step" in lowered:
        code = "oauth_invalid_auth_step"
        message = "OpenAI OAuth 步骤状态不匹配：授权会话还没有进入可提交邮箱的步骤。"
        hint = "这不是邮箱收信问题；请使用当前版本重新执行。若仍出现，请保留前面的 OAuth 跳转日志，用来确认是否继续跟随了 continue_url。"
        retryable = True
        return {
            "message": message,
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if "did not return callback code" in lowered or "no continue url returned" in lowered or "没有返回可继续的 oauth 地址" in lowered:
        if any(marker in lowered for marker in [
            "phone_otp",
            "phone-otp",
            "phone verification",
            "phone-verification",
            "select-channel",
            "mfa",
            "sms",
            "手机",
        ]):
            return {
                "message": "手机二次验证未完成，已按失败处理。",
                "code": "phone_2fa_failed",
                "hint": "邮箱验证码已经通过，但 OAuth 后续进入了手机短信二次验证；需要长效手机 API 或手动输入本轮短信验证码。",
                "status": status,
                "retryable": False,
            }
        return {
            "message": "OAuth 授权回调未完成，已按失败处理。",
            "code": "oauth_callback_missing",
            "hint": "邮箱验证码已经提交，但授权链路没有拿到 callback code。通常是代理会话中途失效、账号进入额外验证，或授权页面没有继续跳转。",
            "status": status,
            "retryable": True,
        }
    if "unauthorized" in lowered or status == 401:
        return {
            "message": "授权失败或凭证已失效，已按失败处理。",
            "code": "authorization_failed",
            "hint": "目标接口返回 Unauthorized。请检查 CPA 管理密钥、OAuth 授权会话或已保存凭证是否已失效。",
            "status": status,
            "retryable": True,
        }
    if (
        "mfa_required" in lowered
        or "phone_2fa" in lowered
        or "two-factor" in lowered
        or "second factor" in lowered
        or "phone verification" in lowered
        or "phone number" in lowered
        or "mobile" in lowered
        or "手机号" in message
        or "手机验证" in message
        or "二次验证" in message
        or "接码" in message
    ):
        return {
            "message": "手机二次验证失败，已按失败处理。",
            "code": "phone_2fa_failed",
            "hint": "账号进入了手机二次验证，但没有完成短信验证码校验。请绑定长效手机 API，或在任务运行时手动输入手机验证码后重试。",
            "status": status,
            "retryable": False,
        }
    if (
        "deactivated" in lowered
        or "account disabled" in lowered
        or "disabled account" in lowered
        or "banned" in lowered
        or "suspended" in lowered
        or "deleted account" in lowered
        or "account deleted" in lowered
        or "账号被封" in message
        or "账号封禁" in message
        or "账号停用" in message
        or "已停用" in message
        or "被禁用" in message
    ):
        return {
            "message": "账号被封禁或停用，已按失败处理。",
            "code": "account_banned",
            "hint": "目标站返回账号停用/封禁/禁用信号，这类账号不再继续自动刷新。",
            "status": status,
            "retryable": False,
        }
    if (
        "invalid verification code" in lowered
        or "invalid email code" in lowered
        or "invalid otp" in lowered
        or "incorrect code" in lowered
        or "code expired" in lowered
        or "expired code" in lowered
        or "email code verify failed" in lowered
        or "验证码无效" in message
        or "验证码错误" in message
        or "验证码已过期" in message
        or "验证码过期" in message
    ):
        return {
            "message": "验证码无效或已过期，已按失败处理。",
            "code": "verification_code_invalid",
            "hint": "已经进入邮箱验证码阶段，但提交的验证码被目标站拒绝；通常是验证码过期、重复使用或邮箱里取到旧码。",
            "status": status,
            "retryable": True,
        }
    if (
        "user not found" in lowered
        or "account not found" in lowered
        or "no account" in lowered
        or "账号不存在" in message
        or "账户不存在" in message
    ):
        return {
            "message": "账号不存在或未注册，已按失败处理。",
            "code": "account_not_found",
            "hint": "目标站没有识别出这个邮箱对应的登录账号。",
            "status": status,
            "retryable": False,
        }
    if (
        "openai_turnstile_challenge" in lowered
        or "人机验证页" in message
        or "turnstile" in lowered
        or "performing security verification" in lowered
        or "protect against malicious bots" in lowered
    ):
        code = "openai_turnstile_challenge"
        hint = "当前真实浏览器被 OpenAI/Cloudflare 人机验证拦住，邮箱验证码尚未发送；请查看页面快照。自动查邮箱只有在出现验证码输入框或捕捉到发码请求后才会开始。"
        retryable = True
        return {
            "message": message[:800],
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if "还没有发送验证码" in message or "没有渲染出邮箱输入框" in message:
        code = "login_page_not_ready"
        hint = "OpenAI 登录页还没有进入可发送邮箱验证码的状态；请查看页面快照确认是空白加载、安全验证，还是代理出口拦截。"
        retryable = True
        return {
            "message": message[:800],
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if "安全验证页" in message or "没有进入邮箱验证码页" in message:
        code = "openai_security_verification"
        hint = "OpenAI 登录入口还停在安全验证页，没有发送邮箱验证码。协议登录不会自动切换其他方案，请更换可通过 auth.openai.com 安全验证的出口后重试。"
        retryable = True
        return {
            "message": "OpenAI 登录入口停在安全验证页，没有发送邮箱验证码。",
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if "openai 登录邮箱提交接口被当前" in message or "未进入邮箱验证码页" in message:
        code = "openai_auth_risk_blocked"
        hint = "OpenAI 登录页在提交邮箱时返回风控/拒绝页；请更换能通过 auth.openai.com 的代理或出口后重试。"
        retryable = True
        return {
            "message": message[:800],
            "code": code,
            "hint": hint,
            "status": status,
            "retryable": retryable,
        }
    if "csrf" in lowered or "could not validate your token" in lowered:
        code = "csrf_or_risk_blocked"
        if looks_like_html_challenge(message):
            message = html_challenge_hint(message)
        hint = "ChatGPT 拒绝了当前服务端出口。请使用 VPS 可访问的稳定代理后重试；如果是 socks5://，VPS 还需要安装 PySocks。"
    elif "cloudflare" in lowered or "access denied" in lowered or "unable to load site" in lowered or "vpn" in lowered:
        code = "risk_blocked"
        if looks_like_html_challenge(message):
            message = html_challenge_hint(message)
        hint = "目标站点拒绝当前网络出口。协议登录不会自动切换其他方案，请更换干净代理或 VPS 出口后重试。"
    elif "unsupported_country_region_territory" in lowered or "country, region, or territory not supported" in lowered:
        code = "unsupported_country_region_territory"
        message = "OpenAI OAuth 拒绝当前后端出口：所在国家/地区不受支持。"
        hint = "这一步还没有到邮箱验证码，也不是邮箱/JWT问题。请看“当前后端出口”日志，换成 OpenAI 支持地区的 HTTP 代理或 VPS 出口后重试。"
    elif "err_connection_closed" in lowered or "connection closed" in lowered or "net::err" in lowered:
        code = "login_network_blocked"
        message = "ChatGPT 登录入口连接被中途断开，当前 VPS/代理出口没有稳定打开登录页。"
        hint = "这一步还没到邮箱验证码；请换一个 VPS 能直连的代理出口，再重试浏览器验证码模式。"
    elif "incompleteread" in lowered or "incomplete read" in lowered or "响应没有读完整" in message:
        code = "network_incomplete_read"
        message = "代理或目标站连接中途断开，响应没有读完整。请重试；如果连续出现，请更换更稳定的代理出口。"
        hint = "这不是邮箱收不到验证码，而是 ChatGPT 登录请求的网络连接被截断。"
    elif (
        "没安装 playwright" in message
        or "缺少 playwright" in message
        or "vps 还没安装 playwright" in message.lower()
        or "browserType.launch" in message
        or "executable doesn't exist" in lowered
        or "chromium" in lowered
    ):
        code = "playwright_unavailable"
        hint = "服务器缺少 Playwright/Chromium，安装后才能走浏览器登录。"
        retryable = False
    elif "playwright" in lowered:
        code = "playwright_login_failed"
        hint = "浏览器登录已经启动，但没有走到可提交验证码的页面。请检查代理出口是否稳定、账号是否被要求额外验证。"
    elif "password" in lowered or "密码" in message:
        code = "password_or_login_failed"
        hint = "请确认导入的是 OpenAI 登录密码，不是邮箱客户端密钥。"
    elif "verification code" in lowered or "验证码" in message:
        code = "verification_code_missing"
        hint = "登录已进入验证码阶段，但本地邮箱没有取到新验证码。请先确认邮箱同步可收信。"
    return {
        "message": message[:800],
        "code": code,
        "hint": hint,
        "status": status,
        "retryable": retryable,
    }


class ChatGPTProtocolLogin:
    def __init__(self, job_id: str, payload: dict[str, Any]):
        self.job_id = job_id
        self.payload = payload
        self.proxy_url = request_proxy_url(payload)
        self.cookie_jar = http.cookiejar.CookieJar()
        handlers: list[Any] = [
            urllib.request.HTTPCookieProcessor(self.cookie_jar),
            NoRedirectHandler(),
        ]
        if self.proxy_url and urllib.parse.urlparse(self.proxy_url).scheme.lower() in {"http", "https"}:
            handlers.append(urllib.request.ProxyHandler({
                "http": self.proxy_url,
                "https": self.proxy_url,
            }))
        elif not self.proxy_url:
            handlers.append(urllib.request.ProxyHandler({}))
        self.opener = urllib.request.build_opener(
            *handlers,
        )
        self.auth_url = ""
        self.login_url = ""
        self.state = ""
        self.device_id = ""
        self.sentinel_token = ""
        self.oauth_state = ""
        self.oauth_code_verifier = ""
        self.oauth_redirect_uri = OPENAI_OAUTH_REDIRECT_URI
        self.oauth_client_id = OPENAI_CODEX_CLIENT_ID
        self.oauth_authorize_url = ""
        self.oauth_authorize_source = "local"
        self.oauth_cpa_state = ""

    def log(self, step: str, message: str, level: str = "info") -> None:
        append_login_log(self.job_id, message, level, step)

    def trace_headers(self) -> dict[str, str]:
        parent_id = secrets.randbits(63) or 1
        return {
            "traceparent": f"00-{secrets.token_hex(16)}-{parent_id:016x}-01",
            "tracestate": "dd=s:1;o:rum",
            "x-datadog-origin": "rum",
            "x-datadog-parent-id": str(parent_id),
            "x-datadog-sampling-priority": "1",
            "x-datadog-trace-id": str(secrets.randbits(63) or 1),
        }

    def headers(self, url: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        parsed = urllib.parse.urlparse(url)
        path = parsed.path or ""
        accept = "application/json"
        if extra and extra.get("Accept"):
            accept = extra["Accept"]
        is_navigation = "text/html" in accept
        final_headers = {
            "User-Agent": DEFAULT_HTTP_HEADERS["User-Agent"],
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.9",
            "sec-ch-ua": OPENAI_SEC_CH_UA,
            "sec-ch-ua-arch": '"x86_64"',
            "sec-ch-ua-bitness": '"64"',
            "sec-ch-ua-full-version-list": OPENAI_SEC_CH_UA_FULL_VERSION_LIST,
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-model": '""',
            "sec-ch-ua-platform": '"Windows"',
            "sec-ch-ua-platform-version": '"10.0.0"',
            "sec-fetch-dest": "document" if is_navigation else "empty",
            "sec-fetch-mode": "navigate" if is_navigation else "cors",
            "sec-fetch-site": "same-origin",
            "oai-device-id": self.device_id or "",
        }
        if is_navigation:
            final_headers["sec-fetch-user"] = "?1"
        else:
            final_headers.update(self.trace_headers())
            final_headers.setdefault("Origin", f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else "https://auth.openai.com")
            if path.startswith("/api/") or "/api/" in path:
                final_headers.setdefault("Content-Type", "application/json")
        if not final_headers["oai-device-id"]:
            final_headers.pop("oai-device-id", None)
        if extra:
            final_headers.update(extra)
        return final_headers

    def request(
        self,
        url: str,
        *,
        method: str = "GET",
        json_data: dict[str, Any] | None = None,
        form_data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> ProtocolResponse:
        body = None
        final_headers = dict(headers or {})
        if json_data is not None:
            body = json.dumps(json_data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            final_headers.setdefault("Content-Type", "application/json")
        elif form_data is not None:
            body = urllib.parse.urlencode(form_data).encode("utf-8")
            final_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        req = urllib.request.Request(url, data=body, headers=final_headers, method=method)
        last_incomplete = ""
        attempts = 3 if self.proxy_url else 2
        for attempt in range(attempts):
            try:
                with temporary_socket_proxy(self.proxy_url), open_with_fast_dns(self.opener.open, req, timeout=timeout, use_cache=not bool(self.proxy_url)) as resp:
                    self.cookie_jar.extract_cookies(resp, req)
                    raw, incomplete = read_response_text(resp)
                    if incomplete and attempt + 1 < attempts:
                        last_incomplete = raw
                        time.sleep(0.6 + attempt * 0.7)
                        continue
                    if incomplete:
                        raise RuntimeError("代理或目标站连接中途断开，响应没有读完整。请重试；如果连续出现，请更换更稳定的代理出口。")
                    return ProtocolResponse(int(resp.status), resp.geturl(), resp.headers, raw)
            except urllib.error.HTTPError as exc:
                try:
                    self.cookie_jar.extract_cookies(exc, req)
                except Exception:
                    pass
                raw, incomplete = read_response_text(exc)
                if incomplete and attempt + 1 < attempts:
                    last_incomplete = raw
                    time.sleep(0.6 + attempt * 0.7)
                    continue
                return ProtocolResponse(int(exc.code), exc.geturl(), exc.headers, raw)
            except http.client.IncompleteRead:
                if attempt + 1 < attempts:
                    time.sleep(0.6 + attempt * 0.7)
                    continue
                raise RuntimeError("代理或目标站连接中途断开，响应没有读完整。请重试；如果连续出现，请更换更稳定的代理出口。")
            except urllib.error.URLError as exc:
                raise RuntimeError(f"network error: {network_error_message(url, exc)}") from exc
        raise RuntimeError(last_incomplete or "代理或目标站连接中途断开，响应没有读完整。")

    def login(self) -> dict[str, Any]:
        email_addr = coerce_text(self.payload.get("email"))
        password = coerce_text(self.payload.get("password"))
        force_email_code = str(first_text(
            self.payload.get("force_email_code"),
            self.payload.get("forceEmailCode"),
            self.payload.get("email_code_login"),
            self.payload.get("emailCodeLogin"),
        )).lower() in {"1", "true", "yes", "on"}
        if force_email_code:
            password = ""
        if not email_addr:
            raise RuntimeError("protocol login needs email")

        self.device_id = self.device_id or uuid.uuid4().hex
        self.set_cookie("oai-did", self.device_id, "auth.openai.com")
        self.set_cookie("oai-did", self.device_id, ".auth.openai.com")
        self.set_cookie("oai-did", self.device_id, "chatgpt.com")
        self.set_cookie("oai-did", self.device_id, ".chatgpt.com")

        self.log("oauth_init", "后端协议：生成 OpenAI OAuth 授权会话")
        self.auth_url = self.prepare_oauth_authorize_url()
        self.log("authorize", "后端协议：打开 OAuth 授权入口并建立 login_session")
        login_state = self.bootstrap_oauth_session(self.auth_url)
        if not login_state.get("ok"):
            raw_error = login_state.get("error") or "OAuth 授权入口没有建立 auth.openai.com 登录会话。"
            raw_hint = login_state.get("hint") or "CPA 已返回授权链接，但协议链路没有拿到 auth.openai.com 的 login_session；请看 authorize 日志里的最终 URL、HTTP 状态和响应摘要。"
            error_code = "oauth_session_missing"
            lowered_error = f"{raw_error} {raw_hint}".lower()
            if "unsupported_country_region_territory" in lowered_error or "country, region, or territory not supported" in lowered_error:
                error_code = "unsupported_country_region_territory"
                raw_hint = "OpenAI OAuth 明确拒绝当前后端出口：所在国家/地区不受支持。这一步还没有到邮箱验证码，也不是邮箱/JWT问题；请看“当前后端出口”日志，换成 OpenAI 支持地区的 HTTP 代理或 VPS 出口后重试。"
            raise LoginFlowError(
                raw_error,
                code=error_code,
                hint=raw_hint,
                status=login_state.get("status") if isinstance(login_state.get("status"), int) else None,
                retryable=True,
            )

        issued_after = time.time()
        self.log("sentinel", "Protocol login: generate Sentinel token")
        self.sentinel_token = generate_openai_sentinel_token(self.device_id, "authorize_continue", self.proxy_url)
        if not self.sentinel_token:
            self.log("sentinel", "Sentinel token helper returned empty token; continuing once", "warning")

        self.log("identifier", "Protocol login: submit email")
        step = self.authorize_continue(email_addr)
        continue_url = self.complete_modern_login(step, password, issued_after)
        self.log("callback", "后端协议：跟随 OAuth 后续页面并捕获 callback code")
        callback_url, final_url = self.capture_oauth_callback(continue_url or self.auth_url)
        if not callback_url and continue_url:
            callback_url, final_url = self.capture_oauth_callback(self.auth_url)
        if not callback_url:
            raise RuntimeError(f"OAuth flow did not return callback code; final={final_url[:220] if final_url else 'empty'}")

        if self.payload_has_cpa_config() and self.oauth_authorize_source == "cpa":
            self.log("cpa_callback", "后端协议：把 OAuth callback 直接提交给 CPA")
            cpa_result = cpa_direct_oauth_callback({
                **self.payload,
                "callback_url": callback_url,
                "state": self.oauth_cpa_state or self.oauth_state,
            })
            session = self.session_from_cpa_callback_result(cpa_result, email_addr)
            self.log("success", "Protocol login succeeded", "success")
            return session

        self.log("token", "后端协议：交换 OpenAI OAuth token")
        session = self.exchange_oauth_callback(callback_url)
        email_from_token = access_token_email(session.get("access_token", ""))
        if email_from_token:
            session["email"] = email_from_token
        else:
            session["email"] = email_addr
        session["user"] = {**(session.get("user") if isinstance(session.get("user"), dict) else {}), "email": session["email"]}
        self.log("success", "Protocol login succeeded", "success")
        return session

    def session_from_cpa_callback_result(self, cpa_result: dict[str, Any], email_addr: str) -> dict[str, Any]:
        auth_file = (
            cpa_result.get("auth_file")
            or (cpa_result.get("result", {}).get("auth_file") if isinstance(cpa_result.get("result"), dict) else {})
            or (cpa_result.get("result", {}).get("data", {}).get("auth_file") if isinstance(cpa_result.get("result", {}).get("data"), dict) else {})
        )
        if isinstance(auth_file, dict) and first_text(auth_file.get("access_token"), auth_file.get("accessToken")):
            return {
                "access_token": first_text(auth_file.get("access_token"), auth_file.get("accessToken")),
                "accessToken": first_text(auth_file.get("access_token"), auth_file.get("accessToken")),
                "refresh_token": first_text(auth_file.get("refresh_token"), auth_file.get("refreshToken"), "cpa-managed"),
                "refreshToken": first_text(auth_file.get("refresh_token"), auth_file.get("refreshToken"), "cpa-managed"),
                "id_token": first_text(auth_file.get("id_token"), auth_file.get("idToken")),
                "idToken": first_text(auth_file.get("id_token"), auth_file.get("idToken")),
                "email": first_text(auth_file.get("email"), email_addr),
                "user": {"email": first_text(auth_file.get("email"), email_addr)},
                "cpa_oauth_result": cpa_result,
            }
        return {
            "access_token": "cpa-managed",
            "accessToken": "cpa-managed",
            "refresh_token": "cpa-managed",
            "refreshToken": "cpa-managed",
            "email": email_addr,
            "user": {"email": email_addr},
            "cpa_callback_only": True,
            "cpa_oauth_result": cpa_result,
        }

    def payload_has_cpa_config(self) -> bool:
        return bool(coerce_text(self.payload.get("base_url") or self.payload.get("baseUrl")) and coerce_text(self.payload.get("management_key") or self.payload.get("managementKey")))

    def set_cookie(self, name: str, value: str, domain: str, path: str = "/") -> None:
        if not value:
            return
        cookie = http.cookiejar.Cookie(
            version=0,
            name=name,
            value=value,
            port=None,
            port_specified=False,
            domain=domain,
            domain_specified=True,
            domain_initial_dot=domain.startswith("."),
            path=path,
            path_specified=True,
            secure=True,
            expires=None,
            discard=True,
            comment=None,
            comment_url=None,
            rest={},
            rfc2109=False,
        )
        self.cookie_jar.set_cookie(cookie)

    def prepare_oauth_authorize_url(self) -> str:
        if self.payload_has_cpa_config():
            data = cpa_direct_oauth_start(self.payload)
            authorize_url = coerce_text(data.get("authorize_url") or data.get("oauth_url"))
            if not authorize_url.startswith(("http://", "https://")):
                raise RuntimeError("CPA did not return a valid OAuth authorize URL")
            self.oauth_authorize_source = "cpa"
            self.oauth_cpa_state = coerce_text(data.get("state"))
            self.remember_oauth_params_from_authorize_url(authorize_url)
            return authorize_url
        self.oauth_authorize_source = "local"
        self.oauth_state = secrets.token_urlsafe(32)
        self.oauth_code_verifier = generate_openai_code_verifier()
        authorize_url = build_openai_oauth_authorize_url(self.oauth_state, openai_code_challenge(self.oauth_code_verifier))
        self.remember_oauth_params_from_authorize_url(authorize_url)
        return authorize_url

    def remember_oauth_params_from_authorize_url(self, authorize_url: str) -> None:
        parsed = urllib.parse.urlparse(authorize_url)
        query = urllib.parse.parse_qs(parsed.query)
        self.oauth_authorize_url = authorize_url
        self.oauth_state = first_text(query.get("state", [""])[0], self.oauth_state, self.oauth_cpa_state)
        self.oauth_redirect_uri = first_text(query.get("redirect_uri", [""])[0], self.oauth_redirect_uri, OPENAI_OAUTH_REDIRECT_URI)
        self.oauth_client_id = first_text(query.get("client_id", [""])[0], self.oauth_client_id, OPENAI_CODEX_CLIENT_ID)
        if not self.oauth_code_verifier and self.oauth_authorize_source == "local":
            self.oauth_code_verifier = generate_openai_code_verifier()

    def bootstrap_oauth_session(self, authorize_url: str) -> dict[str, Any]:
        attempts = [
            ("CPA 授权链接", authorize_url, "https://chatgpt.com/"),
            ("OpenAI OAuth API", self.oauth2_auth_url_from_authorize(authorize_url), authorize_url),
        ]
        best: dict[str, Any] = {"ok": False, "final_url": "", "status": None, "hint": ""}
        seen_starts: set[str] = set()
        for label, start_url, referer in attempts:
            if not start_url or start_url in seen_starts:
                continue
            seen_starts.add(start_url)
            state = self.follow_oauth_authorize_chain(start_url, referer, label)
            if state.get("ok"):
                return state
            if state.get("final_url") or state.get("status") is not None or state.get("hint"):
                best = state
        final_url = coerce_text(best.get("final_url"))
        if final_url:
            self.login_url = final_url if "auth.openai.com" in final_url else "https://auth.openai.com/log-in"
        ok = self.has_auth_session_cookie()
        if ok:
            return {"ok": True, "final_url": final_url}
        cookie_names = self.auth_cookie_names()
        final_label = self.safe_url_for_log(final_url) if final_url else "空"
        status = best.get("status")
        hint = coerce_text(best.get("hint")) or "没有收到 login_session / oai-client-auth-session cookie"
        error = f"OAuth 授权入口没有建立 auth.openai.com 登录会话：final={final_label}，HTTP {status or '-'}，cookies={cookie_names or '无'}，摘要：{hint}"
        self.log("authorize", error[:700], "error")
        return {**best, "ok": False, "error": error, "hint": hint}

    def follow_oauth_authorize_chain(self, start_url: str, referer: str, label: str, max_hops: int = 12) -> dict[str, Any]:
        current_url = self.normalize_auth_url(start_url)
        last_url = current_url
        last_status: int | None = None
        last_hint = ""
        visited: set[str] = set()
        for hop in range(max_hops):
            if not current_url or current_url in visited:
                break
            visited.add(current_url)
            try:
                resp = self.request(
                    current_url,
                    headers=self.headers(current_url, {
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
                        "Referer": referer or last_url or "https://chatgpt.com/",
                        "Upgrade-Insecure-Requests": "1",
                    }),
                    timeout=45,
                )
            except Exception as exc:
                last_hint = str(exc)[:260]
                self.log("authorize", f"OAuth {label} 第 {hop + 1} 跳请求异常：{last_hint}", "warning")
                return {"ok": False, "final_url": current_url, "status": last_status, "hint": last_hint}

            last_status = resp.status
            last_url = resp.url or current_url
            last_hint = self.oauth_response_hint(resp)
            next_url = self.next_oauth_authorize_url(resp, current_url)
            log_parts = [
                f"OAuth {label} 第 {hop + 1} 跳：HTTP {resp.status}",
                self.safe_url_for_log(last_url),
            ]
            if next_url:
                log_parts.append(f"-> {self.safe_url_for_log(next_url)}")
            elif last_hint:
                log_parts.append(f"摘要：{last_hint[:180]}")
            self.log("authorize", " ".join(log_parts), "info" if next_url or self.has_auth_session_cookie() else "warning")

            if self.has_auth_session_cookie() and not next_url:
                final_url = last_url
                self.login_url = final_url if "auth.openai.com" in final_url else "https://auth.openai.com/log-in"
                return {"ok": True, "final_url": final_url, "status": resp.status, "hint": last_hint}

            if not next_url:
                break
            referer = current_url
            current_url = self.normalize_auth_url(next_url)

        return {"ok": False, "final_url": last_url, "status": last_status, "hint": last_hint}

    def next_oauth_authorize_url(self, resp: ProtocolResponse, current_url: str) -> str:
        if resp.status in {301, 302, 303, 307, 308} and resp.location():
            return urllib.parse.urljoin(current_url, resp.location())
        data = resp.json()
        candidates: list[str] = []
        if isinstance(data, dict):
            nested = data.get("data") if isinstance(data.get("data"), dict) else {}
            candidates.extend([
                coerce_text(data.get("continue_url")),
                coerce_text(data.get("continueUrl")),
                coerce_text(data.get("url")),
                coerce_text(data.get("redirect_url")),
                coerce_text(data.get("redirectUrl")),
                coerce_text(data.get("authorize_url")),
                coerce_text(data.get("auth_url")),
                coerce_text(nested.get("continue_url")),
                coerce_text(nested.get("continueUrl")),
                coerce_text(nested.get("url")),
                coerce_text(nested.get("redirect_url")),
                coerce_text(nested.get("redirectUrl")),
                coerce_text(nested.get("authorize_url")),
                coerce_text(nested.get("auth_url")),
            ])
        text = resp.text or ""
        patterns = [
            r"window\.location(?:\.href)?\s*=\s*['\"]([^'\"]+)['\"]",
            r"location\.replace\(\s*['\"]([^'\"]+)['\"]",
            r"<a\b[^>]+href=['\"]([^'\"]+)['\"]",
            r"<form\b[^>]+action=['\"]([^'\"]+)['\"]",
        ]
        for pattern in patterns:
            for match in re.finditer(pattern, text, flags=re.I):
                candidates.append(html.unescape(match.group(1)))
        for candidate in candidates:
            candidate = coerce_text(candidate)
            if not candidate:
                continue
            joined = urllib.parse.urljoin(current_url, candidate)
            parsed = urllib.parse.urlparse(joined)
            if parsed.scheme in {"http", "https"} and parsed.netloc and self.is_oauth_chain_url(joined, current_url):
                return joined
        return ""

    @staticmethod
    def is_oauth_chain_url(candidate_url: str, current_url: str) -> bool:
        try:
            parsed = urllib.parse.urlparse(candidate_url)
            host = (parsed.hostname or "").lower()
            marker = f"{parsed.path}?{parsed.query}".lower()
            oauth_markers = ("oauth", "auth", "callback", "login", "log-in", "authorize", "accounts", "session", "email-verification", "consent", "workspace", "organization", "codex")
            if host in {"auth.openai.com", "auth0.openai.com", "chatgpt.com"}:
                return any(part in marker for part in oauth_markers)
            if "auth" in host and "openai.com" in host:
                return any(part in marker for part in oauth_markers)
            current = urllib.parse.urlparse(current_url)
            if host and host == (current.hostname or "").lower():
                return any(part in marker for part in oauth_markers)
        except Exception:
            return False
        return False

    def oauth_response_hint(self, resp: ProtocolResponse) -> str:
        content_type = coerce_text(resp.headers.get("Content-Type") or resp.headers.get("content-type")).lower()
        text = resp.text or ""
        if "json" in content_type or text.lstrip().startswith(("{", "[")):
            return protocol_compact_error(resp.json())
        return protocol_compact_error(text)

    def has_auth_session_cookie(self) -> bool:
        return self.has_cookie("login_session") or self.has_cookie("oai-client-auth-session")

    def auth_cookie_names(self) -> str:
        names = sorted({cookie.name for cookie in self.cookie_jar if "openai.com" in coerce_text(cookie.domain)})
        return ",".join(names)

    @staticmethod
    def safe_url_for_log(value: str) -> str:
        raw = coerce_text(value)
        if not raw:
            return ""
        try:
            parsed = urllib.parse.urlparse(raw)
            if not parsed.scheme or not parsed.netloc:
                return raw[:220]
            query = urllib.parse.parse_qs(parsed.query)
            safe_items: list[tuple[str, str]] = []
            for key in ("response_type", "client_id", "redirect_uri", "state", "screen_hint", "email"):
                if key not in query:
                    continue
                item = coerce_text(query.get(key, [""])[0])
                if key == "state" and len(item) > 10:
                    item = f"...{item[-8:]}"
                elif key == "email" and item:
                    item = "***"
                elif key == "redirect_uri" and item:
                    p = urllib.parse.urlparse(item)
                    item = urllib.parse.urlunparse((p.scheme, p.netloc, p.path, "", "", ""))
                safe_items.append((key, item))
            safe_query = urllib.parse.urlencode(safe_items)
            return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", safe_query, ""))[:260]
        except Exception:
            return raw[:220]

    def oauth2_auth_url_from_authorize(self, authorize_url: str) -> str:
        parsed = urllib.parse.urlparse(authorize_url)
        if not parsed.query:
            return ""
        return urllib.parse.urlunparse(("https", "auth.openai.com", "/api/oauth/oauth2/auth", "", parsed.query, ""))

    def has_cookie(self, name: str) -> bool:
        return bool(self.cookie_value(name))

    def get_csrf_token(self) -> str:
        url = "https://chatgpt.com/api/auth/csrf"
        resp = self.request(url, headers=self.headers(url, {"Referer": "https://chatgpt.com/auth/login"}))
        data = resp.json()
        csrf_token = coerce_text(data.get("csrfToken"))
        if resp.status != 200 or not csrf_token:
            compact = protocol_compact_error(data)
            proxy_text = "已启用代理" if self.proxy_url else "未启用代理"
            raise LoginFlowError(
                f"CSRF 校验失败：HTTP {resp.status} - {compact}",
                code="csrf_or_risk_blocked",
                hint=f"{proxy_text}。请确认整轮登录使用同一出口 IP/cookie 会话，然后重试协议登录。",
                status=resp.status,
                retryable=True,
            )
        return csrf_token

    def signin_openai(self, csrf_token: str) -> str:
        attempts = [
            {
                "url": "https://chatgpt.com/api/auth/signin/openai",
                "callbackUrl": "https://chatgpt.com/",
                "referer": "https://chatgpt.com/auth/login",
            },
            {
                "url": "https://chatgpt.com/api/auth/signin/login-web?callbackUrl=%2F",
                "callbackUrl": "/",
                "referer": "https://chatgpt.com/",
            },
        ]
        last_url = ""
        for attempt in attempts:
            url = attempt["url"]
            resp = self.request(
                url,
                method="POST",
                form_data={"callbackUrl": attempt["callbackUrl"], "csrfToken": csrf_token, "json": "true"},
                headers=self.headers(url, {
                    "Origin": "https://chatgpt.com",
                    "Referer": attempt["referer"],
                }),
            )
            data = resp.json()
            last_url = coerce_text(data.get("url") or resp.location())
            if last_url and "/api/auth/signin?csrf=true" not in last_url:
                return urllib.parse.urljoin(url, last_url)
        raise RuntimeError(f"signin did not return authorize URL: {last_url or 'empty'}")

    def follow_authorize(self, auth_url: str) -> dict[str, Any]:
        state = {"is_modern": False, "login_url": "", "last_url": auth_url}
        current_url = auth_url
        for _ in range(12):
            parsed = urllib.parse.urlparse(current_url)
            if parsed.query:
                qs = urllib.parse.parse_qs(parsed.query)
                self.state = first_text(qs.get("state", [""])[0], self.state)
            if parsed.hostname == "auth.openai.com" and (
                "/api/accounts/authorize" in parsed.path or parsed.path == "/log-in"
            ):
                state["is_modern"] = True

            resp = self.request(
                current_url,
                headers=self.headers(current_url, {
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Referer": "https://chatgpt.com/",
                }),
            )
            state["last_url"] = current_url
            if 300 <= resp.status < 400 and resp.location():
                current_url = urllib.parse.urljoin(current_url, resp.location())
                state["last_url"] = current_url
                loc = urllib.parse.urlparse(current_url)
                if loc.query:
                    qs = urllib.parse.parse_qs(loc.query)
                    self.state = first_text(qs.get("state", [""])[0], self.state)
                if loc.hostname == "auth.openai.com" and loc.path == "/log-in":
                    state["is_modern"] = True
                    state["login_url"] = current_url
                    self.login_url = current_url
                    self.request(
                        current_url,
                        headers=self.headers(current_url, {
                            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                            "Referer": "https://chatgpt.com/auth/login",
                        }),
                    )
                    return state
                if "/u/login/identifier" in current_url or "/u/login/password" in current_url:
                    state["login_url"] = current_url
                    self.login_url = current_url
                    return state
                continue
            if parsed.hostname in {"auth.openai.com", "auth0.openai.com"}:
                state["login_url"] = current_url
                self.login_url = current_url
                return state
            break
        return state

    def authorize_continue(self, email_addr: str) -> dict[str, Any]:
        url = "https://auth.openai.com/api/accounts/authorize/continue"
        headers = self.headers(url, {
            "Accept": "application/json",
            "Origin": "https://auth.openai.com",
            "Referer": "https://auth.openai.com/log-in?usernameKind=email",
        })
        if self.sentinel_token:
            headers["openai-sentinel-token"] = self.sentinel_token
        payload = {"username": {"kind": "email", "value": email_addr}}
        resp = self.request(
            url,
            method="POST",
            json_data=payload,
            headers=headers,
        )
        data = resp.json()
        if resp.status == 400 and "invalid_auth_step" in json.dumps(data, ensure_ascii=False):
            self.log("authorize", "OAuth login_session 失效，重新建立授权会话后重试", "warning")
            self.bootstrap_oauth_session(self.auth_url)
            headers = self.headers(url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": "https://auth.openai.com/log-in?usernameKind=email",
            })
            self.sentinel_token = generate_openai_sentinel_token(self.device_id, "authorize_continue", self.proxy_url)
            if self.sentinel_token:
                headers["openai-sentinel-token"] = self.sentinel_token
            resp = self.request(
                url,
                method="POST",
                json_data=payload,
                headers=headers,
            )
            data = resp.json()
        if resp.status != 200:
            raise RuntimeError(f"submit email failed: HTTP {resp.status} - {protocol_compact_error(data)}")
        return data

    def complete_modern_login(self, step: dict[str, Any], password: str, issued_after: float) -> str:
        current_step = step or {}
        continue_url = self.normalize_auth_url(self.extract_continue_url(current_step))
        page_type = self.extract_page_type(current_step)
        mode = self.extract_email_verification_mode(current_step)
        self.log("identifier", f"登录步骤：page={page_type or '-'}，mode={mode or '-'}", "info")

        if (page_type == "login_password" or "/log-in/password" in continue_url) and password:
            self.log("password", "Protocol login: submit password")
            self.sentinel_token = generate_openai_sentinel_token(self.device_id, "password_verify", self.proxy_url)
            current_step = self.submit_modern_password(password)
            continue_url = self.normalize_auth_url(self.extract_continue_url(current_step))
            page_type = self.extract_page_type(current_step)
            mode = self.extract_email_verification_mode(current_step) or mode
        elif page_type == "login_password" or "/log-in/password" in continue_url:
            self.log("send_code", "Protocol login: use email code path", "info")
            self.sentinel_token = generate_openai_sentinel_token(self.device_id, "email_verification", self.proxy_url)
            if not self.kickoff_modern_otp(mode):
                self.log("send_code", "OpenAI 发码接口没有返回确认，继续等待邮箱新验证码", "warning")
            continue_url = ""
            page_type = "email_otp_verification"

        if continue_url and not self.needs_modern_otp(page_type, continue_url):
            return continue_url

        self.log("waiting_code", "Protocol login: waiting for email code")
        code = manual_email_code_for_payload(self.payload)
        if code:
            self.log("waiting_code", "使用手动填写的邮箱验证码", "info")
        else:
            code = fetch_login_verification_code(self.payload, since=issued_after, attempts=12, delay=5)
        if not code:
            self.log("send_code", "Protocol login: request a fresh email code", "warning")
            resent_after = time.time()
            self.sentinel_token = generate_openai_sentinel_token(self.device_id, "email_verification", self.proxy_url)
            self.kickoff_modern_otp(mode)
            code = fetch_login_verification_code(self.payload, since=resent_after, attempts=20, delay=5)
        if not code:
            raise RuntimeError("no verification code was found in local mailbox credentials")

        self.log("verify_code", "Protocol login: submit email code")
        current_step = self.submit_modern_code(code)
        continue_url = self.normalize_auth_url(self.extract_continue_url(current_step))
        if self.needs_phone_verification(current_step, continue_url):
            continue_url = self.complete_phone_verification(current_step, continue_url)
        if not continue_url:
            raise RuntimeError(f"email code accepted but no continue URL returned: {protocol_compact_error(current_step)}")
        return continue_url

    def complete_phone_verification(self, step: dict[str, Any], continue_url: str = "") -> str:
        self.log("phone_code", "账号要求手机二次验证", "warning")
        phone_hint = extract_phone_hint_from_step(step, continue_url)
        if phone_hint:
            self.payload["_detected_phone_hint"] = phone_hint
            self.log("phone_pool", f"检测到账号使用手机号尾号 {phone_hint[-4:]}", "info")
        if self.needs_add_phone(step, continue_url):
            continue_url = self.submit_phone_number_for_verification(continue_url, phone_hint)
        elif self.needs_phone_channel_selection(step, continue_url):
            continue_url = self.select_phone_otp_channel(step, continue_url)
        code = self.fetch_phone_verification_code(phone_hint)
        if not code:
            raise LoginFlowError(
                "手机二次验证失败：没有收到手机验证码。",
                code="phone_2fa_failed",
                hint="账号已经通过邮箱验证码，但后续要求手机短信二次验证。请绑定长效手机 API，或在任务运行时手动输入手机验证码。",
                retryable=False,
            )
        self.log("phone_code", "已取到手机验证码，正在提交", "info")
        current_step = self.submit_phone_verification_code(code, continue_url)
        next_url = self.normalize_auth_url(self.extract_continue_url(current_step))
        if not next_url and self.needs_phone_verification(current_step, ""):
            raise LoginFlowError(
                "手机二次验证失败：验证码无效或仍停留在手机验证步骤。",
                code="phone_2fa_failed",
                hint="手机验证码提交后仍未进入授权回调，通常是验证码无效、过期或该号码无法完成验证。",
                retryable=False,
            )
        if not next_url:
            raise LoginFlowError(
                f"手机二次验证失败：没有返回继续授权地址。{protocol_compact_error(current_step)}",
                code="phone_2fa_failed",
                hint="手机验证码已提交，但 OpenAI 没有返回可继续的 OAuth 地址；请保留日志用于确认返回结构。",
                retryable=False,
            )
        return next_url

    def resolve_phone_code_source(self, phone_hint: str = "", *, allow_batch: bool = False) -> dict[str, str]:
        entries = phone_pool_entries_from_payload(self.payload)
        account_email = coerce_text(self.payload.get("email")).lower()
        hint = phone_hint or coerce_text(self.payload.get("_detected_phone_hint"))
        by_hint = phone_pool_match_by_hint(entries, hint)
        if by_hint:
            return by_hint
        bound = [entry for entry in entries if account_email and entry["account_email"] == account_email]
        if len(bound) == 1:
            return bound[0]
        phone = coerce_text(self.payload.get("phone_number") or self.payload.get("phoneNumber"))
        api_url = coerce_text(self.payload.get("phone_api_url") or self.payload.get("phoneApiUrl"))
        provider = normalize_phone_provider(self.payload.get("phone_provider"))
        api_key = coerce_text(self.payload.get("phone_api_key"))
        activation_id = coerce_text(self.payload.get("phone_activation_id"))
        endpoint = coerce_text(self.payload.get("phone_provider_endpoint"))
        valid_source = bool(api_url) if provider == "custom" else bool(api_key and activation_id)
        if phone and valid_source:
            return {
                "id": coerce_text(self.payload.get("phone_binding_id") or self.payload.get("phoneBindingId")),
                "mode": "payload",
                "phone": phone,
                "phone_digits": normalize_phone_digits(phone),
                "provider": provider,
                "api_url": api_url,
                "api_key": api_key,
                "activation_id": activation_id,
                "endpoint": endpoint,
                "account_email": account_email,
            }
        if allow_batch:
            batch = [entry for entry in entries if not entry["account_email"] or entry["mode"] == "batch"]
            if batch:
                return batch[0]
        return {}

    def submit_phone_number_for_verification(self, continue_url: str = "", phone_hint: str = "") -> str:
        source = self.resolve_phone_code_source(phone_hint, allow_batch=True)
        phone = coerce_text(source.get("phone"))
        if not phone:
            raise LoginFlowError(
                "手机二次验证失败：账号要求绑定手机号，但当前账号没有绑定长效手机。",
                code="phone_2fa_failed",
                hint="这个提示窗需要先提交手机号，再收短信验证码。请在长效手机池给该账号绑定手机号和 API URL 后重试。",
                retryable=False,
            )
        self.payload["phone_number"] = phone
        self.payload["phone_api_url"] = coerce_text(source.get("api_url"))
        self.payload["phone_provider"] = coerce_text(source.get("provider"))
        self.payload["phone_api_key"] = coerce_text(source.get("api_key"))
        self.payload["phone_activation_id"] = coerce_text(source.get("activation_id"))
        self.payload["phone_provider_endpoint"] = coerce_text(source.get("endpoint"))
        self.log("phone_pool", "提交绑定手机号", "info")
        referer = continue_url or "https://auth.openai.com/add-phone"
        form_url = self.normalize_auth_url(referer)
        attempts = [
            (form_url if "/add-phone" in urllib.parse.urlparse(form_url).path else "https://auth.openai.com/add-phone", {"phoneNumber": phone}),
            ("https://auth.openai.com/api/accounts/phone-number", {"phone_number": phone, "phoneNumber": phone}),
            ("https://auth.openai.com/api/accounts/phone-verification/send", {"phone_number": phone, "phoneNumber": phone}),
        ]
        last_status = 0
        last_data: dict[str, Any] = {}
        for url, body in attempts:
            if not url:
                continue
            is_form = "/api/" not in urllib.parse.urlparse(url).path
            resp = self.request(
                url,
                method="POST",
                form_data={"phoneNumber": phone} if is_form else None,
                json_data=None if is_form else body,
                headers=self.headers(url, {
                    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8" if is_form else "application/json",
                    "Origin": "https://auth.openai.com",
                    "Referer": referer,
                }),
                timeout=45,
            )
            last_status = resp.status
            if resp.status in {301, 302, 303, 307, 308} and resp.location():
                return urllib.parse.urljoin(url, resp.location())
            data = resp.json()
            last_data = data
            next_url = self.normalize_auth_url(self.extract_continue_url(data))
            if resp.status == 200 and next_url:
                return next_url
            if resp.status == 200 and self.needs_phone_verification(data, resp.url):
                return resp.url or "https://auth.openai.com/phone-verification"
        raise LoginFlowError(
            f"手机二次验证失败：手机号提交失败 HTTP {last_status or '-'} - {protocol_compact_error(last_data)}",
            code="phone_2fa_failed",
            hint="账号要求先提交手机号，但目标站没有接受当前号码。请更换绑定手机或检查号码格式。",
            status=last_status or None,
            retryable=False,
        )

    def select_phone_otp_channel(self, step: dict[str, Any], continue_url: str = "") -> str:
        referer = self.normalize_auth_url(continue_url) or "https://auth.openai.com/phone-otp/select-channel"
        phone_hint = extract_phone_hint_from_step(step, continue_url)
        source = self.resolve_phone_code_source(phone_hint, allow_batch=True)
        phone = coerce_text(source.get("phone"))
        self.log("phone_code", "进入手机验证码通道，尝试发送短信", "info")
        try:
            page_resp = self.request(
                referer,
                headers=self.headers(referer, {
                    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                    "Referer": "https://auth.openai.com/email-verification",
                }),
                timeout=45,
            )
            if page_resp.status in {301, 302, 303, 307, 308} and page_resp.location():
                return urllib.parse.urljoin(referer, page_resp.location())
            page_data = page_resp.json()
            page_hint = extract_phone_hint_from_step(page_data, page_resp.url or referer)
            if page_hint and not phone_hint:
                phone_hint = page_hint
                self.payload["_detected_phone_hint"] = phone_hint
        except Exception as exc:
            self.log("phone_code", f"读取手机验证页失败，继续尝试发码：{str(exc)[:120]}", "warning")

        attempts = [
            ("https://auth.openai.com/api/accounts/phone-otp/select-channel", {"channel": "sms"}),
            ("https://auth.openai.com/api/accounts/phone-otp/select-channel", {"type": "sms"}),
            ("https://auth.openai.com/api/accounts/phone-otp/send", {"channel": "sms"}),
            ("https://auth.openai.com/api/accounts/phone-otp/resend", {}),
            ("https://auth.openai.com/api/accounts/add-phone/send", {"channel": "sms"}),
            ("https://auth.openai.com/api/accounts/phone-verification/send", {"channel": "sms"}),
        ]
        last_status = 0
        last_data: dict[str, Any] = {}
        for url, body in attempts:
            request_body = dict(body)
            if phone and ("/add-phone/" in url or "/phone-verification/" in url):
                request_body.update({"phone_number": phone, "phoneNumber": phone})
            headers = self.headers(url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": referer,
            })
            if self.sentinel_token:
                headers["openai-sentinel-token"] = self.sentinel_token
            resp = self.request(url, method="POST", json_data=request_body, headers=headers, timeout=45)
            last_status = resp.status
            if resp.status in {301, 302, 303, 307, 308} and resp.location():
                self.log("phone_code", "已请求手机验证码，等待接码", "info")
                return urllib.parse.urljoin(url, resp.location())
            data = resp.json()
            last_data = data
            next_url = self.normalize_auth_url(self.extract_continue_url(data))
            if resp.status == 200:
                self.log("phone_code", "已请求手机验证码，等待接码", "info")
                return next_url or "https://auth.openai.com/phone-otp"
            if resp.status in {400, 401, 403} and re.search(r"invalid|expired|incorrect|验证码", protocol_compact_error(data), re.I):
                continue
        if last_status:
            self.log("phone_code", f"手机短信通道请求未确认：HTTP {last_status}", "warning")
            if last_data:
                self.log("phone_code", protocol_compact_error(last_data), "warning")
        return referer or "https://auth.openai.com/phone-otp"

    def fetch_phone_verification_code(self, phone_hint: str = "", attempts: int = 24, delay: float = 5) -> str:
        source = self.resolve_phone_code_source(phone_hint, allow_batch=False)
        phone = coerce_text(source.get("phone"))
        if phone and source:
            self.payload["phone_number"] = phone
            self.payload["phone_api_url"] = coerce_text(source.get("api_url"))
            self.payload["phone_provider"] = coerce_text(source.get("provider"))
            self.payload["phone_api_key"] = coerce_text(source.get("api_key"))
            self.payload["phone_activation_id"] = coerce_text(source.get("activation_id"))
            self.payload["phone_provider_endpoint"] = coerce_text(source.get("endpoint"))
            self.log("phone_pool", f"按手机号匹配长效手机尾号 {normalize_phone_digits(phone)[-4:]}", "info")
        since = str(int(time.time()))
        for attempt in range(1, max(1, attempts) + 1):
            raise_if_login_job_cancelled(self.job_id)
            manual_code = manual_phone_code_for_payload(self.payload)
            if manual_code:
                self.log("manual_phone_code", "使用手动填写的手机验证码", "info")
                return manual_code
            if phone and source:
                try:
                    result = poll_phone_code({**source, "account_email": self.payload.get("email", ""), "since": since})
                    if result.get("code"):
                        self.log("phone_code", "已从长效手机 API 收到验证码", "success")
                        return coerce_text(result.get("code"))
                    if attempt == 1 or attempt % 4 == 0:
                        self.log("phone_code", "等待手机验证码", "warning")
                except Exception as exc:
                    if attempt == 1 or attempt % 4 == 0:
                        self.log("phone_code", f"手机取码失败：{str(exc)[:180]}", "warning")
            elif attempt == 1:
                self.log("phone_code", "未绑定长效手机，等待手动输入手机验证码", "warning")
            time.sleep(max(1, delay))
        return ""

    def submit_phone_verification_code(self, code: str, referer_url: str = "") -> dict[str, Any]:
        referer = referer_url or "https://auth.openai.com/phone-verification"
        form_url = self.normalize_auth_url(referer)
        form_path = urllib.parse.urlparse(form_url).path
        if form_url and ("/phone-verification" in form_path or "/phone-otp" in form_path):
            resp = self.request(
                form_url,
                method="POST",
                form_data={"code": code},
                headers=self.headers(form_url, {
                    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                    "Origin": "https://auth.openai.com",
                    "Referer": referer,
                }),
                timeout=45,
            )
            if resp.status in {301, 302, 303, 307, 308} and resp.location():
                return {"continue_url": urllib.parse.urljoin(form_url, resp.location())}
            if resp.status == 200:
                data = resp.json()
                if self.extract_continue_url(data):
                    return data
                if not self.needs_phone_verification(data, resp.url or form_url):
                    return {"continue_url": resp.url or form_url}
        attempts = [
            ("POST", "https://auth.openai.com/api/accounts/phone-verification/validate", {"code": code}),
            ("POST", "https://auth.openai.com/api/accounts/phone-otp/validate", {"code": code}),
            ("POST", "https://auth.openai.com/api/accounts/sms/validate", {"code": code}),
        ]
        last_status = 0
        last_data: dict[str, Any] = {}
        for method, url, body in attempts:
            headers = self.headers(url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": referer,
            })
            if self.sentinel_token:
                headers["openai-sentinel-token"] = self.sentinel_token
            resp = self.request(url, method=method, json_data=body, headers=headers, timeout=45)
            last_status = resp.status
            if resp.status in {301, 302, 303, 307, 308} and resp.location():
                return {"continue_url": urllib.parse.urljoin(url, resp.location())}
            data = resp.json()
            last_data = data
            if resp.status == 200:
                return data
            compact = protocol_compact_error(data)
            if resp.status in {400, 401, 403} and re.search(r"invalid|expired|incorrect|code|验证码", compact, re.I):
                break
        raise LoginFlowError(
            f"手机二次验证失败：HTTP {last_status or '-'} - {protocol_compact_error(last_data)}",
            code="phone_2fa_failed",
            hint="账号要求手机二次验证，但短信验证码提交未通过。请确认收到的是本轮最新验证码。",
            status=last_status or None,
            retryable=False,
        )

    def submit_modern_password(self, password: str) -> dict[str, Any]:
        url = "https://auth.openai.com/api/accounts/password/verify"
        headers = self.headers(url, {
            "Accept": "application/json",
            "Origin": "https://auth.openai.com",
            "Referer": "https://auth.openai.com/log-in/password",
        })
        if self.sentinel_token:
            headers["openai-sentinel-token"] = self.sentinel_token
        resp = self.request(url, method="POST", json_data={"password": password}, headers=headers)
        data = resp.json()
        if resp.status != 200:
            raise RuntimeError(f"password verify failed: HTTP {resp.status} - {protocol_compact_error(data)}")
        return data

    def kickoff_modern_otp(self, mode: str = "") -> bool:
        mode_lc = coerce_text(mode).lower()
        payload_mode = coerce_text(self.payload.get("mode") or "login").lower()
        existing = (
            payload_mode != "signup"
            or "passwordless_login" in mode_lc
            or "existing" in mode_lc
        )
        attempts = (
            [
                ("POST", "https://auth.openai.com/api/accounts/email-otp/resend", "https://auth.openai.com/email-verification", None),
                ("GET", "https://auth.openai.com/api/accounts/email-otp/send", "https://auth.openai.com/email-verification", None),
                ("POST", "https://auth.openai.com/api/accounts/passwordless/send-otp", "https://auth.openai.com/email-verification", {}),
            ]
            if existing
            else [
                ("POST", "https://auth.openai.com/api/accounts/passwordless/send-otp", "https://auth.openai.com/create-account/password", {}),
                ("POST", "https://auth.openai.com/api/accounts/email-otp/resend", "https://auth.openai.com/email-verification", None),
                ("GET", "https://auth.openai.com/api/accounts/email-otp/send", "https://auth.openai.com/email-verification", None),
            ]
        )
        for method, url, referer, body in attempts:
            headers = self.headers(url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": referer,
            })
            if self.sentinel_token:
                headers["openai-sentinel-token"] = self.sentinel_token
            try:
                resp = self.request(url, method=method, json_data=body, headers=headers, timeout=30)
                if resp.status == 200:
                    self.log("send_code", f"OpenAI 已返回发送/重发验证码请求：{urllib.parse.urlparse(url).path}", "info")
                    return True
            except Exception:
                continue
        return False

    def submit_modern_code(self, code: str) -> dict[str, Any]:
        url = "https://auth.openai.com/api/accounts/email-otp/validate"
        headers = self.headers(url, {
            "Accept": "application/json",
            "Origin": "https://auth.openai.com",
            "Referer": "https://auth.openai.com/email-verification",
        })
        if self.sentinel_token:
            headers["openai-sentinel-token"] = self.sentinel_token
        resp = self.request(url, method="POST", json_data={"code": code}, headers=headers)
        data = resp.json()
        if resp.status != 200:
            raise RuntimeError(f"email code verify failed: HTTP {resp.status} - {protocol_compact_error(data)}")
        next_url = self.normalize_auth_url(self.extract_continue_url(data))
        self.log("verify_code", f"验证码提交响应：page={self.extract_page_type(data) or '-'}，next={self.safe_url_for_log(next_url) if next_url else '-'}", "info")
        return data

    def capture_oauth_callback(self, start_url: str, max_hops: int = 18) -> tuple[str, str]:
        current_url = self.normalize_auth_url(start_url)
        last_url = current_url
        chose_account = False
        for hop in range(max_hops):
            if self.callback_has_code(current_url):
                return current_url, current_url
            try:
                resp = self.request(
                    current_url,
                    headers=self.headers(current_url, {
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Referer": last_url if hop else "https://chatgpt.com/",
                        "Upgrade-Insecure-Requests": "1",
                    }),
                    timeout=45,
                )
            except Exception as exc:
                maybe = re.search(r"(https?://(?:localhost|127\.0\.0\.1):1455/auth/callback[^\s'\"<>]+)", str(exc))
                if maybe and self.callback_has_code(maybe.group(1)):
                    return maybe.group(1), maybe.group(1)
                raise
            last_url = resp.url or current_url
            if self.callback_has_code(last_url):
                return last_url, last_url
            if resp.status == 200:
                if self.is_workspace_or_consent_url(current_url):
                    next_url = self.submit_workspace_and_org(current_url)
                    if next_url:
                        if self.callback_has_code(next_url):
                            return next_url, next_url
                        current_url = self.normalize_auth_url(next_url)
                        continue
                if "/choose-an-account" in current_url and not chose_account:
                    chose_account = True
                    next_url = self.choose_account_from_html(resp.text, current_url)
                    if next_url:
                        current_url = self.normalize_auth_url(next_url)
                        continue
            if resp.status not in {301, 302, 303, 307, 308}:
                break
            loc = resp.location()
            if not loc:
                break
            loc = urllib.parse.urljoin(current_url, loc)
            if self.callback_has_code(loc):
                return loc, loc
            current_url = loc
        return "", last_url

    def callback_has_code(self, url: str) -> bool:
        if not url:
            return False
        try:
            parsed = urllib.parse.urlparse(url)
            redirect = urllib.parse.urlparse(self.oauth_redirect_uri)
            if parsed.scheme != redirect.scheme or parsed.hostname != redirect.hostname:
                return False
            if (parsed.port or (443 if parsed.scheme == "https" else 80)) != (redirect.port or (443 if redirect.scheme == "https" else 80)):
                return False
            if parsed.path.rstrip("/") != redirect.path.rstrip("/"):
                return False
            query = urllib.parse.parse_qs(parsed.query)
            return bool(first_text(query.get("code", [""])[0]))
        except Exception:
            return False

    @staticmethod
    def is_workspace_or_consent_url(url: str) -> bool:
        lowered = coerce_text(url).lower()
        return any(part in lowered for part in ["/workspace", "/sign-in-with-chatgpt/", "/consent", "/organization"])

    def submit_workspace_and_org(self, referer_url: str) -> str:
        session_data = self.decode_oauth_session_cookie()
        workspace_id = self.first_workspace_id(session_data)
        if not workspace_id:
            return ""
        url = "https://auth.openai.com/api/accounts/workspace/select"
        headers = self.headers(url, {
            "Accept": "application/json",
            "Origin": "https://auth.openai.com",
            "Referer": referer_url,
        })
        resp = self.request(url, method="POST", json_data={"workspace_id": workspace_id}, headers=headers, timeout=45)
        if resp.status in {301, 302, 303, 307, 308} and resp.location():
            return urllib.parse.urljoin(url, resp.location())
        data = resp.json()
        next_url = self.extract_continue_url(data)
        if next_url:
            return self.normalize_auth_url(next_url)
        orgs = data.get("data", {}).get("orgs", []) if isinstance(data.get("data"), dict) else []
        if not orgs and isinstance(session_data, dict):
            orgs = session_data.get("orgs") if isinstance(session_data.get("orgs"), list) else []
        if not orgs:
            return ""
        org = orgs[0] if isinstance(orgs[0], dict) else {}
        org_id = coerce_text(org.get("id"))
        projects = org.get("projects") if isinstance(org.get("projects"), list) else []
        body = {"org_id": org_id}
        if projects and isinstance(projects[0], dict) and projects[0].get("id"):
            body["project_id"] = projects[0]["id"]
        if not org_id:
            return ""
        org_url = "https://auth.openai.com/api/accounts/organization/select"
        org_resp = self.request(
            org_url,
            method="POST",
            json_data=body,
            headers=self.headers(org_url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": self.normalize_auth_url(next_url) or referer_url,
            }),
            timeout=45,
        )
        if org_resp.status in {301, 302, 303, 307, 308} and org_resp.location():
            return urllib.parse.urljoin(org_url, org_resp.location())
        return self.normalize_auth_url(self.extract_continue_url(org_resp.json()))

    def choose_account_from_html(self, html_text: str, referer_url: str) -> str:
        match = re.search(r"us_[A-Za-z0-9_-]{12,}", html_text or "")
        if not match:
            return ""
        session_id = match.group(0)
        url = "https://auth.openai.com/api/accounts/session/select"
        resp = self.request(
            url,
            method="POST",
            json_data={"session_id": session_id},
            headers=self.headers(url, {
                "Accept": "application/json",
                "Origin": "https://auth.openai.com",
                "Referer": referer_url,
            }),
            timeout=45,
        )
        if resp.status in {301, 302, 303, 307, 308} and resp.location():
            return urllib.parse.urljoin(url, resp.location())
        data = resp.json()
        next_url = self.extract_continue_url(data)
        return self.normalize_auth_url(next_url) if next_url else referer_url

    def decode_oauth_session_cookie(self) -> dict[str, Any]:
        raw_value = self.cookie_value("oai-client-auth-session")
        if not raw_value:
            return {}
        values = [raw_value]
        try:
            decoded = urllib.parse.unquote(raw_value)
            if decoded != raw_value:
                values.append(decoded)
        except Exception:
            pass
        for value in values:
            clean = value.strip().strip("\"'")
            parts = clean.split(".") if "." in clean else [clean]
            for part in parts[:2]:
                try:
                    padded = part + "=" * (-len(part) % 4)
                    data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace"))
                    if isinstance(data, dict):
                        return data
                except Exception:
                    continue
        return {}

    @staticmethod
    def first_workspace_id(data: dict[str, Any]) -> str:
        if not isinstance(data, dict):
            return ""
        direct = first_text(data.get("workspace_id"), data.get("workspaceId"))
        if direct:
            return direct
        workspaces = data.get("workspaces") if isinstance(data.get("workspaces"), list) else []
        for item in workspaces:
            if isinstance(item, dict) and item.get("id"):
                return coerce_text(item.get("id"))
        return ""

    def exchange_oauth_callback(self, callback_url: str) -> dict[str, Any]:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(callback_url).query)
        error = first_text(query.get("error", [""])[0], query.get("error_description", [""])[0])
        if error:
            raise RuntimeError(f"OpenAI OAuth authorization failed: {error}")
        returned_state = first_text(query.get("state", [""])[0])
        expected_state = self.oauth_state or self.oauth_cpa_state
        if expected_state and returned_state and returned_state != expected_state:
            raise RuntimeError("OpenAI OAuth state mismatch")
        code = first_text(query.get("code", [""])[0])
        if not code:
            raise RuntimeError("OAuth callback missing authorization code")
        if not self.oauth_code_verifier:
            raise RuntimeError("OAuth callback captured, but code_verifier is unavailable; CPA callback was submitted but local token exchange cannot run")
        status, data, raw = exchange_openai_oauth_code(code, self.oauth_code_verifier, proxy_url=self.proxy_url)
        if status != 200:
            compact = protocol_compact_error(data) or raw[:260]
            raise RuntimeError(f"OpenAI OAuth token exchange failed: HTTP {status} - {compact}")
        if not coerce_text(data.get("access_token")):
            raise RuntimeError("OpenAI OAuth token exchange succeeded but returned no access_token")
        if not coerce_text(data.get("refresh_token")):
            raise RuntimeError("OpenAI OAuth token exchange succeeded but returned no refresh_token")
        return merge_session_with_oauth({}, data)

    def follow_callback(self, callback_url: str) -> None:
        current_url = self.normalize_auth_url(callback_url)
        for _ in range(12):
            resp = self.request(
                current_url,
                headers=self.headers(current_url, {
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                }),
            )
            if 300 <= resp.status < 400 and resp.location():
                current_url = urllib.parse.urljoin(current_url, resp.location())
                parsed = urllib.parse.urlparse(current_url)
                if parsed.hostname == "chatgpt.com" and not parsed.path.startswith("/api/auth/"):
                    return
                continue
            return

    def get_session(self) -> dict[str, Any]:
        url = "https://chatgpt.com/api/auth/session"
        resp = self.request(url, headers=self.headers(url, {"Referer": "https://chatgpt.com/"}))
        data = resp.json()
        if resp.status != 200:
            raise RuntimeError(f"session request failed: HTTP {resp.status} - {protocol_compact_error(data)}")
        return data

    def get_session_cookie(self) -> str:
        names = [
            "__Secure-next-auth.session-token",
            "__Secure-authjs.session-token",
            "next-auth.session-token",
            "authjs.session-token",
        ]
        for name in names:
            direct = self.cookie_value(name)
            if direct:
                return direct
            chunks: list[tuple[int, str]] = []
            for cookie in self.cookie_jar:
                if cookie.name.startswith(f"{name}."):
                    try:
                        idx = int(cookie.name.rsplit(".", 1)[1])
                    except ValueError:
                        continue
                    chunks.append((idx, cookie.value))
            if chunks:
                return "".join(value for _, value in sorted(chunks))
        return ""

    def cookie_value(self, name: str) -> str:
        for cookie in self.cookie_jar:
            if cookie.name == name:
                return coerce_text(cookie.value)
        return ""

    @staticmethod
    def extract_continue_url(data: dict[str, Any]) -> str:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        payload = page.get("payload") if isinstance(page.get("payload"), dict) else {}
        return first_text(
            data.get("continue_url"),
            data.get("continueUrl"),
            data.get("redirect_url"),
            data.get("redirectUrl"),
            data.get("url"),
            payload.get("continue_url"),
        )

    @staticmethod
    def extract_page_type(data: dict[str, Any]) -> str:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        return coerce_text(page.get("type") or data.get("page_type"))

    @staticmethod
    def needs_phone_verification(data: dict[str, Any], continue_url: str = "") -> bool:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        payload = page.get("payload") if isinstance(page.get("payload"), dict) else {}
        markers = " ".join([
            coerce_text(page.get("type")),
            coerce_text(data.get("page_type")),
            coerce_text(data.get("step")),
            coerce_text(data.get("state")),
            coerce_text(data.get("error")),
            coerce_text(data.get("message")),
            coerce_text(payload.get("type")),
            coerce_text(payload.get("step")),
            coerce_text(payload.get("state")),
            coerce_text(continue_url),
        ]).lower()
        return any(marker in markers for marker in [
            "phone_verification",
            "phone-verification",
            "phone_otp",
            "phone-otp",
            "phone otp",
            "select-channel",
            "select_channel",
            "add-phone",
            "mfa",
            "sms",
            "phone_number",
            "phone number",
            "mobile",
        ])

    @staticmethod
    def needs_phone_channel_selection(data: dict[str, Any], continue_url: str = "") -> bool:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        markers = " ".join([
            coerce_text(page.get("type")),
            coerce_text(data.get("page_type")),
            coerce_text(data.get("step")),
            coerce_text(data.get("state")),
            coerce_text(continue_url),
        ]).lower()
        return any(marker in markers for marker in [
            "phone_otp_select_channel",
            "phone-otp/select-channel",
            "select-channel",
            "select_channel",
        ])

    @staticmethod
    def needs_add_phone(data: dict[str, Any], continue_url: str = "") -> bool:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        markers = " ".join([
            coerce_text(page.get("type")),
            coerce_text(data.get("page_type")),
            coerce_text(data.get("step")),
            coerce_text(data.get("state")),
            coerce_text(continue_url),
        ]).lower()
        return "add-phone" in markers or "add_phone" in markers

    @staticmethod
    def extract_email_verification_mode(data: dict[str, Any]) -> str:
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        payload = page.get("payload") if isinstance(page.get("payload"), dict) else {}
        return coerce_text(payload.get("email_verification_mode"))

    @staticmethod
    def needs_modern_otp(page_type: str, continue_url: str) -> bool:
        page = page_type.lower()
        url = continue_url.lower()
        return page == "email_otp_verification" or "/email-verification" in url or not continue_url

    @staticmethod
    def normalize_auth_url(value: str) -> str:
        if not value:
            return ""
        return urllib.parse.urljoin("https://auth.openai.com", value)

    @staticmethod
    def extract_query_param(url: str, name: str) -> str:
        try:
            return urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get(name, [""])[0]
        except Exception:
            return ""


def generate_openai_sentinel_token(device_id: str, flow: str, proxy_url: str = "") -> str:
    node_bin = LOGIN_NODE_BIN
    if os.path.sep not in node_bin and (os.path.altsep is None or os.path.altsep not in node_bin):
        node_bin = shutil.which(node_bin) or node_bin
    if not OPENAI_SENTINEL_HELPER.exists():
        return ""
    try:
        env = os.environ.copy()
        if proxy_url:
            env["HTTPS_PROXY"] = proxy_url
            env["HTTP_PROXY"] = proxy_url
            env["ALL_PROXY"] = proxy_url
        completed = subprocess.run(
            [node_bin, str(OPENAI_SENTINEL_HELPER)],
            input=json.dumps({"deviceId": device_id, "flow": flow}, ensure_ascii=False),
            text=True,
            capture_output=True,
            timeout=75,
            check=False,
            env=env,
        )
    except Exception:
        return ""
    if completed.returncode != 0:
        return ""
    try:
        data = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError:
        return ""
    return coerce_text(data.get("token"))


def run_chatgpt_login_with_protocol(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    return ChatGPTProtocolLogin(job_id, payload).login()


def cpa_direct_oauth_start(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().direct_oauth_start(payload)


def cpa_direct_oauth_callback(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().direct_oauth_callback(payload)


CPA_CLIENT: CpaClient | None = None
REFRESH_LIFECYCLE_SERVICE: RefreshLifecycleService | None = None
CPA_HTTP_HANDLERS: CpaHttpHandlers | None = None
HTTP_HANDLERS: HttpHandlers | None = None


def refresh_lifecycle_service() -> RefreshLifecycleService:
    global REFRESH_LIFECYCLE_SERVICE
    service = REFRESH_LIFECYCLE_SERVICE
    if service is None:
        service = RefreshLifecycleService(
            coerce_text=coerce_text,
            first_text=first_text,
            refresh_openai_with_rt=refresh_openai_with_rt,
            refresh_openai_with_session_token=refresh_openai_with_session_token,
            probe_openai_access_token=probe_openai_access_token,
            access_token_expires_at=access_token_expires_at,
            session_to_cpa_auth=session_to_cpa_auth,
        )
        REFRESH_LIFECYCLE_SERVICE = service
    return service


def cpa_http_handlers() -> CpaHttpHandlers:
    global CPA_HTTP_HANDLERS
    handlers = CPA_HTTP_HANDLERS
    if handlers is None:
        handlers = CpaHttpHandlers(
            get_cpa_login_job=get_cpa_login_job,
            get_local_oauth_flow=get_local_oauth_flow,
            scan_cpa_401=scan_cpa_401,
            repair_cpa_401=repair_cpa_401,
            delete_cpa_items=delete_cpa_items,
            replace_cpa_auth_file=replace_cpa_auth_file,
            refresh_lifecycle=refresh_lifecycle,
            refresh_cpa_lifecycle=refresh_cpa_lifecycle,
            set_login_manual_email_code=set_login_manual_email_code,
            set_login_manual_phone_code=set_login_manual_phone_code,
            cancel_login_job=cancel_login_job,
            start_cpa_login_job=start_cpa_login_job,
            classify_login_exception=classify_login_exception,
            cpa_direct_oauth_start=cpa_direct_oauth_start,
            cpa_direct_oauth_callback=cpa_direct_oauth_callback,
        )
        CPA_HTTP_HANDLERS = handlers
    return handlers


def http_handlers() -> HttpHandlers:
    global HTTP_HANDLERS
    handlers = HTTP_HANDLERS
    if handlers is None:
        handlers = HttpHandlers(
            app_version=APP_VERSION,
            public_app_title=PUBLIC_APP_TITLE,
            static_dir=STATIC_DIR,
            cpa_http_handlers=cpa_http_handlers(),
            check_account_subscriptions=check_account_subscriptions,
            workspace_mail_code_response=workspace_mail_code_response,
            get_client_mail_fetch_job=get_client_mail_fetch_job,
            send_workspace_messages_json=send_workspace_messages_json,
            dashboard_stats_response=dashboard_stats_response,
            load_workspace_accounts=load_workspace_accounts,
            load_workspace_temp_addresses=load_workspace_temp_addresses,
            load_workspace_generic_accounts=load_workspace_generic_accounts,
            load_refresh_results_for_workspace=load_refresh_results_for_workspace,
            fetch_client_mail=fetch_client_mail,
            start_client_mail_fetch_job=start_client_mail_fetch_job,
            delete_workspace_mail_messages=delete_workspace_mail_messages,
            check_proxy_egress=check_proxy_egress,
            classify_login_exception=classify_login_exception,
            sync_temp_jwts_from_worker=sync_temp_jwts_from_worker,
            import_pickup_accounts=import_pickup_accounts,
            import_temp_addresses=import_temp_addresses,
            import_generic_accounts=import_generic_accounts,
            delete_workspace_mail_credentials=delete_workspace_mail_credentials,
            poll_phone_code=poll_phone_code,
            phone_provider_balance=phone_provider_balance,
            phone_provider_active_activations=phone_provider_active_activations,
            phone_provider_activation_action=phone_provider_activation_action,
            public_config_payload=public_config_payload,
            healthz_payload=healthz_payload,
            push_items_to_pool=push_items_to_pool,
            provision_mailbox_address=provision_mailbox_address,
            cf_fleet_action=cf_fleet_action,
            probe_account_tokens=probe_account_tokens,
        )
        HTTP_HANDLERS = handlers
    return handlers


def cpa_client() -> CpaClient:
    global CPA_CLIENT
    client = CPA_CLIENT
    if client is None:
        lifecycle_service = refresh_lifecycle_service()
        client = CpaClient(
            coerce_text=coerce_text,
            first_text=first_text,
            http_request_json=http_request_json,
            normalize_cpa_base_url=normalize_cpa_base_url,
            validate_cpa_base_url=validate_cpa_base_url,
            cpa_status_message=cpa_status_message,
            lifecycle_status_label=lifecycle_service.status_label,
            refresh_lifecycle_item=lifecycle_service.refresh_item,
            lifecycle_summary=lifecycle_service.summary,
            run_chatgpt_login_with_protocol=run_chatgpt_login_with_protocol,
            session_to_cpa_auth=session_to_cpa_auth,
            probe_user_agent=CPA_PROBE_USER_AGENT,
        )
        CPA_CLIENT = client
    return client


def scan_cpa_401(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().scan_401(payload)


def repair_cpa_401(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().repair_401(payload)


def delete_cpa_items(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().delete_items(payload)


def replace_cpa_auth_file(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().replace_auth_file(payload)


def normal_plan_type(value: str) -> str:
    raw = coerce_text(value).lower()
    if not raw:
        return ""
    if "enterprise" in raw:
        return "enterprise"
    if "business" in raw:
        return "business"
    if "team" in raw:
        return "team"
    if "pro" in raw and "plus" not in raw:
        return "pro"
    if "plus" in raw:
        return "plus"
    if "go" in raw and len(raw) <= 12:
        return "go"
    if "free" in raw:
        return "free"
    return raw[:40]


def access_token_email(token: str) -> str:
    payload = jwt_payload(token)
    profile = payload.get("https://api.openai.com/profile")
    if isinstance(profile, dict):
        return coerce_text(profile.get("email")).lower()
    return coerce_text(payload.get("email")).lower()


def access_token_plan_type(token: str) -> str:
    payload = jwt_payload(token)
    auth = payload.get("https://api.openai.com/auth")
    if isinstance(auth, dict):
        return normal_plan_type(auth.get("chatgpt_plan_type"))
    return ""


def access_token_expires_at(token: str) -> str:
    payload = jwt_payload(token)
    exp = payload.get("exp")
    if isinstance(exp, (int, float)):
        return datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds")
    return ""


def openai_error_fields(data: dict[str, Any], raw: str) -> dict[str, Any]:
    err_obj = data.get("error") if isinstance(data, dict) else {}
    if not isinstance(err_obj, dict):
        err_obj = {}
    return {
        "code": first_text(err_obj.get("code"), data.get("code") if isinstance(data, dict) else ""),
        "type": first_text(err_obj.get("type"), data.get("type") if isinstance(data, dict) else ""),
        "message": first_text(err_obj.get("message"), data.get("message") if isinstance(data, dict) else "", raw),
        "plan_type": normal_plan_type(first_text(err_obj.get("plan_type"), data.get("plan_type") if isinstance(data, dict) else "")),
        "resets_at": err_obj.get("resets_at"),
        "resets_in_seconds": err_obj.get("resets_in_seconds"),
    }


def usage_limit_message(fields: dict[str, Any]) -> str:
    plan = fields.get("plan_type") or "unknown"
    parts = [f"OpenAI 已接受凭证，但账号额度已用完（{plan}）"]
    resets_at = fields.get("resets_at")
    try:
        reset_seconds = int(resets_at)
    except (TypeError, ValueError):
        reset_seconds = 0
    if reset_seconds > 0:
        reset_time = datetime.fromtimestamp(reset_seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        parts.append(f"重置时间：{reset_time}")
    resets_in = fields.get("resets_in_seconds")
    try:
        wait_seconds = int(resets_in)
    except (TypeError, ValueError):
        wait_seconds = 0
    if wait_seconds > 0:
        hours = wait_seconds // 3600
        minutes = (wait_seconds % 3600) // 60
        if hours:
            parts.append(f"约 {hours} 小时 {minutes} 分钟后重置")
        else:
            parts.append(f"约 {minutes} 分钟后重置")
    return "；".join(parts)


def refresh_openai_with_rt(refresh_token: str, proxy_url: str = "") -> tuple[int, dict[str, Any], str]:
    return http_request_form_json(
        OPENAI_OAUTH_TOKEN_URL,
        form_data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": OPENAI_CODEX_CLIENT_ID,
            "scope": OPENAI_OAUTH_REFRESH_SCOPE,
        },
        headers={"Accept": "application/json"},
        timeout=45,
        proxy_url=proxy_url,
    )


_ZERO_PRICE_KEYS = {
    "amount_due",
    "amount_total",
    "checkout_price",
    "display_price",
    "discounted_price",
    "due",
    "final_amount",
    "final_price",
    "formatted_price",
    "payable_amount",
    "price",
    "price_after_discount",
    "price_label",
    "total",
    "total_amount",
}
_ZERO_PRICE_TEXT = re.compile(
    r"(?:[$\u20ac\u00a3\u00a5\u20b1\u20b9\u20a9]\s*0(?:[.,]0+)?|"
    r"0(?:[.,]0+)?\s*(?:usd|eur|gbp|jpy|cny|rmb|php|inr|krw|aud|cad|"
    r"\u5143|\u5186)|\bfree\b|no\s+charge|\u514d\u8d39)",
    re.IGNORECASE,
)


def _decimal_value(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _zero_price_offer(payload: Any) -> str:
    queue: list[tuple[str, Any]] = [("", payload)]
    while queue:
        path, value = queue.pop(0)
        if isinstance(value, dict):
            for key, nested in value.items():
                child_path = f"{path}.{key}" if path else str(key)
                normalized_key = re.sub(r"(?<!^)(?=[A-Z])", "_", str(key)).lower()
                parent_parts = set(re.split(r"[.\[\]_]+", path.lower()))
                excluded_price = bool(
                    parent_parts
                    & {"credit", "discount", "discounts", "saving", "savings"}
                )
                if (
                    normalized_key in _ZERO_PRICE_KEYS
                    and not excluded_price
                    and not isinstance(nested, bool)
                ):
                    try:
                        if Decimal(str(nested).strip()) == 0:
                            return child_path
                    except (InvalidOperation, TypeError, ValueError):
                        if isinstance(nested, str) and _ZERO_PRICE_TEXT.search(nested):
                            return child_path
                if (
                    isinstance(nested, str)
                    and any(
                        marker in normalized_key
                        for marker in ("display_price", "formatted_price", "price_label")
                    )
                    and _ZERO_PRICE_TEXT.search(nested)
                ):
                    return child_path
                if isinstance(nested, (dict, list)):
                    queue.append((child_path, nested))
        elif isinstance(value, list):
            for index, nested in enumerate(value):
                if isinstance(nested, (dict, list)):
                    queue.append((f"{path}[{index}]", nested))
    return ""


def _discount_percentage(payload: Any) -> Decimal | None:
    queue: list[Any] = [payload]
    while queue:
        value = queue.pop(0)
        if isinstance(value, dict):
            for key, nested in value.items():
                normalized_key = re.sub(r"(?<!^)(?=[A-Z])", "_", str(key)).lower()
                if normalized_key in {"percentage", "percent", "discount_percentage"}:
                    parsed = _decimal_value(nested)
                    if parsed is not None:
                        return parsed
                if isinstance(nested, (dict, list)):
                    queue.append(nested)
        elif isinstance(value, list):
            queue.extend(nested for nested in value if isinstance(nested, (dict, list)))
    return None


def _jwt_chatgpt_account_id(access_token: str) -> str:
    claims = jwt_payload(access_token)
    if not isinstance(claims, dict):
        return ""
    direct = claims.get("https://api.openai.com/auth.chatgpt_account_id")
    if direct:
        return coerce_text(direct)
    auth = claims.get("https://api.openai.com/auth")
    if isinstance(auth, dict):
        return first_text(auth.get("chatgpt_account_id"), auth.get("account_id"))
    return ""


def _chatgpt_app_headers(
    access_token: str,
    *,
    user_agent: str,
    route: str,
    target_route: str = "",
    account_id: str = "",
    identity: str = "",
) -> dict[str, str]:
    seed = (identity or access_token[:24] or "gam").strip().lower()
    device_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"gam-account-check:{seed}"))
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "Origin": "https://chatgpt.com",
        "Referer": "https://chatgpt.com/",
        "User-Agent": user_agent or DEFAULT_HTTP_HEADERS["User-Agent"],
        "oai-device-id": device_id,
        "oai-language": "en-US",
        "x-openai-target-path": route,
        "x-openai-target-route": target_route or route,
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    }
    if account_id:
        headers["Chatgpt-Account-Id"] = account_id
    return headers


def parse_chatgpt_accounts_check(payload: Any, account_id: str = "") -> dict[str, Any]:
    accounts = payload.get("accounts") if isinstance(payload, dict) else None
    if not isinstance(accounts, dict):
        return {"ok": False, "error": "accounts_check_missing_accounts"}
    selected_id = ""
    selected = None
    if account_id and isinstance(accounts.get(account_id), dict):
        selected_id, selected = account_id, accounts.get(account_id)
    elif isinstance(accounts.get("default"), dict):
        selected_id, selected = "default", accounts.get("default")
    else:
        for key, value in accounts.items():
            if key != "default" and isinstance(value, dict):
                selected_id, selected = str(key), value
                break
    if not isinstance(selected, dict):
        return {"ok": False, "error": "accounts_check_no_entry"}

    account = selected.get("account") if isinstance(selected.get("account"), dict) else {}
    entitlement = selected.get("entitlement") if isinstance(selected.get("entitlement"), dict) else {}
    campaigns = selected.get("eligible_promo_campaigns")
    campaigns = campaigns if isinstance(campaigns, dict) else {}
    plus_campaign = campaigns.get("plus")
    if isinstance(plus_campaign, list):
        plus_campaign = plus_campaign[0] if plus_campaign else None
    if not isinstance(plus_campaign, dict):
        plus_campaign = None
    metadata = plus_campaign.get("metadata") if plus_campaign else {}
    metadata = metadata if isinstance(metadata, dict) else {}
    discount = metadata.get("discount") if isinstance(metadata.get("discount"), dict) else {}
    duration = metadata.get("duration") if isinstance(metadata.get("duration"), dict) else {}

    plan_type = coerce_text(account.get("plan_type") or account.get("planType"))
    subscription_plan = coerce_text(entitlement.get("subscription_plan"))
    plan_lower = plan_type.lower()
    subscription_lower = subscription_plan.lower()
    is_free = plan_lower in {"free", "free_plan", "chatgptfreeplan"} or subscription_lower == "chatgptfreeplan"
    offers = selected.get("eligible_offers") if isinstance(selected.get("eligible_offers"), dict) else {}
    offer_rows = offers.get("offers") if isinstance(offers.get("offers"), list) else []
    offer_ids = [str(row.get("id")) for row in offer_rows if isinstance(row, dict) and row.get("id")]

    discount_percentage = discount.get("percentage") if plus_campaign else None
    discount_value = _decimal_value(discount_percentage)
    explicit_zero_path = _zero_price_offer(plus_campaign) if plus_campaign else ""
    zero_price = bool(
        is_free
        and plus_campaign
        and (explicit_zero_path or (discount_value is not None and discount_value >= 100))
    )
    has_campaign = bool(is_free and plus_campaign)

    return {
        "ok": True,
        "account_id": selected_id,
        "current_plan_type": plan_type,
        "subscription_plan": subscription_plan,
        "has_active_subscription": bool(entitlement.get("has_active_subscription")),
        "is_active_subscription_gratis": bool(entitlement.get("is_active_subscription_gratis")),
        "expires_at": entitlement.get("expires_at"),
        "plus_trial_eligible": bool(has_campaign and zero_price),
        "plus_trial_has_campaign": has_campaign,
        "plus_trial_zero_price": bool(zero_price),
        "plus_trial_zero_path": explicit_zero_path,
        "plus_trial_campaign_id": plus_campaign.get("id") if plus_campaign else None,
        "plus_trial_title": metadata.get("title") if plus_campaign else None,
        "plus_trial_discount_percentage": discount_percentage,
        "plus_trial_duration_num_periods": duration.get("num_periods") if plus_campaign else None,
        "plus_trial_duration_period": duration.get("period") if plus_campaign else None,
        "eligible_offer_ids": offer_ids,
    }


def extract_account_entitlements(data: dict[str, Any], preferred_account_id: str = "") -> dict[str, Any]:
    accounts = data.get("accounts") if isinstance(data, dict) else {}
    account_items: list[dict[str, Any]] = []
    if isinstance(accounts, dict):
        account_items = [item for item in accounts.values() if isinstance(item, dict)]
    elif isinstance(accounts, list):
        account_items = [item for item in accounts if isinstance(item, dict)]

    plan = ""
    has_active_subscription = False
    is_gratis = False
    subscription_plan = ""
    billing_period = ""
    billing_currency = ""
    active_start = ""
    expires_at = ""
    renews_at = ""
    will_renew: bool | None = None
    cancel_at_period_end: bool | None = None
    is_delinquent = False
    has_had_subscription = False
    account_id = ""
    structure = ""
    feature_set: set[str] = set()
    workspaces: list[dict[str, Any]] = []

    for item in account_items:
        account = item.get("account") if isinstance(item.get("account"), dict) else item
        entitlement = item.get("entitlement") if isinstance(item.get("entitlement"), dict) else {}
        last_sub = item.get("last_active_subscription") if isinstance(item.get("last_active_subscription"), dict) else {}

        item_active = False
        if isinstance(account, dict):
            account_id = first_text(account_id, account.get("account_id"), account.get("id"))
            structure = first_text(structure, account.get("structure"))
            plan = first_text(plan, normal_plan_type(account.get("plan_type")), normal_plan_type(account.get("planType")))
            acc_features = account.get("features")
            if isinstance(acc_features, list):
                for feat in acc_features:
                    if isinstance(feat, str) and feat.strip():
                        feature_set.add(feat.strip())
            if account.get("has_had_subscription"):
                has_had_subscription = True

        if isinstance(entitlement, dict):
            item_active = bool(entitlement.get("has_active_subscription"))
            has_active_subscription = has_active_subscription or item_active
            if entitlement.get("is_active_subscription_gratis"):
                is_gratis = True
            subscription_plan = first_text(
                subscription_plan,
                normal_plan_type(entitlement.get("subscription_plan")),
                normal_plan_type(entitlement.get("plan_type")),
            )
            plan = first_text(plan, subscription_plan)
            billing_period = first_text(billing_period, entitlement.get("billing_period"))
            billing_currency = first_text(billing_currency, entitlement.get("billing_currency"))
            active_start = first_text(active_start, entitlement.get("active_start"))
            expires_at = first_text(expires_at, entitlement.get("expires_at"))
            renews_at = first_text(renews_at, entitlement.get("renews_at"))
            if will_renew is None and isinstance(entitlement.get("will_renew"), bool):
                will_renew = entitlement.get("will_renew")
            if cancel_at_period_end is None and isinstance(entitlement.get("cancel_at_period_end"), bool):
                cancel_at_period_end = entitlement.get("cancel_at_period_end")
            if entitlement.get("is_delinquent"):
                is_delinquent = True
            if entitlement.get("has_had_subscription") or entitlement.get("has_previous_subscription"):
                has_had_subscription = True

        if last_sub and (last_sub.get("subscription_id") or last_sub.get("will_renew") is not None or last_sub.get("purchase_origin_platform")):
            has_had_subscription = True

        item_features = item.get("features")
        if isinstance(item_features, list):
            for feat in item_features:
                if isinstance(feat, str) and feat.strip():
                    feature_set.add(feat.strip())

        ws_plan = first_text(
            normal_plan_type(entitlement.get("subscription_plan") if isinstance(entitlement, dict) else ""),
            normal_plan_type(account.get("plan_type") if isinstance(account, dict) else ""),
            "free",
        )
        ws_id = first_text(account.get("account_id") if isinstance(account, dict) else "", account.get("id") if isinstance(account, dict) else "")
        if ws_id or ws_plan:
            workspaces.append({
                "id": ws_id,
                "name": first_text(account.get("name") if isinstance(account, dict) else "", account.get("structure") if isinstance(account, dict) else ""),
                "structure": coerce_text(account.get("structure") if isinstance(account, dict) else ""),
                "plan_type": ws_plan,
                "has_active_subscription": item_active,
            })

    if has_active_subscription and plan in {"", "free"}:
        plan = "plus"
    if not plan:
        plan = "unknown"

    priority_keywords = ("codex", "sora", "deep_research", "o3", "o4", "gpt_5", "gpt5", "voice", "canvas", "memory", "agent", "search", "image", "operator")
    sorted_features = sorted(
        feature_set,
        key=lambda f: (0 if any(k in f.lower() for k in priority_keywords) else 1, f.lower()),
    )[:16]

    accounts_check_parsed = parse_chatgpt_accounts_check(data, account_id=preferred_account_id or account_id)

    return {
        "status": plan if (has_active_subscription and plan != "free") else plan,
        "plan_type": plan,
        "subscription_plan": subscription_plan or plan,
        "has_active_subscription": has_active_subscription,
        "is_gratis": is_gratis or bool(accounts_check_parsed.get("is_active_subscription_gratis")),
        "has_had_subscription": has_had_subscription or has_active_subscription,
        "billing_period": billing_period,
        "billing_currency": billing_currency,
        "active_start": active_start,
        "expires_at": expires_at,
        "renews_at": renews_at,
        "will_renew": will_renew,
        "cancel_at_period_end": cancel_at_period_end,
        "is_delinquent": is_delinquent,
        "account_id": account_id,
        "structure": structure,
        "workspace_count": len(workspaces),
        "workspaces": workspaces,
        "features": sorted_features,
        "accounts_check_parsed": accounts_check_parsed,
    }


def account_check_status_from_payload(data: dict[str, Any], preferred_account_id: str = "") -> dict[str, Any]:
    entitlements = extract_account_entitlements(data, preferred_account_id=preferred_account_id)
    return {
        "status": "plus" if entitlements["plan_type"] == "plus" and entitlements["has_active_subscription"] else entitlements["plan_type"],
        "plan_type": entitlements["plan_type"],
        "has_active_subscription": entitlements["has_active_subscription"],
        "account_id": entitlements["account_id"],
        "entitlements": entitlements,
    }


def parse_chatgpt_coupon_check(coupon: str, status_code: int, payload: Any) -> dict[str, Any]:
    doc = payload if isinstance(payload, dict) else {}
    state = coerce_text(doc.get("state")).lower()
    is_eligible_flag = doc.get("is_eligible") is True
    redemption = doc.get("redemption") if isinstance(doc.get("redemption"), dict) else {}
    redeemed = redemption.get("redeemed_by_user") is True or redemption.get("redeemed") is True
    if not state and status_code == 200:
        state = "eligible" if is_eligible_flag else "not_eligible"
    if not state:
        state = f"http_{status_code}" if status_code else "error"
    if redeemed and state != "eligible":
        state = "redeemed"

    zero_price_path = _zero_price_offer(doc) if status_code == 200 else ""
    discount_val = _discount_percentage(doc) if status_code == 200 else None
    discount_pct = float(discount_val) if discount_val is not None else None
    ineligible = state in {"ineligible", "not_eligible", "redeemed", "expired"} or redeemed

    kind = "unknown"
    detail = f"HTTP {status_code or 0}"
    evidence = f"promo_campaign:{status_code}:{state}"
    is_eligible = False

    if status_code == 200 and zero_price_path and not ineligible:
        kind = "zero_price"
        is_eligible = True
        detail = f"命中 0 元试用优惠（{coupon}）"
        evidence = f"{evidence}:zero:{zero_price_path}"
    elif status_code == 200 and (state == "eligible" or is_eligible_flag) and not redeemed:
        is_eligible = True
        if discount_val is not None and discount_val >= 100:
            kind = "zero_price"
            detail = f"命中 100% 折扣（{coupon}，按 0 元试用）"
            evidence = f"{evidence}:zero_discount"
        elif discount_val is not None and discount_val > 0:
            kind = "discount"
            detail = f"命中折扣优惠（{coupon}，{int(discount_val) if discount_val == int(discount_val) else discount_pct}% OFF）"
            evidence = f"{evidence}:discount"
        else:
            kind = "eligible_unconfirmed"
            detail = f"命中活动（{coupon}），未返回应付金额明细"
            evidence = f"{evidence}:eligible"
    elif status_code == 200 and ineligible:
        kind = "ineligible"
        detail = f"无资格 / 已兑换（{state}）"
    elif status_code:
        detail = f"接口受限（HTTP {status_code}）"

    return {
        "coupon": coupon,
        "status_code": status_code,
        "state": state,
        "is_eligible": is_eligible,
        "redeemed": redeemed,
        "kind": kind,
        "discount_percentage": discount_pct,
        "evidence": evidence,
        "detail": detail,
    }


def _format_duration_hint(num_periods: Any, period: Any) -> str:
    if not num_periods or not period:
        return ""
    unit_map = {"month": "个月", "months": "个月", "day": "天", "days": "天", "week": "周", "year": "年"}
    unit = unit_map.get(str(period).strip().lower(), str(period).strip())
    return f"{num_periods}{unit}"


def evaluate_plus_promo_eligibility(
    account_state: dict[str, Any],
    *,
    coupon_checks: list[dict[str, Any]] | None = None,
    accounts_check_http_status: int = 200,
) -> dict[str, Any]:
    ent = account_state.get("entitlements") if isinstance(account_state.get("entitlements"), dict) else account_state
    plan = coerce_text(ent.get("plan_type") or account_state.get("plan_type")).lower()
    has_active = bool(ent.get("has_active_subscription") or account_state.get("has_active_subscription"))
    parsed = ent.get("accounts_check_parsed") if isinstance(ent.get("accounts_check_parsed"), dict) else {}
    coupons = list(coupon_checks or [])

    if has_active and plan in {"plus", "pro", "team", "business", "enterprise", "go"}:
        return {
            "promo_status": "already_subscribed",
            "promo_label": "已是付费套餐",
            "promo_evidence": f"accounts_check:plan:{plan}",
            "promo_offers": [],
            "promo_campaign_id": "",
            "promo_discount_percentage": None,
            "promo_duration": "",
            "promo_summary": f"当前已订阅 {plan.upper()}",
            "coupon_checks": coupons,
        }

    campaign_id = coerce_text(parsed.get("plus_trial_campaign_id"))
    title = coerce_text(parsed.get("plus_trial_title"))
    duration = _format_duration_hint(parsed.get("plus_trial_duration_num_periods"), parsed.get("plus_trial_duration_period"))
    disc_val = _decimal_value(parsed.get("plus_trial_discount_percentage"))
    disc_pct = float(disc_val) if disc_val is not None else None

    if parsed.get("ok") and parsed.get("plus_trial_zero_price"):
        dur_hint = f"（{duration}）" if duration else ""
        return {
            "promo_status": "free_trial_eligible",
            "promo_label": f"Plus 0元试用可用{dur_hint}",
            "promo_evidence": "accounts_check:200:zero_price",
            "promo_offers": [{"title": title or campaign_id or "Plus 0元试用", "kind": "free_trial", "campaign_id": campaign_id}],
            "promo_campaign_id": campaign_id,
            "promo_discount_percentage": disc_pct,
            "promo_duration": duration,
            "promo_summary": f"accounts/check 实测 0 元资格：{title or campaign_id or 'Plus'}",
            "coupon_checks": coupons,
        }

    if parsed.get("ok") and parsed.get("plus_trial_has_campaign"):
        if disc_val is not None and disc_val < 100:
            pct_str = str(int(disc_val)) if disc_val == int(disc_val) else str(disc_pct)
            return {
                "promo_status": "discount_eligible",
                "promo_label": f"Plus折扣可用（{pct_str}% OFF）",
                "promo_evidence": "accounts_check:200:discount",
                "promo_offers": [{"title": title or campaign_id or f"Plus {pct_str}% OFF", "kind": "discount", "campaign_id": campaign_id, "discount_percent": disc_pct}],
                "promo_campaign_id": campaign_id,
                "promo_discount_percentage": disc_pct,
                "promo_duration": duration,
                "promo_summary": f"accounts/check 实测折扣（非 0 元）：{pct_str}% OFF",
                "coupon_checks": coupons,
            }
        return {
            "promo_status": "price_unconfirmed",
            "promo_label": "Plus活动待确认价格",
            "promo_evidence": "accounts_check:200:price_unconfirmed",
            "promo_offers": [{"title": title or campaign_id or "Plus Campaign", "kind": "promo", "campaign_id": campaign_id}],
            "promo_campaign_id": campaign_id,
            "promo_discount_percentage": disc_pct,
            "promo_duration": duration,
            "promo_summary": "命中 Plus 活动但未确认应付金额为 0",
            "coupon_checks": coupons,
        }

    plus_coupon = next((c for c in coupons if "plus" in coerce_text(c.get("coupon")).lower()), None)
    team_coupon = next((c for c in coupons if "team" in coerce_text(c.get("coupon")).lower()), None)

    if plus_coupon and plus_coupon.get("kind") == "zero_price":
        return {
            "promo_status": "free_trial_eligible",
            "promo_label": "Plus 0元试用可用",
            "promo_evidence": plus_coupon.get("evidence") or "promo_campaign:200:zero_price",
            "promo_offers": [{"title": plus_coupon["detail"], "kind": "free_trial", "campaign_id": plus_coupon["coupon"]}],
            "promo_campaign_id": plus_coupon["coupon"],
            "promo_discount_percentage": plus_coupon.get("discount_percentage"),
            "promo_duration": "",
            "promo_summary": plus_coupon["detail"],
            "coupon_checks": coupons,
        }
    if plus_coupon and plus_coupon.get("kind") == "discount":
        pct = plus_coupon.get("discount_percentage")
        pct_str = str(int(pct)) if pct is not None and pct == int(pct) else str(pct or "")
        return {
            "promo_status": "discount_eligible",
            "promo_label": f"Plus折扣可用（{pct_str}% OFF）" if pct_str else "Plus折扣可用",
            "promo_evidence": plus_coupon.get("evidence") or "promo_campaign:200:discount",
            "promo_offers": [{"title": plus_coupon["detail"], "kind": "discount", "campaign_id": plus_coupon["coupon"], "discount_percent": pct}],
            "promo_campaign_id": plus_coupon["coupon"],
            "promo_discount_percentage": pct,
            "promo_duration": "",
            "promo_summary": plus_coupon["detail"],
            "coupon_checks": coupons,
        }
    if plus_coupon and plus_coupon.get("kind") == "eligible_unconfirmed":
        return {
            "promo_status": "price_unconfirmed",
            "promo_label": "Plus活动待确认价格",
            "promo_evidence": plus_coupon.get("evidence") or "promo_campaign:200:eligible",
            "promo_offers": [{"title": plus_coupon["detail"], "kind": "promo", "campaign_id": plus_coupon["coupon"]}],
            "promo_campaign_id": plus_coupon["coupon"],
            "promo_discount_percentage": None,
            "promo_duration": "",
            "promo_summary": plus_coupon["detail"],
            "coupon_checks": coupons,
        }

    if team_coupon and team_coupon.get("is_eligible"):
        return {
            "promo_status": "team_trial_eligible",
            "promo_label": "Team 0元试用可用",
            "promo_evidence": team_coupon.get("evidence") or "promo_campaign:200:team_eligible",
            "promo_offers": [{"title": team_coupon["detail"], "kind": "free_trial", "campaign_id": team_coupon["coupon"]}],
            "promo_campaign_id": team_coupon["coupon"],
            "promo_discount_percentage": team_coupon.get("discount_percentage"),
            "promo_duration": "",
            "promo_summary": f"Plus 无活动；{team_coupon['detail']}",
            "coupon_checks": coupons,
        }

    any_200 = accounts_check_http_status == 200 or any(c.get("status_code") == 200 for c in coupons)
    if (parsed.get("ok") and not parsed.get("plus_trial_has_campaign")) or any(c.get("kind") == "ineligible" for c in coupons):
        statuses_note = ", ".join(f"{c['coupon']}:{c['state']}" for c in coupons) if coupons else "accounts/check 无活动"
        return {
            "promo_status": "not_eligible",
            "promo_label": "无可用活动",
            "promo_evidence": "accounts_check:200:no_plus_campaign" if parsed.get("ok") else (plus_coupon or {}).get("evidence", "promo_campaign:200:ineligible"),
            "promo_offers": [],
            "promo_campaign_id": "",
            "promo_discount_percentage": None,
            "promo_duration": "",
            "promo_summary": f"实测无可用促销资格（{statuses_note}）",
            "coupon_checks": coupons,
        }

    http_codes = [c.get("status_code") for c in coupons if c.get("status_code")] or ([accounts_check_http_status] if accounts_check_http_status else [])
    return {
        "promo_status": "unavailable",
        "promo_label": "接口受限",
        "promo_evidence": f"http:{http_codes[0]}" if http_codes else "unavailable",
        "promo_offers": [],
        "promo_campaign_id": "",
        "promo_discount_percentage": None,
        "promo_duration": "",
        "promo_summary": f"促销接口未返回 200（{http_codes or '网络失败'}；若遇 Cloudflare 403 可选装 curl_cffi 或更换代理）" if not any_200 else "促销接口未返回明确结果",
        "coupon_checks": coupons,
    }


_ORIGINAL_HTTP_GET_JSON_STATUS = http_get_json_status


def _safe_chatgpt_probe_get(
    url: str,
    *,
    access_token: str,
    proxy_url: str,
    user_agent: str,
    route: str = "",
    target_route: str = "",
    account_id: str = "",
    identity: str = "",
    timeout: int = 20,
) -> tuple[int, Any, str]:
    parsed_url = urllib.parse.urlparse(url)
    effective_route = route or parsed_url.path or "/"
    headers = _chatgpt_app_headers(
        access_token,
        user_agent=user_agent,
        route=effective_route,
        target_route=target_route or effective_route,
        account_id=account_id,
        identity=identity,
    )
    if http_get_json_status is _ORIGINAL_HTTP_GET_JSON_STATUS:
        try:
            from curl_cffi import requests as cffi_requests  # type: ignore

            proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
            resp = cffi_requests.get(
                url,
                headers=headers,
                proxies=proxies,
                impersonate="chrome",
                timeout=timeout,
            )
            raw_text = resp.text or ""
            try:
                data = resp.json() if raw_text else {}
            except Exception:
                data = {}
            return int(resp.status_code), data, raw_text
        except ImportError:
            pass
        except Exception:
            pass
    try:
        return http_get_json_status(
            url,
            headers=headers,
            timeout=timeout,
            proxy_url=proxy_url,
        )
    except Exception as exc:
        return 0, {}, str(exc)


def openai_account_check_with_access_token(
    access_token: str,
    *,
    proxy_url: str,
    user_agent: str,
    check_promo: bool = True,
    email_hint: str = "",
) -> dict[str, Any]:
    token_payload = jwt_payload(access_token)
    token_email = access_token_email(access_token)
    token_phone = first_text(token_payload.get("phone_number"), token_payload.get("phone"))
    jwt_aid = _jwt_chatgpt_account_id(access_token)
    status, data, raw = _safe_chatgpt_probe_get(
        CHATGPT_CHECK_URL,
        access_token=access_token,
        proxy_url=proxy_url,
        user_agent=user_agent,
        route=CHATGPT_CHECK_ROUTE,
        target_route="/backend-api/accounts/check/{version}",
        account_id=jwt_aid,
        identity=email_hint or token_email,
        timeout=35,
    )
    result = {
        "http_status": status,
        "status": "unknown",
        "status_label": "未知",
        "plan_type": "",
        "has_active_subscription": False,
        "is_gratis": False,
        "email": token_email,
        "phone": token_phone,
        "account_id": jwt_aid,
        "entitlements": {},
        "features": [],
        "workspace_count": 0,
        "workspaces": [],
        "expires_at": "",
        "billing_period": "",
        "will_renew": None,
        "promo_status": "unchecked",
        "promo_label": "",
        "promo_evidence": "",
        "promo_offers": [],
        "promo_campaign_id": "",
        "promo_discount_percentage": None,
        "promo_duration": "",
        "promo_summary": "",
        "coupon_checks": [],
        "message": f"HTTP {status}",
        "status_source": "online_check",
        "raw_summary": "",
    }
    if status == 200:
        account_state = account_check_status_from_payload(data, preferred_account_id=jwt_aid)
        ent = account_state.get("entitlements") or {}
        plan = account_state["plan_type"]
        if plan in {"", "unknown"}:
            wham_status, wham_data, _ = _safe_chatgpt_probe_get(
                CHATGPT_WHAM_USAGE_URL,
                access_token=access_token,
                proxy_url=proxy_url,
                user_agent=user_agent,
                route=CHATGPT_WHAM_USAGE_ROUTE,
                account_id=account_state.get("account_id") or jwt_aid,
                identity=email_hint or token_email,
                timeout=15,
            )
            if wham_status == 200 and isinstance(wham_data, dict):
                wham_plan = normal_plan_type(wham_data.get("plan_type"))
                if wham_plan:
                    plan = wham_plan
                    account_state["plan_type"] = wham_plan
                    account_state["status"] = wham_plan
                    if isinstance(ent, dict):
                        ent["plan_type"] = wham_plan
        normalized_status = account_state["status"]
        if normalized_status not in {"free", "plus", "pro", "team", "go", "business", "enterprise"}:
            normalized_status = plan if plan in {"free", "plus", "pro", "team", "go", "business", "enterprise"} else "unknown"
        result.update({
            "status": normalized_status,
            "status_label": {
                "free": "FREE",
                "plus": "PLUS",
                "pro": "PRO",
                "team": "TEAM",
                "go": "GO",
                "business": "BUSINESS",
                "enterprise": "ENTERPRISE",
            }.get(normalized_status, "未知"),
            "plan_type": plan,
            "has_active_subscription": bool(account_state["has_active_subscription"]),
            "is_gratis": bool(ent.get("is_gratis")),
            "account_id": account_state["account_id"] or jwt_aid,
            "entitlements": ent,
            "features": list(ent.get("features") or []),
            "workspace_count": int(ent.get("workspace_count") or 0),
            "workspaces": list(ent.get("workspaces") or []),
            "expires_at": coerce_text(ent.get("expires_at") or ent.get("renews_at")),
            "billing_period": coerce_text(ent.get("billing_period")),
            "will_renew": ent.get("will_renew"),
            "message": "在线核验完成",
        })
        if check_promo:
            coupon_checks: list[dict[str, Any]] = []
            parsed_ac = ent.get("accounts_check_parsed") if isinstance(ent.get("accounts_check_parsed"), dict) else {}
            if not (account_state["has_active_subscription"] and normalized_status in {"plus", "pro", "team", "business", "enterprise", "go"}):
                coupons_to_probe = (
                    ("team-1-month-free",)
                    if (parsed_ac.get("plus_trial_zero_price") or parsed_ac.get("plus_trial_has_campaign"))
                    else CHATGPT_DEFAULT_PROMO_COUPONS
                )
                for coupon_name in coupons_to_probe:
                    c_url = f"{CHATGPT_COUPON_URL}?coupon={urllib.parse.quote(coupon_name)}&is_coupon_from_query_param=true"
                    c_status, c_data, _ = _safe_chatgpt_probe_get(
                        c_url,
                        access_token=access_token,
                        proxy_url=proxy_url,
                        user_agent=user_agent,
                        route=CHATGPT_COUPON_ROUTE,
                        account_id=result["account_id"],
                        identity=email_hint or token_email,
                        timeout=15,
                    )
                    coupon_checks.append(parse_chatgpt_coupon_check(coupon_name, c_status, c_data))
            promo_eval = evaluate_plus_promo_eligibility(
                account_state,
                coupon_checks=coupon_checks,
                accounts_check_http_status=status,
            )
            result.update(promo_eval)
    elif status == 401:
        result.update({"status": "token_invalid", "status_label": "凭证失效", "message": "AT/RT 已失效或无权限"})
    elif status == 403:
        text = json.dumps(data, ensure_ascii=False) if data else raw
        lowered = text.lower()
        state = "banned" if any(word in lowered for word in ["banned", "deactivated", "disabled", "suspended", "封禁", "停用"]) else "risk_blocked"
        result.update({
            "status": state,
            "status_label": "封禁/停用" if state == "banned" else "风控/受限",
            "message": "账号封禁、停用或触发风控",
            "raw_summary": strip_html(text)[:240],
        })
    elif status == 429:
        fields = openai_error_fields(data, raw)
        result.update({
            "status": "usage_limit_reached",
            "status_label": "额度耗尽",
            "plan_type": fields.get("plan_type") or access_token_plan_type(access_token) or "free",
            "message": usage_limit_message(fields),
        })
    else:
        result.update({
            "status": "check_failed",
            "status_label": "核验失败",
            "message": protocol_compact_error(data) or strip_html(raw)[:240] or f"HTTP {status}",
        })
    return result


def extract_account_check_token(item: dict[str, Any]) -> tuple[str, str]:
    auth_file = item.get("auth_file") if isinstance(item.get("auth_file"), dict) else {}
    tokens = item.get("tokens") if isinstance(item.get("tokens"), dict) else {}
    token = first_text(
        item.get("access_token"),
        item.get("accessToken"),
        item.get("at"),
        item.get("AT"),
        item.get("token"),
        auth_file.get("access_token"),
        auth_file.get("accessToken"),
        tokens.get("access_token"),
    )
    if token:
        return "access_token", token
    refresh_token = first_text(
        item.get("refresh_token"),
        item.get("refreshToken"),
        item.get("rt"),
        item.get("RT"),
        auth_file.get("refresh_token"),
        tokens.get("refresh_token"),
    )
    if refresh_token:
        return "refresh_token", refresh_token
    return "", ""


def check_account_subscriptions(payload: dict[str, Any], workspace_id: str = "") -> dict[str, Any]:
    proxy_url = require_login_proxy_url(dict(payload))
    user_agent = first_text(payload.get("fingerprint"), payload.get("user_agent"), payload.get("userAgent"))
    if not user_agent:
        raise RuntimeError("请先填写 User-Agent / 指纹配置")
    if not bool(payload.get("risk_confirmed") or payload.get("riskConfirmed")):
        raise RuntimeError("请先勾选风险确认，再执行在线账号核验")
    check_promo = payload.get("check_promo")
    if check_promo is None:
        check_promo = payload.get("checkPromo", True)
    check_promo = bool(check_promo)
    items = payload.get("items")
    if not isinstance(items, list):
        items = []
    max_items = max(1, min(int(payload.get("max_items") or payload.get("maxItems") or len(items) or 1), 20))
    results: list[dict[str, Any]] = []
    for item in items[:max_items]:
        if not isinstance(item, dict):
            continue
        email_addr = first_text(item.get("email"), item.get("account"), item.get("name"))
        token_type, token = extract_account_check_token(item)
        row: dict[str, Any] = {
            "id": first_text(item.get("id"), email_addr),
            "email": email_addr,
            "status_source": "online_check",
            "token_type": token_type,
            "success": False,
        }
        if not token:
            row.update({
                "status": "needs_token",
                "status_label": "缺少凭证",
                "message": "缺少 AT 或 RT，无法在线核验",
            })
            results.append(row)
            continue
        try:
            access_token = token
            if token_type == "refresh_token":
                status, data, raw = refresh_openai_with_rt(token, proxy_url=proxy_url)
                if status != 200 or not coerce_text(data.get("access_token")):
                    status_name, message = refresh_lifecycle_service().classify_oauth_error(status, data, raw)
                    row.update({
                        "status": status_name,
                        "status_label": refresh_lifecycle_service().status_label(status_name),
                        "message": message,
                    })
                    results.append(row)
                    continue
                access_token = coerce_text(data.get("access_token"))
                row["refresh_token_rotated"] = bool(coerce_text(data.get("refresh_token")) and coerce_text(data.get("refresh_token")) != token)
            checked = openai_account_check_with_access_token(
                access_token,
                proxy_url=proxy_url,
                user_agent=user_agent,
                check_promo=check_promo,
                email_hint=email_addr,
            )
            row.update(checked)
            row["success"] = checked.get("status") in {"free", "plus", "pro", "team", "go", "business", "enterprise", "usage_limit_reached"}
            row["email"] = first_text(row.get("email"), checked.get("email"), email_addr)
            row["access_token_expires_at"] = access_token_expires_at(access_token)
            results.append(row)
        except Exception as exc:
            details = classify_login_exception(exc)
            row.update({
                "status": details.get("code") or "check_failed",
                "status_label": "核验失败",
                "message": details.get("message") or str(exc)[:260],
                "error_hint": details.get("hint", ""),
            })
            results.append(row)
    return {
        "success": True,
        "workspace_id": storage_normalize_workspace_id(workspace_id),
        "results": results,
        "summary": {
            "total": len(results),
            "checked": sum(1 for item in results if item.get("success")),
            "failed": sum(1 for item in results if not item.get("success")),
            "plus": sum(1 for item in results if item.get("status") == "plus"),
            "pro": sum(1 for item in results if item.get("status") == "pro"),
            "free": sum(1 for item in results if item.get("status") == "free"),
            "banned": sum(1 for item in results if item.get("status") == "banned"),
            "active_subscription": sum(1 for item in results if item.get("has_active_subscription")),
            "free_trial_eligible": sum(1 for item in results if item.get("promo_status") == "free_trial_eligible"),
            "discount_eligible": sum(1 for item in results if item.get("promo_status") == "discount_eligible"),
            "team_trial_eligible": sum(1 for item in results if item.get("promo_status") == "team_trial_eligible"),
        },
    }


def probe_account_tokens(payload: dict[str, Any]) -> dict[str, Any]:
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    proxy_url = coerce_text(payload.get("proxy_url") or payload.get("proxyUrl"))
    user_agent = first_text(payload.get("fingerprint"), payload.get("user_agent"), DEFAULT_HTTP_HEADERS["User-Agent"])
    targets = [item for item in items if isinstance(item, dict)][:50]
    if not targets:
        return {
            "success": True,
            "results": [],
            "summary": {"total": 0, "alive": 0, "unauthorized_401": 0, "banned": 0, "limited": 0, "failed": 0},
        }

    def probe_one(item: dict[str, Any]) -> dict[str, Any]:
        email_addr = first_text(item.get("email"), item.get("account"), item.get("name"))
        row_id = first_text(item.get("id"), item.get("name"), email_addr)
        token_type, token = extract_account_check_token(item)
        if token_type != "access_token" or not token:
            return {
                "id": row_id,
                "email": email_addr,
                "alive": False,
                "http_status": None,
                "status": "needs_login",
                "status_label": "缺少凭证",
                "plan_type": "",
                "message": "缺少 access_token，无法测活",
            }
        started = time.monotonic()
        try:
            checked = (
                openai_account_check_with_access_token(
                    token,
                    proxy_url=proxy_url,
                    user_agent=user_agent,
                    check_promo=False,
                )
                if proxy_url
                else probe_openai_access_token(token)
            )
            latency_ms = int((time.monotonic() - started) * 1000)
            http_status = checked.get("http_status")
            st = coerce_text(checked.get("status"))
            if proxy_url:
                alive = st in {"free", "plus", "pro", "team", "go", "business", "enterprise", "usage_limit_reached"} or http_status == 200
            else:
                alive = st in {"active", "usage_limit_reached"} or http_status == 200
            status_label = checked.get("status_label") or (
                "测活存活" if st in {"active", "free", "plus", "pro", "team", "go", "business", "enterprise"}
                else ("401 失效" if st in {"session_expired", "token_invalid"} else lifecycle_status_label(st))
            )
            return {
                "id": row_id,
                "email": first_text(checked.get("email"), email_addr),
                "alive": alive,
                "http_status": http_status,
                "status": "active" if (alive and st != "usage_limit_reached") else st,
                "status_label": status_label,
                "plan_type": checked.get("plan_type") or "",
                "has_active_subscription": bool(checked.get("has_active_subscription")),
                "entitlements": checked.get("entitlements") or {},
                "latency_ms": latency_ms,
                "message": checked.get("message") or "",
            }
        except Exception as exc:
            return {
                "id": row_id,
                "email": email_addr,
                "alive": False,
                "http_status": None,
                "status": "probe_failed",
                "status_label": "探测失败",
                "plan_type": "",
                "latency_ms": int((time.monotonic() - started) * 1000),
                "message": str(exc)[:220],
            }

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(targets))) as pool:
        results = list(pool.map(probe_one, targets))

    return {
        "success": True,
        "results": results,
        "summary": {
            "total": len(results),
            "alive": sum(1 for r in results if r.get("alive")),
            "unauthorized_401": sum(1 for r in results if r.get("http_status") == 401 or r.get("status") in {"session_expired", "token_invalid"}),
            "banned": sum(1 for r in results if r.get("status") == "banned"),
            "limited": sum(1 for r in results if r.get("status") == "usage_limit_reached"),
            "failed": sum(1 for r in results if not r.get("alive")),
        },
    }


def oauth_base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def generate_openai_code_verifier() -> str:
    return secrets.token_hex(64)


def openai_code_challenge(code_verifier: str) -> str:
    return oauth_base64url(hashlib.sha256(code_verifier.encode("ascii")).digest())


def build_openai_oauth_authorize_url(state: str, code_challenge: str) -> str:
    params = urllib.parse.urlencode({
        "response_type": "code",
        "client_id": OPENAI_CODEX_CLIENT_ID,
        "redirect_uri": OPENAI_OAUTH_REDIRECT_URI,
        "scope": OPENAI_OAUTH_SCOPE,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true",
    })
    return f"{OPENAI_OAUTH_AUTHORIZE_URL}?{params}"


def build_chatgpt_login_url(email_addr: str = "") -> str:
    if not email_addr:
        return CHATGPT_LOGIN_URL
    separator = "&" if "?" in CHATGPT_LOGIN_URL else "?"
    return f"{CHATGPT_LOGIN_URL}{separator}{urllib.parse.urlencode({'email': email_addr})}"


def complete_oauth_code_payload(payload: dict[str, Any], code: str, code_verifier: str) -> dict[str, Any]:
    if not code:
        raise RuntimeError("缺少 OAuth authorization code")
    if not code_verifier:
        raise RuntimeError("缺少 code_verifier，请重新生成授权链接")
    proxy_url = request_proxy_url(payload)
    status, data, raw = exchange_openai_oauth_code(code, code_verifier, proxy_url=proxy_url)
    if status != 200:
        compact = protocol_compact_error(data) or raw[:260]
        raise RuntimeError(f"OpenAI OAuth token exchange 失败：HTTP {status} - {compact}")
    if not coerce_text(data.get("refresh_token")):
        raise RuntimeError("OpenAI OAuth token exchange 成功，但返回里没有 refresh_token")
    session = merge_session_with_oauth({}, data)
    email_addr = coerce_text(payload.get("email")) or access_token_email(session.get("access_token", ""))
    if email_addr:
        session["email"] = email_addr
        session["user"] = {**(session.get("user") if isinstance(session.get("user"), dict) else {}), "email": email_addr}
    auth_file = session_to_cpa_auth(
        session,
        payload.get("row") if isinstance(payload.get("row"), dict) else {"email": email_addr},
        require_refresh_token=True,
    )
    refresh_workspace = request_workspace_id(
        payload.get("_workspace_id"),
        payload.get("workspace_id") or payload.get("workspaceId"),
    )
    workspace_state().append_refresh_result(
        refresh_workspace,
        auth_file,
        email=auth_file.get("email") or email_addr,
        job_id=coerce_text(payload.get("job_id")),
    )
    row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
    base_url = coerce_text(payload.get("base_url") or payload.get("baseUrl") or row.get("cpa_base_url") or row.get("base_url"))
    management_key = coerce_text(
        payload.get("management_key")
        or payload.get("managementKey")
        or row.get("cpa_management_key")
        or row.get("management_key")
    )
    if payload.get("require_cpa_update") and not (base_url and management_key):
        raise RuntimeError("缺少 CPA 地址或管理密钥，无法直接导出到 CPA")
    if base_url and management_key:
        cpa_name = first_text(
            payload.get("name"),
            row.get("cpa_name"),
            row.get("name"),
            row.get("auth_index"),
            auth_file.get("name"),
            auth_file.get("email"),
        )
        result = replace_cpa_auth_file({
            "base_url": base_url,
            "management_key": management_key,
            "name": cpa_name,
            "auth_file": auth_file,
        })
        if not result.get("success"):
            raise RuntimeError(result.get("error") or "CPA 上传失败")
        result["auth_file"] = auth_file
        result["cpa_update"] = True
        result["local_oauth"] = True
        if isinstance(result.get("result"), dict):
            result["result"]["auth_file"] = auth_file
            result["result"]["local_oauth"] = True
        return result
    return {
        "success": True,
        "cpa_update": False,
        "auth_file": auth_file,
        "result": {
            "email": auth_file.get("email"),
            "name": auth_file.get("name"),
            "auth_file": auth_file,
            "message": "已生成 OAuth RT；未配置 CPA，未上传",
            "ok": True,
        },
    }


def create_local_oauth_flow(payload: dict[str, Any]) -> dict[str, Any]:
    start_local_oauth_callback_server()
    state = secrets.token_urlsafe(32)
    code_verifier = generate_openai_code_verifier()
    authorize_url = build_openai_oauth_authorize_url(state, openai_code_challenge(code_verifier))
    with LOCAL_OAUTH_LOCK:
        LOCAL_OAUTH_FLOWS[state] = {
            "state": state,
            "code_verifier": code_verifier,
            "payload": payload,
            "status": "pending",
            "created_at": iso_now(),
            "updated_at": iso_now(),
            "authorize_url": authorize_url,
            "result": None,
            "error": "",
        }
    return {
        "success": True,
        "state": state,
        "code_verifier": code_verifier,
        "authorize_url": authorize_url,
        "redirect_uri": OPENAI_OAUTH_REDIRECT_URI,
        "callback_port": LOCAL_OAUTH_PORT,
    }


def get_local_oauth_flow(state: str) -> dict[str, Any]:
    with LOCAL_OAUTH_LOCK:
        flow = LOCAL_OAUTH_FLOWS.get(coerce_text(state))
        if not flow:
            raise RuntimeError("本机 OAuth 流程不存在或已过期")
        return {
            "success": True,
            "flow": {
                "state": flow.get("state"),
                "status": flow.get("status"),
                "created_at": flow.get("created_at"),
                "updated_at": flow.get("updated_at"),
                "authorize_url": flow.get("authorize_url"),
                "result": flow.get("result"),
                "error": flow.get("error", ""),
            },
        }


def handle_local_oauth_callback(path: str) -> tuple[int, str]:
    parsed = urllib.parse.urlparse(path)
    query = urllib.parse.parse_qs(parsed.query)
    state = first_text(query.get("state", [""])[0])
    code = first_text(query.get("code", [""])[0])
    error = first_text(query.get("error", [""])[0], query.get("error_description", [""])[0])
    with LOCAL_OAUTH_LOCK:
        flow = LOCAL_OAUTH_FLOWS.get(state)
    if not flow:
        return 400, "授权回调未匹配到工具中的流程，请回到工具重新生成链接。"
    if error:
        with LOCAL_OAUTH_LOCK:
            flow["status"] = "failed"
            flow["error"] = error
            flow["updated_at"] = iso_now()
        return 400, f"OpenAI OAuth 授权失败：{error}"
    try:
        result = complete_oauth_code_payload(flow.get("payload") or {}, code, coerce_text(flow.get("code_verifier")))
        with LOCAL_OAUTH_LOCK:
            flow["status"] = "success"
            flow["result"] = result
            flow["error"] = ""
            flow["updated_at"] = iso_now()
        return 200, "授权完成，refresh_token 已换取并导出到 CPA。可以关闭这个页面，回到工具查看结果。"
    except Exception as exc:
        with LOCAL_OAUTH_LOCK:
            flow["status"] = "failed"
            flow["error"] = str(exc)[:500]
            flow["updated_at"] = iso_now()
        return 500, f"授权回调处理失败：{str(exc)[:500]}"


class LocalOAuthCallbackHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        if urllib.parse.urlparse(self.path).path != "/auth/callback":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        status, message = handle_local_oauth_callback(self.path)
        body = f"""<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>OAuth 回调</title>
<style>body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#0f172a;color:#e5e7eb;display:grid;place-items:center;min-height:100vh;margin:0}}main{{max-width:720px;padding:32px;border:1px solid #334155;border-radius:12px;background:#111827}}h1{{font-size:22px}}p{{line-height:1.7;color:#cbd5e1}}</style></head>
<body><main><h1>{'授权完成' if status < 400 else '授权失败'}</h1><p>{html.escape(message)}</p></main></body></html>""".encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def start_local_oauth_callback_server() -> None:
    global LOCAL_OAUTH_SERVER, LOCAL_OAUTH_THREAD
    with LOCAL_OAUTH_LOCK:
        if LOCAL_OAUTH_SERVER:
            return
        server = ThreadingHTTPServer(("127.0.0.1", LOCAL_OAUTH_PORT), LocalOAuthCallbackHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        LOCAL_OAUTH_SERVER = server
        LOCAL_OAUTH_THREAD = thread


def exchange_openai_oauth_code(
    code: str,
    code_verifier: str,
    *,
    proxy_url: str = "",
) -> tuple[int, dict[str, Any], str]:
    return http_request_form_json(
        OPENAI_OAUTH_TOKEN_URL,
        form_data={
            "grant_type": "authorization_code",
            "client_id": OPENAI_CODEX_CLIENT_ID,
            "code": code,
            "redirect_uri": OPENAI_OAUTH_REDIRECT_URI,
            "code_verifier": code_verifier,
        },
        headers={
            "Accept": "application/json",
            "User-Agent": CPA_PROBE_USER_AGENT,
        },
        timeout=60,
        proxy_url=proxy_url,
    )


def refresh_openai_with_session_token(session_token: str) -> tuple[int, dict[str, Any], str]:
    cookie = f"__Secure-next-auth.session-token={session_token}; __Secure-authjs.session-token={session_token}"
    return http_get_json_status(
        CHATGPT_SESSION_URL,
        headers={
            "Accept": "application/json",
            "Cookie": cookie,
            "Referer": "https://chatgpt.com/",
        },
        timeout=45,
    )


def probe_openai_access_token(access_token: str) -> dict[str, Any]:
    if not access_token:
        return {"status": "needs_login", "message": "缺少 access_token"}
    account_id = _jwt_chatgpt_account_id(access_token)
    email_hint = access_token_email(access_token)
    status, data, raw = _safe_chatgpt_probe_get(
        CHATGPT_WHAM_USAGE_URL,
        access_token=access_token,
        proxy_url="",
        user_agent=DEFAULT_HTTP_HEADERS["User-Agent"],
        route=CHATGPT_WHAM_USAGE_ROUTE,
        account_id=account_id,
        identity=email_hint,
        timeout=35,
    )
    if status in {0, 404}:
        status, data, raw = _safe_chatgpt_probe_get(
            CHATGPT_CHECK_URL,
            access_token=access_token,
            proxy_url="",
            user_agent=DEFAULT_HTTP_HEADERS["User-Agent"],
            route=CHATGPT_CHECK_ROUTE,
            target_route="/backend-api/accounts/check/{version}",
            account_id=account_id,
            identity=email_hint,
            timeout=35,
        )
    result: dict[str, Any] = {
        "http_status": status,
        "status": "unknown",
        "plan_type": access_token_plan_type(access_token),
        "message": f"HTTP {status}",
    }
    if status == 200:
        plan = normal_plan_type(data.get("plan_type")) if isinstance(data, dict) else ""
        if not plan and isinstance(data, dict) and isinstance(data.get("accounts"), dict):
            ent = extract_account_entitlements(data, preferred_account_id=account_id)
            plan = coerce_text(ent.get("plan_type"))
            if plan == "unknown":
                plan = ""
        result.update({
            "status": "active",
            "plan_type": plan or result["plan_type"] or "unknown",
            "message": "账号可用",
        })
    elif status == 401:
        result.update({"status": "session_expired", "message": "access_token 已过期或被撤销"})
    elif status == 403:
        text = json.dumps(data, ensure_ascii=False) if data else raw
        lowered = text.lower()
        state = "banned" if any(word in lowered for word in ["banned", "deactivated", "disabled", "封禁", "停用"]) else "risk_blocked"
        result.update({"status": state, "message": "账号封禁/停用或触发风控"})
    elif status == 429:
        fields = openai_error_fields(data, raw)
        lowered = " ".join(coerce_text(fields.get(key)).lower() for key in ("code", "type", "message"))
        if "usage_limit_reached" in lowered or "usage limit has been reached" in lowered:
            result.update({
                "status": "usage_limit_reached",
                "plan_type": fields.get("plan_type") or result["plan_type"] or "free",
                "message": usage_limit_message(fields),
                "credential_ok": True,
                "usable": False,
                "resets_at": fields.get("resets_at"),
                "resets_in_seconds": fields.get("resets_in_seconds"),
            })
        else:
            result.update({"status": "probe_failed", "message": f"OpenAI 探测暂不可用：HTTP {status}"})
    elif status in {500, 502, 503, 504}:
        result.update({"status": "probe_failed", "message": f"OpenAI 探测暂不可用：HTTP {status}"})
    else:
        result.update({"status": "probe_failed", "message": f"OpenAI 探测失败：HTTP {status}"})
    return result


def lifecycle_status_label(status: str) -> str:
    return refresh_lifecycle_service().status_label(status)


def classify_oauth_error(status: int, data: dict[str, Any], raw: str) -> tuple[str, str]:
    return refresh_lifecycle_service().classify_oauth_error(status, data, raw)


def lifecycle_source_auth(source: dict[str, Any]) -> dict[str, Any]:
    return refresh_lifecycle_service().source_auth(source)


def normalize_lifecycle_item(item: dict[str, Any]) -> dict[str, Any]:
    return refresh_lifecycle_service().normalize_item(item)


def refresh_lifecycle_item(item: dict[str, Any]) -> dict[str, Any]:
    return refresh_lifecycle_service().refresh_item(item)


def lifecycle_summary(results: list[dict[str, Any]], uploaded: int = 0) -> dict[str, Any]:
    return refresh_lifecycle_service().summary(results, uploaded=uploaded)


def refresh_lifecycle(payload: dict[str, Any]) -> dict[str, Any]:
    return refresh_lifecycle_service().refresh(payload)


def refresh_cpa_lifecycle(payload: dict[str, Any]) -> dict[str, Any]:
    return cpa_client().refresh_lifecycle(payload)


def login_job_public(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": job.get("job_id"),
        "status": job.get("status"),
        "state": job.get("state", job.get("status")),
        "email": job.get("email", ""),
        "name": job.get("name", ""),
        "logs": list(job.get("logs", []))[-LOGIN_LOG_LIMIT:],
        "result": job.get("result"),
        "error": job.get("error", ""),
        "error_code": job.get("error_code", ""),
        "error_hint": job.get("error_hint", ""),
        "retryable": job.get("retryable", True),
        "http_status": job.get("http_status"),
        "created_at": job.get("created_at", ""),
        "updated_at": job.get("updated_at", ""),
    }


def restore_login_job(job: dict[str, Any]) -> dict[str, Any]:
    restored = dict(job or {})
    logs = restored.get("logs")
    restored["logs"] = [entry for entry in logs if isinstance(entry, dict)] if isinstance(logs, list) else []
    state = normalize_refresh_state(restored.get("state") or restored.get("status") or "queued")
    if restored.get("status") in {"queued", "running"} or not is_terminal_refresh_state(state):
        restored["status"] = "failed"
        restored["state"] = "failed"
        restored["error_code"] = coerce_text(restored.get("error_code")) or "login_interrupted"
        restored["error_hint"] = coerce_text(restored.get("error_hint")) or "服务重启后任务已中断，请重新生成。"
        restored["error"] = coerce_text(restored.get("error")) or "任务因服务重启中断"
        restored["retryable"] = True
        restored["finished_at"] = coerce_text(restored.get("finished_at")) or iso_now()
        restored["updated_at"] = restored["finished_at"]
        restored["cancel_requested"] = False
        restored["manual_email_code"] = coerce_text(restored.get("manual_email_code"))
        restored["manual_phone_code"] = coerce_text(restored.get("manual_phone_code"))
        restored["logs"].append({
            "time": restored["finished_at"],
            "level": "warning",
            "step": "restart",
            "message": "服务重启后任务已中断，请重新生成。",
        })
    else:
        restored["status"] = refresh_status_for_state(state)
        restored["state"] = state
    return restored


def append_login_log(job_id: str, message: str, level: str = "info", step: str = "") -> None:
    entry = {
        "time": iso_now(),
        "level": level,
        "step": step,
        "message": str(message)[:600],
    }
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            return
        logs = job.setdefault("logs", [])
        logs.append(entry)
        if len(logs) > LOGIN_LOG_LIMIT:
            del logs[:len(logs) - LOGIN_LOG_LIMIT]
        derived_state = refresh_state_from_step(step)
        if derived_state and not is_terminal_refresh_state(derived_state):
            job["state"] = derived_state
        job["updated_at"] = entry["time"]
        job_snapshot = dict(job)
    try:
        persist_login_job(job_snapshot)
    except Exception:
        pass


def set_login_job_status(job_id: str, status: str, **updates: Any) -> None:
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            return
        requested_state = updates.pop("state", status)
        if status == "failed" and updates.get("error_code") == "login_cancelled":
            requested_state = "cancelled"
        next_state = normalize_refresh_state(requested_state)
        job["state"] = next_state
        job["status"] = refresh_status_for_state(next_state)
        job["updated_at"] = iso_now()
        job.update(updates)
        if is_terminal_refresh_state(next_state):
            job["finished_at"] = job["updated_at"]
            try:
                workspace_state().append_login_history_entry(
                    job.get("workspace_id", "public"),
                    job,
                )
            except Exception:
                pass
        job_snapshot = dict(job)
    try:
        persist_login_job(job_snapshot)
    except Exception:
        pass


def login_job_cancel_requested(job_id: str) -> bool:
    if not job_id:
        return False
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        return bool(job and job.get("cancel_requested"))


def raise_if_login_job_cancelled(job_id: str) -> None:
    if login_job_cancel_requested(job_id):
        raise LoginFlowError(
            "任务已终止",
            code="login_cancelled",
            hint="用户已手动终止这个刷新任务。",
            retryable=False,
        )


def cancel_login_job(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    job_id = coerce_text(payload.get("job_id") or payload.get("jobId"))
    if not job_id:
        raise RuntimeError("登录任务不存在")
    expected_workspace = normalize_workspace_id(workspace_id)
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            raise RuntimeError("登录任务不存在")
        job_workspace = normalize_workspace_id(job.get("workspace_id"))
        if expected_workspace and job_workspace != expected_workspace:
            raise RuntimeError("登录任务不属于当前工作区")
        job["cancel_requested"] = True
        job["updated_at"] = iso_now()
        if job.get("status") in {"queued", "running"}:
            job["status"] = "failed"
            job["state"] = "cancelled"
            job["error"] = "任务已终止"
            job["error_code"] = "login_cancelled"
            job["error_hint"] = "用户已手动终止这个刷新任务。"
            job["retryable"] = False
            job["finished_at"] = job["updated_at"]
        job_snapshot = dict(job)
    try:
        persist_login_job(job_snapshot)
    except Exception:
        pass
    append_login_log(job_id, "任务已终止", "warning", "cancel")
    return {"success": True, "job": login_job_public(LOGIN_JOBS.get(job_id, {}))}


def clean_manual_email_code(value: Any) -> str:
    code = coerce_text(value)
    return code if re.fullmatch(r"\d{4,8}", code) else ""


def manual_email_code_for_payload(payload: dict[str, Any]) -> str:
    code = clean_manual_email_code(first_text(
        payload.get("manual_email_code"),
        payload.get("email_code"),
        payload.get("verification_code"),
    ))
    if code:
        return code
    job_id = coerce_text(payload.get("job_id"))
    if not job_id:
        return ""
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            return ""
        return clean_manual_email_code(job.get("manual_email_code"))


def set_login_manual_email_code(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    job_id = coerce_text(payload.get("job_id") or payload.get("jobId"))
    code = clean_manual_email_code(first_text(
        payload.get("manual_email_code"),
        payload.get("email_code"),
        payload.get("verification_code"),
    ))
    if not job_id:
        raise RuntimeError("登录任务不存在")
    if not code:
        raise RuntimeError("请输入 4-8 位邮箱验证码")
    expected_workspace = normalize_workspace_id(workspace_id)
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            raise RuntimeError("登录任务不存在")
        job_workspace = normalize_workspace_id(job.get("workspace_id"))
        if expected_workspace and job_workspace != expected_workspace:
            raise RuntimeError("登录任务不属于当前工作区")
        job["manual_email_code"] = code
        job["updated_at"] = iso_now()
        job_snapshot = dict(job)
    try:
        persist_login_job(job_snapshot)
    except Exception:
        pass
    append_login_log(job_id, "已收到手动邮箱验证码", "info", "manual_email_code")
    return {"success": True, "job_id": job_id}


def message_six_digit_codes(message: dict[str, Any]) -> list[str]:
    raw_codes = [coerce_text(code) for code in message.get("codes") or []]
    if not raw_codes:
        raw_codes = extract_codes("\n".join([
            coerce_text(message.get("subject")),
            coerce_text(message.get("preview")),
            coerce_text(message.get("body")),
            strip_html(coerce_text(message.get("html_body"))),
        ]))
    return [code for code in raw_codes if re.fullmatch(r"\d{6}", code)]


def normalize_message_for_code_api(message: dict[str, Any]) -> dict[str, Any]:
    return {
        "account": coerce_text(message.get("account")),
        "sender": coerce_text(message.get("sender")),
        "subject": coerce_text(message.get("subject")),
        "received_at": coerce_text(message.get("received_at") or message.get("cached_at")),
        "provider": coerce_text(message.get("provider")),
        "mail_type": normalize_mail_type(message.get("mail_type"), " ".join([
            coerce_text(message.get("sender")),
            coerce_text(message.get("subject")),
            coerce_text(message.get("preview")),
            coerce_text(message.get("body")),
        ])),
        "codes": message_six_digit_codes(message),
        "preview": coerce_text(message.get("preview"))[:240],
    }


def count_six_digit_codes(messages: list[dict[str, Any]]) -> int:
    return sum(len(message_six_digit_codes(message)) for message in messages)


def find_latest_code(messages: list[dict[str, Any]], *, after_ts: float = 0, skew_seconds: int = 30) -> str:
    sorted_messages = sorted(messages, key=message_sort_value, reverse=True)
    for message in sorted_messages:
        received_at = coerce_text(message.get("received_at"))
        if after_ts and received_at:
            parsed = parse_message_datetime(received_at)
            if parsed and parsed.timestamp() + max(0, skew_seconds) < after_ts:
                continue
        for code in message_six_digit_codes(message):
            return code
    return ""


def fetch_login_verification_code(payload: dict[str, Any], *, since: float = 0, attempts: int = 12, delay: float = 5) -> str:
    job_id = coerce_text(payload.get("job_id"))
    total_attempts = max(1, attempts)
    last_summary = ""
    for attempt in range(1, total_attempts + 1):
        raise_if_login_job_cancelled(job_id)
        manual_code = manual_email_code_for_payload(payload)
        if manual_code:
            if job_id:
                append_login_log(job_id, "使用手动填写的邮箱验证码", "info", "manual_email_code")
            return manual_code
        data = fetch_transient_client_mail({
            "source": "all",
            "provider": "auto",
            "sender_filter": payload.get("sender_filter", ""),
            "limit": payload.get("limit", 20),
            "emails": [payload.get("email", "")],
            "accounts": payload.get("accounts", []),
            "temp_addresses": payload.get("temp_addresses", []),
            "generic_accounts": payload.get("generic_accounts", []),
        })
        live_messages = data.get("messages", []) if isinstance(data.get("messages"), list) else []
        errors = data.get("errors", []) if isinstance(data.get("errors"), list) else []
        latest = live_messages[0] if live_messages else {}
        latest_subject = coerce_text(latest.get("subject"))[:80] if isinstance(latest, dict) else ""
        latest_at = coerce_text(latest.get("received_at") or latest.get("cached_at"))[:32] if isinstance(latest, dict) else ""
        code_count = count_six_digit_codes(live_messages)
        error_summary = "; ".join(coerce_text(error)[:80] for error in errors[:2])
        last_summary = (
            f"第 {attempt}/{total_attempts} 次，实时取信 {len(live_messages)} 封，"
            f"识别码 {code_count} 个，最新 {latest_subject or '-'}"
            f"{f'（{latest_at}）' if latest_at else ''}"
            f"{f'，错误：{error_summary}' if error_summary else ''}"
        )
        if job_id and (attempt == 1 or attempt == total_attempts or attempt % 4 == 0 or errors):
            append_login_log(job_id, f"查收邮箱：{last_summary}", "info" if live_messages else "warning", "mail_code_poll")
        code = find_latest_code(live_messages, after_ts=since)
        if code:
            if job_id:
                append_login_log(job_id, "已从邮箱取到 6 位验证码", "success", "mail_code_poll")
            return code
        time.sleep(max(1, delay))
    if job_id and last_summary:
        append_login_log(job_id, f"邮箱验证码查收结束，仍未找到可提交的 6 位验证码：{last_summary}", "warning", "mail_code_missing")
    return ""


def cpa_companion_wait_code(payload: dict[str, Any]) -> dict[str, Any]:
    email_addr = coerce_text(payload.get("email"))
    if not email_addr:
        raise RuntimeError("缺少邮箱地址")
    attempts = max(1, min(int(payload.get("attempts") or 20), 60))
    delay = max(1, min(float(payload.get("delay") or 5), 20))
    since = 0.0
    if payload.get("since"):
        try:
            since = float(payload.get("since"))
        except Exception:
            since = 0.0
    code = fetch_login_verification_code(
        {
            **payload,
            "email": email_addr,
            "limit": max(1, min(int(payload.get("limit") or 20), 50)),
        },
        since=since,
        attempts=attempts,
        delay=delay,
    )
    if not code:
        return {
            "success": False,
            "error": "没有在邮箱里找到 6 位验证码",
        }
    return {
        "success": True,
        "code": code,
    }


def session_to_cpa_auth(
    session: dict[str, Any],
    fallback: dict[str, Any] | None = None,
    *,
    require_refresh_token: bool = False,
) -> dict[str, Any]:
    fallback = fallback or {}
    access_token = first_text(
        session.get("accessToken"),
        session.get("access_token"),
        session.get("tokens", {}).get("accessToken") if isinstance(session.get("tokens"), dict) else "",
        session.get("tokens", {}).get("access_token") if isinstance(session.get("tokens"), dict) else "",
        session.get("token", {}).get("accessToken") if isinstance(session.get("token"), dict) else "",
        session.get("token", {}).get("access_token") if isinstance(session.get("token"), dict) else "",
        session.get("credentials", {}).get("access_token") if isinstance(session.get("credentials"), dict) else "",
    )
    if not access_token:
        raise RuntimeError("Session JSON 缺少 accessToken")
    session_token = first_text(
        session.get("sessionToken"),
        session.get("session_token"),
        session.get("tokens", {}).get("sessionToken") if isinstance(session.get("tokens"), dict) else "",
        session.get("tokens", {}).get("session_token") if isinstance(session.get("tokens"), dict) else "",
    )
    refresh_token = first_text(
        session.get("refreshToken"),
        session.get("refresh_token"),
        session.get("tokens", {}).get("refreshToken") if isinstance(session.get("tokens"), dict) else "",
        session.get("tokens", {}).get("refresh_token") if isinstance(session.get("tokens"), dict) else "",
    )
    if require_refresh_token and not refresh_token:
        raise RuntimeError("已登录 ChatGPT，但没有拿到 OpenAI OAuth refresh_token，不能作为可刷新 CPA 凭证")
    id_token = first_text(
        session.get("idToken"),
        session.get("id_token"),
        session.get("tokens", {}).get("idToken") if isinstance(session.get("tokens"), dict) else "",
        session.get("tokens", {}).get("id_token") if isinstance(session.get("tokens"), dict) else "",
    )
    payload = jwt_payload(access_token)
    id_payload = jwt_payload(id_token)
    auth = payload.get("https://api.openai.com/auth") if isinstance(payload.get("https://api.openai.com/auth"), dict) else {}
    id_auth = id_payload.get("https://api.openai.com/auth") if isinstance(id_payload.get("https://api.openai.com/auth"), dict) else {}
    profile = payload.get("https://api.openai.com/profile") if isinstance(payload.get("https://api.openai.com/profile"), dict) else {}
    user = session.get("user") if isinstance(session.get("user"), dict) else {}
    account = session.get("account") if isinstance(session.get("account"), dict) else {}
    email_addr = first_text(
        user.get("email"),
        session.get("email"),
        session.get("credentials", {}).get("email") if isinstance(session.get("credentials"), dict) else "",
        profile.get("email"),
        id_payload.get("email"),
        payload.get("email"),
        fallback.get("email"),
    )
    account_id = first_text(
        account.get("id"),
        session.get("account_id"),
        session.get("chatgptAccountId"),
        session.get("chatgpt_account_id"),
        auth.get("chatgpt_account_id"),
        id_auth.get("chatgpt_account_id"),
        fallback.get("auth_index"),
    )
    plan_type = first_text(
        account.get("planType"),
        session.get("planType"),
        session.get("plan_type"),
        auth.get("chatgpt_plan_type"),
        id_auth.get("chatgpt_plan_type"),
    )
    exp = payload.get("exp")
    expires_at = ""
    if isinstance(exp, (int, float)):
        expires_at = datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds")
    else:
        expires_at = first_text(session.get("expires"), session.get("expiresAt"), session.get("expires_at"))
    if not id_token:
        id_token = build_synthetic_id_token(email_addr, account_id, plan_type, expires_at)
    return {
        key: value for key, value in {
            "type": "codex",
            "account_id": account_id,
            "chatgpt_account_id": account_id,
            "email": email_addr,
            "name": first_text(email_addr, fallback.get("name"), "ChatGPT Account"),
            "plan_type": plan_type,
            "chatgpt_plan_type": plan_type,
            "id_token": id_token,
            "id_token_synthetic": not first_text(
                session.get("idToken"),
                session.get("id_token"),
                session.get("tokens", {}).get("idToken") if isinstance(session.get("tokens"), dict) else "",
                session.get("tokens", {}).get("id_token") if isinstance(session.get("tokens"), dict) else "",
            ),
            "access_token": access_token,
            "refresh_token": refresh_token,
            "session_token": session_token,
            "last_refresh": iso_now(),
            "expired": expires_at,
        }.items() if value not in {"", None}
    }


def jwt_payload(token: str) -> dict[str, Any]:
    try:
        part = str(token or "").split(".")[1]
        padded = part.replace("-", "+").replace("_", "/")
        padded += "=" * (-len(padded) % 4)
        payload = json.loads(base64.b64decode(padded).decode("utf-8", errors="replace"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def build_synthetic_id_token(email_addr: str, account_id: str, plan_type: str, expires_at: str) -> str:
    def encode(value: dict[str, Any]) -> str:
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    now = int(time.time())
    exp = now + 3600
    if expires_at:
        try:
            exp = int(datetime.fromisoformat(expires_at.replace("Z", "+00:00")).timestamp())
        except Exception:
            pass
    return ".".join([
        encode({"alg": "none", "typ": "JWT", "cpa_synthetic": True}),
        encode({
            "iss": "ctgptm-mail-assistant",
            "aud": "chatgpt",
            "email": email_addr,
            "chatgpt_account_id": account_id,
            "account_id": account_id,
            "chatgpt_plan_type": plan_type,
            "iat": now,
            "exp": exp,
        }),
        "synthetic",
    ])


def run_chatgpt_login_with_playwright(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise RuntimeError(
            "VPS 还没安装 Playwright/Chromium，不能真正一键自动填 ChatGPT 登录。"
            "安装：python3 -m pip install playwright && python3 -m playwright install chromium"
        ) from exc

    email_addr = coerce_text(payload.get("email"))
    password = coerce_text(payload.get("password"))
    if not email_addr:
        raise RuntimeError("Playwright 登录需要邮箱")

    headless = str(payload.get("headless", "1")).lower() not in {"0", "false", "no"}
    proxy_url = request_proxy_url(payload)
    code_since = time.time()
    append_login_log(job_id, f"等待浏览器槽位（最多并发 {PLAYWRIGHT_MAX_CONCURRENCY}）", "info", "browser_queue")
    acquired = PLAYWRIGHT_SEMAPHORE.acquire(timeout=180)
    if not acquired:
        raise RuntimeError("浏览器登录队列繁忙，请稍后重试")
    try:
        append_login_log(job_id, "已获得浏览器槽位", "info", "browser_queue")
        return run_chatgpt_login_with_playwright_unlocked(
            job_id,
            payload,
            sync_playwright,
            PlaywrightTimeoutError,
            email_addr=email_addr,
            headless=headless,
            proxy_url=proxy_url,
            code_since=code_since,
        )
    finally:
        PLAYWRIGHT_SEMAPHORE.release()


def run_chatgpt_login_with_playwright_unlocked(
    job_id: str,
    payload: dict[str, Any],
    sync_playwright: Any,
    PlaywrightTimeoutError: Any,
    *,
    email_addr: str,
    headless: bool,
    proxy_url: str,
    code_since: float,
) -> dict[str, Any]:
    password = coerce_text(payload.get("password"))
    oauth_state = secrets.token_urlsafe(32)
    oauth_code_verifier = generate_openai_code_verifier()
    oauth_authorize_url = build_openai_oauth_authorize_url(
        oauth_state,
        openai_code_challenge(oauth_code_verifier),
    )
    captured_oauth: dict[str, str] = {}
    otp_request_seen = False
    otp_sent_at = 0.0
    with sync_playwright() as playwright:
        launch_options: dict[str, Any] = {
            "headless": headless,
            "args": ["--no-sandbox"],
        }
        if proxy_url:
            launch_options["proxy"] = playwright_proxy_options(proxy_url)
        browser = playwright.chromium.launch(
            **launch_options,
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 860},
            locale="en-US",
            timezone_id="America/New_York",
        )
        page = context.new_page()

        def remember_oauth_callback(value: str) -> None:
            parsed = urllib.parse.urlparse(value)
            if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}:
                return
            if parsed.port != 1455 or parsed.path != "/auth/callback":
                return
            query = urllib.parse.parse_qs(parsed.query)
            returned_state = first_text(query.get("state", [""])[0])
            if returned_state and returned_state != oauth_state:
                raise RuntimeError("OpenAI OAuth state 校验失败")
            error = first_text(query.get("error", [""])[0], query.get("error_description", [""])[0])
            if error:
                raise RuntimeError(f"OpenAI OAuth 授权失败：{error}")
            code = first_text(query.get("code", [""])[0])
            if code:
                captured_oauth["code"] = code

        def on_oauth_request(request: Any) -> None:
            try:
                remember_oauth_callback(request.url)
            except Exception:
                pass

        def on_login_response(response: Any) -> None:
            nonlocal otp_request_seen, otp_sent_at
            try:
                url = response.url
                if "/email-otp/" in url or "/passwordless/send-otp" in url:
                    otp_request_seen = True
                    if int(response.status) < 400:
                        otp_sent_at = time.time() - 2
                        append_login_log(job_id, f"OpenAI 已返回发送验证码请求：HTTP {response.status}", "info", "send_code")
                    else:
                        append_login_log(job_id, f"发送验证码请求返回 HTTP {response.status}", "warning", "send_code")
            except Exception:
                pass

        page.on("request", on_oauth_request)
        page.on("response", on_login_response)
        try:
            append_login_log(job_id, "打开 ChatGPT 登录页", "info", "identifier")
            try:
                page.goto(build_chatgpt_login_url(email_addr), wait_until="domcontentloaded", timeout=60000)
            except Exception:
                raise
            page.wait_for_timeout(1500)
            append_login_snapshot_log(job_id, page, "login-page-loaded")
            login_input_selectors = [
                "input[type=email]",
                "input[name=username]",
                "input[name=email]",
                "input#username",
                "input[autocomplete=username]",
                "input[type=text]",
            ]
            if not captured_oauth.get("code"):
                append_login_log(job_id, "等待 OpenAI 登录页加载或安全验证通过", "info", "security_check")
                wait_for_openai_login_ready(page, login_input_selectors, timeout=90000, job_id=job_id)

            if not captured_oauth.get("code"):
                append_login_log(job_id, "提交邮箱", "info", "identifier")
                email_selector = first_visible_selector(page, login_input_selectors, timeout=45000)
                email_input = page.locator(email_selector).first
                email_input.click(timeout=10000)
                try:
                    email_input.fill(email_addr, timeout=10000)
                except Exception:
                    page.keyboard.press("Control+A")
                    page.keyboard.type(email_addr, delay=35)
                page.wait_for_timeout(400)
                click_first_available(page, [
                    "button[type=submit]",
                    "button:has-text('Continue')",
                    "button:has-text('继续')",
                    "button:has-text('下一步')",
                    "button:has-text('Log in')",
                    "button:has-text('登录')",
                ])
                page.wait_for_timeout(1800)
                remember_oauth_callback(coerce_text(getattr(page, "url", "")))
                append_login_snapshot_log(job_id, page, "after-email-submit")
                raise_if_playwright_auth_blocked(page)

            code_selectors = [
                "input[autocomplete='one-time-code']",
                "input[name*='code' i]",
                "input[id*='code' i]",
                "input[placeholder*='code' i]",
                "input[inputmode='numeric']",
                "input[type='tel']",
                "input[type='text'][maxlength='6']",
            ]
            password_selectors = [
                "input[type=password]",
                "input[name=password]",
                "input#password",
                "input[autocomplete=current-password]",
            ]
            email_code_actions = [
                "button:has-text('Email code')",
                "button:has-text('Use email')",
                "button:has-text('Send code')",
                "button:has-text('Continue with email')",
                "button:has-text('Try another method')",
                "button:has-text('Use email code')",
                "button:has-text('Email me a code')",
                "button:has-text('Send email code')",
                "a:has-text('Email code')",
                "a:has-text('Use email')",
                "a:has-text('Use email code')",
                "a:has-text('Send code')",
                "button:has-text('邮箱验证码')",
                "button:has-text('发送验证码')",
                "button:has-text('使用邮箱')",
                "a:has-text('邮箱验证码')",
                "a:has-text('发送验证码')",
                "a:has-text('使用邮箱')",
                "text=/email code/i",
                "text=/send.*code/i",
                "text=/use.*email/i",
            ]

            code_selector = "" if captured_oauth.get("code") else optional_visible_selector(page, code_selectors, timeout=8000)
            if password and not code_selector and not captured_oauth.get("code"):
                append_login_log(job_id, "提交密码", "info", "password")
                password_selector = first_visible_selector(page, password_selectors, timeout=45000)
                page.fill(password_selector, password)
                click_first_available(page, [
                    "button[type=submit]",
                    "button:has-text('Continue')",
                    "button:has-text('Log in')",
                    "button:has-text('登录')",
                    "button:has-text('继续')",
                ])
                page.wait_for_timeout(2500)
                remember_oauth_callback(coerce_text(getattr(page, "url", "")))
            elif not password and not code_selector and not captured_oauth.get("code"):
                password_selector = optional_visible_selector(page, password_selectors, timeout=1500)
                if password_selector:
                    append_login_log(job_id, "页面要求密码，尝试切换邮箱验证码", "warning", "send_code")
                    if wait_and_click_first_available(page, email_code_actions, timeout=10000, fallback_enter=False):
                        append_login_log(job_id, "已点击发送邮箱验证码", "info", "send_code")
                else:
                    append_login_log(job_id, "邮箱已提交，查找发送验证码入口", "info", "send_code")
                    if wait_and_click_first_available(page, email_code_actions, timeout=10000, fallback_enter=False):
                        append_login_log(job_id, "已点击发送邮箱验证码", "info", "send_code")
                    else:
                        append_login_log(job_id, "未看到单独发送验证码按钮，等待验证码输入框", "info", "send_code")
            page.wait_for_timeout(2500)
            remember_oauth_callback(coerce_text(getattr(page, "url", "")))
            append_login_snapshot_log(job_id, page, "before-code-detect")
            if not captured_oauth.get("code"):
                raise_if_playwright_auth_blocked(page)

            append_login_log(job_id, "等待页面进入邮箱验证码步骤", "info", "waiting_code")
            if not code_selector:
                code_selector = "" if captured_oauth.get("code") else optional_visible_selector(page, code_selectors, timeout=10000 if password else 60000)
            if not code_selector and not password and not captured_oauth.get("code") and optional_visible_selector(page, password_selectors, timeout=1000):
                append_login_log(job_id, "页面仍在要求密码，继续尝试切换邮箱验证码", "warning", "send_code")
                if wait_and_click_first_available(page, email_code_actions, timeout=10000, fallback_enter=False):
                    append_login_log(job_id, "已再次点击发送邮箱验证码", "info", "send_code")
                code_selector = optional_visible_selector(page, code_selectors, timeout=45000)
            if not password and not code_selector and not captured_oauth.get("code"):
                append_login_snapshot_log(job_id, page, "no-code-page", "warning")
                hint = playwright_page_hint(page)
                raise RuntimeError(f"Playwright 没有进入邮箱验证码页，无法继续无密码登录。当前页面提示：{hint}")
            if code_selector:
                if otp_sent_at:
                    code_since = otp_sent_at
                elif not otp_request_seen:
                    append_login_log(job_id, "已出现验证码输入框，但没有捕捉到发码接口；仍将尝试查收邮箱", "warning", "send_code")
                append_login_log(job_id, "正在查收邮箱验证码", "warning", "waiting_code")
                code = fetch_login_verification_code(payload, since=code_since, attempts=20, delay=5)
                if not code:
                    raise RuntimeError("没有从本地邮箱凭证里收到验证码")
                append_login_log(job_id, "已取到验证码，自动提交", "info", "verify_code")
                fill_login_code(page, code_selector, code)
                click_first_available(page, [
                    "button[type=submit]",
                    "button:has-text('Continue')",
                    "button:has-text('Verify')",
                    "button:has-text('验证')",
                    "button:has-text('继续')",
                ])
                page.wait_for_timeout(3000)
                remember_oauth_callback(coerce_text(getattr(page, "url", "")))

            if not captured_oauth.get("code"):
                append_login_log(job_id, "确认 ChatGPT 已登录，准备打开 OAuth 授权页", "info", "oauth")
                if not wait_for_chatgpt_logged_in(page, timeout=90000):
                    hint = playwright_page_hint(page)
                    raise RuntimeError(f"验证码提交后没有进入 ChatGPT 登录态，无法继续 OAuth 授权。当前页面提示：{hint}")
                append_login_log(job_id, "打开 OpenAI OAuth 授权页获取 RT", "info", "oauth")
                try:
                    page.goto(oauth_authorize_url, wait_until="domcontentloaded", timeout=60000)
                except Exception as exc:
                    remember_oauth_callback(coerce_text(getattr(page, "url", "")))
                    message = str(exc)
                    if not captured_oauth.get("code") and "ERR_CONNECTION_REFUSED" not in message and OPENAI_OAUTH_REDIRECT_URI not in message:
                        raise
                page.wait_for_timeout(1500)
                remember_oauth_callback(coerce_text(getattr(page, "url", "")))

            append_login_log(job_id, "换取 OpenAI OAuth refresh_token", "info", "oauth")
            oauth_payload = fetch_openai_oauth_from_captured_code(
                captured_oauth,
                oauth_code_verifier,
                page,
                proxy_url=proxy_url,
            )
            session: dict[str, Any] = {}
            try:
                append_login_log(job_id, "读取 ChatGPT Session", "info", "session")
                session = read_playwright_session(context)
            except Exception as exc:
                append_login_log(job_id, f"ChatGPT Session 暂不可读，使用 OAuth token 继续转换：{str(exc)[:180]}", "warning", "session")
            session = merge_session_with_oauth(session, oauth_payload)
            if not first_text(session.get("email"), session.get("user", {}).get("email") if isinstance(session.get("user"), dict) else ""):
                session["email"] = email_addr
                session["user"] = {**(session.get("user") if isinstance(session.get("user"), dict) else {}), "email": email_addr}
            return session
        except PlaywrightTimeoutError as exc:
            try:
                append_login_snapshot_log(job_id, page, "playwright-timeout", "warning")
            except Exception:
                pass
            raise RuntimeError(f"登录页面等待超时：{exc}") from exc
        except Exception:
            try:
                append_login_snapshot_log(job_id, page, "playwright-error", "warning")
            except Exception:
                pass
            raise
        finally:
            try:
                page.remove_listener("request", on_oauth_request)
            except Exception:
                pass
            try:
                page.remove_listener("response", on_login_response)
            except Exception:
                pass
            context.close()
            browser.close()


def first_visible_selector(page: Any, selectors: list[str], *, timeout: int = 30000) -> str:
    deadline = time.monotonic() + (timeout / 1000)
    last_error = ""
    while time.monotonic() < deadline:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if locator.count() and locator.is_visible(timeout=500):
                    return selector
            except Exception as exc:
                last_error = str(exc)
        time.sleep(0.35)
    body_text = ""
    try:
        body_text = page.locator("body").inner_text(timeout=2000)
    except Exception:
        pass
    hint = strip_html(body_text).strip().replace("\n", " ")[:220]
    if hint:
        lowered_hint = hint.lower()
        if is_openai_security_verification_text(lowered_hint):
            raise openai_turnstile_error(hint)
        raise RuntimeError(f"登录页没有出现可填写输入框，页面提示：{hint}")
    raise RuntimeError(f"登录页没有出现可填写输入框。{last_error[:160]}")


def optional_visible_selector(page: Any, selectors: list[str], *, timeout: int = 30000) -> str:
    try:
        return first_visible_selector(page, selectors, timeout=timeout)
    except RuntimeError:
        return ""


def playwright_page_hint(page: Any) -> str:
    try:
        text = page.locator("body").inner_text(timeout=3000)
    except Exception:
        text = ""
    hint = strip_html(text).strip().replace("\n", " ")
    return hint[:260] or coerce_text(getattr(page, "url", ""))


def login_page_snapshot(page: Any) -> dict[str, Any]:
    try:
        controls = page.locator("input,button,a").evaluate_all(
            """els => els.slice(0, 80).map((el, index) => ({
                index,
                tag: el.tagName,
                type: el.getAttribute('type') || '',
                name: el.getAttribute('name') || '',
                id: el.id || '',
                text: (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().slice(0, 80),
                value: (el.value || '').slice(0, 80),
                disabled: !!el.disabled,
                visible: !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
            }))"""
        )
    except Exception as exc:
        controls = [{"error": str(exc)[:180]}]
    try:
        title = page.title(timeout=2000)
    except Exception:
        title = ""
    try:
        has_turnstile = page.locator("input[name='cf-turnstile-response'], iframe[src*='turnstile'], iframe[src*='challenges.cloudflare.com']").count() > 0
    except Exception:
        has_turnstile = False
    try:
        has_email_input = page.locator("input[type=email], input[name=username], input[name=email], input#username, input[autocomplete=username]").count() > 0
    except Exception:
        has_email_input = False
    try:
        has_code_input = page.locator("input[autocomplete='one-time-code'], input[name*='code' i], input[id*='code' i], input[inputmode='numeric']").count() > 0
    except Exception:
        has_code_input = False
    return {
        "url": coerce_text(getattr(page, "url", "")),
        "title": coerce_text(title),
        "hint": playwright_page_hint(page),
        "has_turnstile": bool(has_turnstile),
        "has_email_input": bool(has_email_input),
        "has_code_input": bool(has_code_input),
        "controls": controls,
    }


def save_login_debug_snapshot(page: Any, job_id: str, label: str) -> dict[str, str]:
    LOGIN_DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    safe_label = re.sub(r"[^a-zA-Z0-9_-]+", "-", label).strip("-") or "snapshot"
    stem = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{job_id[:10]}-{safe_label}"
    png_path = LOGIN_DEBUG_DIR / f"{stem}.png"
    json_path = LOGIN_DEBUG_DIR / f"{stem}.json"
    snapshot = login_page_snapshot(page)
    try:
        page.screenshot(path=str(png_path), full_page=True, timeout=10000)
    except Exception as exc:
        snapshot["screenshot_error"] = str(exc)[:300]
    json_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "screenshot": str(png_path),
        "json": str(json_path),
        "screenshot_url": f"/login-debug/{png_path.name}",
        "json_url": f"/login-debug/{json_path.name}",
        "url": coerce_text(snapshot.get("url")),
        "hint": coerce_text(snapshot.get("hint")),
    }


def append_login_snapshot_log(job_id: str, page: Any, label: str, level: str = "info") -> None:
    try:
        snapshot = save_login_debug_snapshot(page, job_id, label)
        message = f"页面快照[{label}] URL={snapshot['url']} 提示={snapshot['hint'][:180]} 截图={snapshot['screenshot_url']}"
        append_login_log(job_id, message, level, "snapshot")
        with LOGIN_JOBS_LOCK:
            job = LOGIN_JOBS.get(job_id)
            if job and job.get("logs"):
                job["logs"][-1]["snapshot_url"] = snapshot["screenshot_url"]
                job["logs"][-1]["snapshot_json_url"] = snapshot["json_url"]
                job["logs"][-1]["page_url"] = snapshot["url"]
                job["logs"][-1]["snapshot_file"] = snapshot["screenshot"]
    except Exception as exc:
        append_login_log(job_id, f"页面快照保存失败[{label}]：{str(exc)[:180]}", "warning", "snapshot")


def is_openai_security_verification_text(value: str) -> bool:
    lowered = coerce_text(value).lower()
    return any(
        marker in lowered
        for marker in [
            "performing security verification",
            "security service to protect against malicious bots",
            "this page is displayed while the website verifies",
            "ray id:",
            "just a moment",
        ]
    )


def openai_security_verification_message(hint: str) -> str:
    raise openai_turnstile_error(hint)


def wait_for_openai_login_ready(
    page: Any,
    selectors: list[str],
    *,
    timeout: int = 90000,
    job_id: str = "",
) -> None:
    deadline = time.monotonic() + (timeout / 1000)
    last_hint = ""
    next_log_at = time.monotonic()
    while time.monotonic() < deadline:
        try:
            if page.locator("input[name='cf-turnstile-response'], iframe[src*='turnstile'], iframe[src*='challenges.cloudflare.com']").count() > 0:
                if job_id:
                    append_login_snapshot_log(job_id, page, "turnstile-challenge", "warning")
                raise openai_turnstile_error("页面出现 Cloudflare Turnstile 组件，还没有发送邮箱验证码")
        except LoginFlowError:
            raise
        except Exception:
            pass
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if locator.count() and locator.is_visible(timeout=500):
                    if job_id:
                        append_login_log(job_id, "登录页已可输入邮箱", "info", "login_ready")
                    return
            except Exception:
                pass
        hint = playwright_page_hint(page)
        if hint:
            last_hint = hint
            if hint.startswith("http"):
                if job_id and time.monotonic() >= next_log_at:
                    append_login_log(job_id, f"登录页仍在加载，当前 URL：{hint[:180]}", "info", "login_loading")
                    next_log_at = time.monotonic() + 10
                page.wait_for_timeout(1500)
                continue
            if not is_openai_security_verification_text(hint):
                if job_id and time.monotonic() >= next_log_at:
                    append_login_log(job_id, f"登录页已有内容但未出现输入框：{hint[:180]}", "warning", "login_loading")
                    next_log_at = time.monotonic() + 10
                page.wait_for_timeout(1500)
                continue
            if job_id and time.monotonic() >= next_log_at:
                append_login_log(job_id, "等待 OpenAI 安全验证通过，还未发送邮箱验证码", "warning", "security_check")
                next_log_at = time.monotonic() + 10
        page.wait_for_timeout(1500)
    if last_hint and is_openai_security_verification_text(last_hint):
        if job_id:
            append_login_snapshot_log(job_id, page, "security-verification-timeout", "warning")
        raise openai_turnstile_error(last_hint)
    if last_hint:
        raise RuntimeError(f"OpenAI 登录页没有渲染出邮箱输入框，还没有发送验证码。当前页面提示：{last_hint[:220]}")
    raise RuntimeError("OpenAI 登录页没有渲染出邮箱输入框，还没有发送验证码。")


def fill_login_code(page: Any, selector: str, code: str) -> None:
    locator = page.locator(selector)
    visible_inputs = []
    try:
        count = locator.count()
    except Exception:
        count = 0
    for index in range(min(count, 12)):
        item = locator.nth(index)
        try:
            if item.is_visible(timeout=500):
                visible_inputs.append(item)
        except Exception:
            continue
    if len(visible_inputs) >= min(len(code), 4):
        for item, char in zip(visible_inputs, code):
            item.fill(char)
        return
    page.fill(selector, code)


def wait_for_chatgpt_logged_in(page: Any, *, timeout: int = 90000) -> bool:
    deadline = time.monotonic() + (timeout / 1000)
    while time.monotonic() < deadline:
        current_url = coerce_text(getattr(page, "url", ""))
        if (
            "chatgpt.com" in current_url
            and "/auth/login" not in current_url
            and "/api/auth/error" not in current_url
        ):
            return True
        try:
            text = page.locator("body").inner_text(timeout=1000).lower()
        except Exception:
            text = ""
        if any(marker in text for marker in ["message chatgpt", "new chat", "what can i help with", "有什么可以帮"]):
            return True
        page.wait_for_timeout(1000)
    return False


def build_playwright_login_url() -> str:
    return CHATGPT_LOGIN_URL


def raise_if_playwright_auth_blocked(page: Any) -> None:
    current_url = coerce_text(getattr(page, "url", ""))
    hint = playwright_page_hint(page)
    lowered_hint = hint.lower()
    if any(
        marker in lowered_hint
        for marker in [
            "operation timed out",
            "unexpected token '<'",
            "cloudflare",
            "cf-ray",
            "糟糕",
        ]
    ):
        if is_openai_security_verification_text(hint):
            raise openai_turnstile_error(hint or current_url)
        raise RuntimeError(
            "OpenAI 登录邮箱提交接口被当前 VPS/代理出口风控拦截，未进入邮箱验证码页。"
            "这不是邮箱收件失败，也不是临时邮箱 JWT 问题；请更换能通过 auth.openai.com 的干净代理或出口后重试。"
            f"当前页面提示：{hint[:220]}"
        )
    if "/api/auth/error" in current_url:
        raise RuntimeError(
            "ChatGPT 登录入口进入 /api/auth/error。当前 VPS 或代理出口被 OpenAI/Cloudflare 风控拦截，"
            "还没有进入邮箱验证码阶段；请更换干净出口或使用可通过挑战的登录环境。"
        )
    lowered_url = current_url.lower()
    if any(marker in lowered_url for marker in ["challenge", "turnstile", "captcha"]):
        raise RuntimeError(
            "ChatGPT 登录入口出现人机验证/挑战页。当前自动刷新不能继续；请更换稳定代理或干净出口。"
        )
    try:
        has_turnstile = page.locator("input[name='cf-turnstile-response'], iframe[src*='turnstile']").count() > 0
    except Exception:
        has_turnstile = False
    if has_turnstile:
        raise openai_turnstile_error(playwright_page_hint(page) or current_url)


def read_playwright_session(context: Any) -> dict[str, Any]:
    response = context.request.get(
        "https://chatgpt.com/api/auth/session",
        headers={"Accept": "application/json"},
        timeout=60000,
    )
    content = response.text()
    try:
        session = json.loads(content)
    except Exception as exc:
        hint = html_challenge_hint(content) or strip_html(content).strip().replace("\n", " ")[:260]
        raise RuntimeError(f"Session 接口没有返回 JSON：HTTP {response.status} - {hint}") from exc
    if not isinstance(session, dict) or not first_text(session.get("accessToken"), session.get("access_token")):
        raise RuntimeError("Session 接口没有返回有效 accessToken")
    return session


def fetch_openai_oauth_with_playwright(page: Any, *, proxy_url: str = "") -> dict[str, Any]:
    state = secrets.token_urlsafe(32)
    code_verifier = generate_openai_code_verifier()
    authorize_url = build_openai_oauth_authorize_url(state, openai_code_challenge(code_verifier))
    captured: dict[str, str] = {}

    def remember_callback(value: str) -> None:
        parsed = urllib.parse.urlparse(value)
        if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}:
            return
        if parsed.port != 1455 or parsed.path != "/auth/callback":
            return
        query = urllib.parse.parse_qs(parsed.query)
        returned_state = first_text(query.get("state", [""])[0])
        if returned_state and returned_state != state:
            raise RuntimeError("OpenAI OAuth state 校验失败")
        error = first_text(query.get("error", [""])[0], query.get("error_description", [""])[0])
        if error:
            raise RuntimeError(f"OpenAI OAuth 授权失败：{error}")
        code = first_text(query.get("code", [""])[0])
        if code:
            captured["code"] = code

    def on_request(request: Any) -> None:
        try:
            remember_callback(request.url)
        except Exception:
            pass

    page.on("request", on_request)
    try:
        try:
            page.goto(authorize_url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:
            remember_callback(coerce_text(getattr(page, "url", "")))
            message = str(exc)
            if not captured.get("code") and "ERR_CONNECTION_REFUSED" not in message and OPENAI_OAUTH_REDIRECT_URI not in message:
                raise
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not captured.get("code"):
            remember_callback(coerce_text(getattr(page, "url", "")))
            if captured.get("code"):
                break
            page.wait_for_timeout(500)
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass

    code = captured.get("code")
    if not code:
        hint = playwright_page_hint(page)
        raise RuntimeError(f"已登录 ChatGPT，但没有拿到 OpenAI OAuth authorization code。当前页面：{hint}")

    status, data, raw = exchange_openai_oauth_code(code, code_verifier, proxy_url=proxy_url)
    if status != 200:
        compact = protocol_compact_error(data) or raw[:260]
        raise RuntimeError(f"OpenAI OAuth token exchange 失败：HTTP {status} - {compact}")
    if not coerce_text(data.get("refresh_token")):
        raise RuntimeError("OpenAI OAuth token exchange 成功，但返回里没有 refresh_token")
    if not coerce_text(data.get("access_token")):
        raise RuntimeError("OpenAI OAuth token exchange 成功，但返回里没有 access_token")
    return data


def fetch_openai_oauth_from_captured_code(
    captured: dict[str, str],
    code_verifier: str,
    page: Any,
    *,
    proxy_url: str = "",
) -> dict[str, Any]:
    code = coerce_text(captured.get("code"))
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline and not code:
        current_url = coerce_text(getattr(page, "url", ""))
        parsed = urllib.parse.urlparse(current_url)
        if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"} and parsed.port == 1455 and parsed.path == "/auth/callback":
            query = urllib.parse.parse_qs(parsed.query)
            error = first_text(query.get("error", [""])[0], query.get("error_description", [""])[0])
            if error:
                raise RuntimeError(f"OpenAI OAuth 授权失败：{error}")
            code = first_text(query.get("code", [""])[0])
            if code:
                captured["code"] = code
                break
        page.wait_for_timeout(500)
        code = coerce_text(captured.get("code"))
    if not code:
        hint = playwright_page_hint(page)
        raise RuntimeError(f"没有拿到 OpenAI OAuth authorization code。当前页面：{hint}")

    status, data, raw = exchange_openai_oauth_code(code, code_verifier, proxy_url=proxy_url)
    if status != 200:
        compact = protocol_compact_error(data) or raw[:260]
        raise RuntimeError(f"OpenAI OAuth token exchange 失败：HTTP {status} - {compact}")
    if not coerce_text(data.get("refresh_token")):
        raise RuntimeError("OpenAI OAuth token exchange 成功，但返回里没有 refresh_token")
    if not coerce_text(data.get("access_token")):
        raise RuntimeError("OpenAI OAuth token exchange 成功，但返回里没有 access_token")
    return data


def merge_session_with_oauth(session: dict[str, Any], oauth_payload: dict[str, Any]) -> dict[str, Any]:
    merged = dict(session or {})
    merged["access_token"] = coerce_text(oauth_payload.get("access_token")) or first_text(
        session.get("access_token"),
        session.get("accessToken"),
    )
    merged["accessToken"] = merged["access_token"]
    merged["refresh_token"] = coerce_text(oauth_payload.get("refresh_token"))
    merged["refreshToken"] = merged["refresh_token"]
    merged["id_token"] = coerce_text(oauth_payload.get("id_token")) or first_text(
        session.get("id_token"),
        session.get("idToken"),
    )
    if merged["id_token"]:
        merged["idToken"] = merged["id_token"]
    if oauth_payload.get("expires_in"):
        try:
            expires_at = datetime.fromtimestamp(
                time.time() + int(oauth_payload["expires_in"]),
                timezone.utc,
            ).isoformat(timespec="seconds")
            merged["expires_at"] = expires_at
            merged["expires"] = expires_at
        except Exception:
            pass
    merged["oauth_token_type"] = coerce_text(oauth_payload.get("token_type"))
    merged["oauth_scope"] = coerce_text(oauth_payload.get("scope"))
    return merged


def click_first_available(page: Any, selectors: list[str], *, fallback_enter: bool = True) -> bool:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() and locator.is_visible(timeout=1200):
                locator.click(timeout=5000, no_wait_after=True)
                return True
        except Exception:
            continue
    if fallback_enter:
        page.keyboard.press("Enter")
        return True
    return False


def wait_and_click_first_available(page: Any, selectors: list[str], *, timeout: int = 10000, fallback_enter: bool = False) -> bool:
    deadline = time.monotonic() + (timeout / 1000)
    while time.monotonic() < deadline:
        if click_first_available(page, selectors, fallback_enter=False):
            return True
        page.wait_for_timeout(500)
    if fallback_enter:
        page.keyboard.press("Enter")
        return True
    return False


def fetch_registration_verification_link(payload: dict[str, Any], *, since: float = 0, attempts: int = 15, delay: float = 6) -> str:
    """自动从收件箱获取 OpenAI 注册验证邮件并解析出验证链接"""
    import secrets
    pattern = re.compile(r'https://[a-zA-Z0-9.-]*openai\.com/[^\s"\'<>]*email-verification[^\s"\'<>]*')
    for _ in range(max(1, attempts)):
        try:
            data = fetch_transient_client_mail({
                "source": "all",
                "provider": "auto",
                "sender_filter": "openai",
                "limit": payload.get("limit", 20),
                "emails": [payload.get("email", "")],
                "accounts": payload.get("accounts", []),
                "temp_addresses": payload.get("temp_addresses", []),
                "generic_accounts": payload.get("generic_accounts", []),
            })
            messages = data.get("messages") or []
            sorted_messages = sorted(messages, key=message_sort_value, reverse=True)
            for msg in sorted_messages:
                received_at = coerce_text(msg.get("received_at"))
                if since and received_at:
                    parsed = parse_message_datetime(received_at)
                    if parsed and parsed.timestamp() + 30 < since:
                        continue
                
                body_content = coerce_text(msg.get("html") or msg.get("body") or "")
                match = pattern.search(body_content)
                if match:
                    link = match.group(0)
                    link = link.replace("&amp;", "&")
                    return link
        except Exception:
            pass
        time.sleep(delay)
    return ""


def run_chatgpt_signup_with_playwright(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise RuntimeError(
            "VPS 还没安装 Playwright/Chromium，不能进行自动化注册。"
            "安装：python3 -m pip install playwright && python3 -m playwright install chromium"
        ) from exc

    import secrets
    email_addr = coerce_text(payload.get("email"))
    password = coerce_text(payload.get("password"))
    if not email_addr:
        raise RuntimeError("一键注册需要邮箱账号")
    if not password:
        # 自动生成随机强密码
        password = secrets.token_urlsafe(10) + "aA1!"

    headless = str(payload.get("headless", "1")).lower() not in {"0", "false", "no"}
    proxy_url = request_proxy_url(payload)
    code_since = time.time()

    with sync_playwright() as playwright:
        launch_options: dict[str, Any] = {
            "headless": headless,
            "args": ["--no-sandbox"],
        }
        if proxy_url:
            launch_options["proxy"] = playwright_proxy_options(proxy_url)
        browser = playwright.chromium.launch(**launch_options)
        context = browser.new_context(
            viewport={"width": 1280, "height": 860},
            user_agent=DEFAULT_HTTP_HEADERS["User-Agent"],
            locale="zh-CN",
        )
        page = context.new_page()
        try:
            append_login_log(job_id, "打开 ChatGPT 注册页", "info", "signup_start")
            page.goto("https://chatgpt.com/auth/signup", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1500)

            append_login_log(job_id, f"填入注册邮箱: {email_addr}", "info", "email_input")
            email_selector = first_visible_selector(page, [
                "input[type=email]",
                "input[name=username]",
                "input[name=email]",
                "input#username",
                "input[autocomplete=username]",
                "input[type=text]",
            ], timeout=45000)
            page.fill(email_selector, email_addr)
            
            click_first_available(page, [
                "button[type=submit]",
                "button:has-text('Continue')",
                "button:has-text('继续')",
                "button:has-text('下一步')",
            ])
            page.wait_for_timeout(2000)

            append_login_log(job_id, "设置并提交密码", "info", "password_input")
            password_selector = first_visible_selector(page, [
                "input[type=password]",
                "input[name=password]",
                "input#password",
                "input[autocomplete=new-password]",
            ], timeout=45000)
            page.fill(password_selector, password)
            
            click_first_available(page, [
                "button[type=submit]",
                "button:has-text('Continue')",
                "button:has-text('继续')",
            ])
            page.wait_for_timeout(3000)

            append_login_log(job_id, "等待注册确认邮件...", "warning", "waiting_email")
            verification_link = fetch_registration_verification_link(payload, since=code_since)
            if not verification_link:
                raise RuntimeError("超时未收到注册确认邮件，请检查邮箱是否能正常收件")
            
            append_login_log(job_id, "收到确认邮件，正在打开验证链接", "info", "email_verified")
            page.goto(verification_link, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            # 完善个人资料
            try:
                first_name_sel = "input[name='firstName'], input[placeholder*='First' i]"
                page.wait_for_selector(first_name_sel, timeout=10000)
                append_login_log(job_id, "正在完善个人基本信息...", "info", "profile_input")
                page.fill(first_name_sel, "Aiden")
                page.fill("input[name='lastName'], input[placeholder*='Last' i]", "Smith")
                
                birthday_sel = "input[name='birthday'], input[placeholder*='Birthday' i], input[type='date']"
                if page.locator(birthday_sel).count():
                    page.fill(birthday_sel, "1995-05-15")
                
                click_first_available(page, [
                    "button[type=submit]",
                    "button:has-text('Agree')",
                    "button:has-text('Continue')",
                    "button:has-text('继续')",
                    "button:has-text('同意')",
                ])
                page.wait_for_timeout(3000)
            except Exception:
                pass

            # 检测是否强制要求手机号接码
            phone_sel = "input[type='tel'], input[placeholder*='phone' i], input[name*='phone' i]"
            if page.locator(phone_sel).count() and page.locator(phone_sel).first.is_visible():
                append_login_log(job_id, "需要手机验证，已按失败处理。", "error", "phone_verification_required")
                raise RuntimeError("需要手机验证，已按失败处理。")

            append_login_log(job_id, "读取注册成功后的会话...", "info", "fetch_session")
            page.goto("https://chatgpt.com/api/auth/session", wait_until="networkidle", timeout=60000)
            content = page.locator("body").inner_text(timeout=15000)
            session = json.loads(content)
            if not isinstance(session, dict) or not session.get("accessToken"):
                raise RuntimeError("注册成功但未能自动获取 accessToken 会话")
            
            append_login_log(job_id, "换取 OpenAI OAuth refresh_token", "info", "oauth")
            oauth_payload = fetch_openai_oauth_with_playwright(page, proxy_url=proxy_url)
            session = merge_session_with_oauth(session, oauth_payload)
            session["registration_password"] = password
            return session
        except PlaywrightTimeoutError as exc:
            raise RuntimeError(f"注册页面操作超时：{exc}") from exc
        finally:
            context.close()
            browser.close()


def run_cpa_login_job(job_id: str, payload: dict[str, Any]) -> None:
    set_login_job_status(job_id, "running")
    append_login_log(job_id, "任务启动", "info", "start")
    try:
        session_payload = payload.get("session_json") if isinstance(payload.get("session_json"), dict) else None
        if session_payload:
            append_login_log(job_id, "使用传入 Session JSON 转换 CPA", "info", "session")
        elif payload.get("mode") == "signup":
            raise RuntimeError("当前凭证刷新只走已有账号协议登录；注册新账号不是这条刷新链路。")
        else:
            proxy_url = require_login_proxy_url(payload)
            proxy_label = "已启用代理" if proxy_url else "未启用代理"
            append_login_log(job_id, f"使用 CPA OAuth 协议登录（{proxy_label}）", "info", "strategy")
            proxy_session = coerce_text(payload.get("proxy_session") or payload.get("proxySession") or payload.get("job_id") or payload.get("jobId"))
            if proxy_session:
                append_login_log(job_id, f"本轮代理粘性会话：{proxy_session[-8:]}", "info", "egress")
            try:
                trace = probe_egress_trace(proxy_url)
                ip = trace.get("ip") or "-"
                loc = trace.get("loc") or "-"
                colo = trace.get("colo") or "-"
                append_login_log(job_id, f"当前后端出口：ip={ip}，地区={loc}，节点={colo}（{proxy_label}）", "info", "egress")
                try:
                    time.sleep(0.8)
                    confirm_trace = probe_egress_trace(proxy_url)
                    confirm_ip = confirm_trace.get("ip") or ""
                    if confirm_ip and ip != "-" and confirm_ip != ip:
                        raise LoginFlowError(
                            f"代理出口不稳定：同一账号会话检测到 {ip} -> {confirm_ip}",
                            code="proxy_ip_unstable",
                            hint="同一个账号的一轮 OAuth 需要稳定出口。已在发码前停止，请换一个新的代理 session 后重试。",
                            retryable=True,
                        )
                except Exception as confirm_exc:
                    if isinstance(confirm_exc, LoginFlowError):
                        raise
                    raise LoginFlowError(
                        f"代理出口复检失败：{str(confirm_exc)[:140]}",
                        code="proxy_ip_unstable",
                        hint="同一个账号的一轮 OAuth 需要稳定出口。已在发码前停止，请换一个新的代理 session 后重试。",
                        retryable=True,
                    ) from confirm_exc
            except Exception as exc:
                if isinstance(exc, LoginFlowError):
                    raise
                append_login_log(job_id, f"出口探测失败：{str(exc)[:180]}", "warning", "egress")
            session_payload = run_chatgpt_login_with_protocol(job_id, {**payload, "login_strategy": "protocol"})
        auth_file = session_to_cpa_auth(
            session_payload,
            payload.get("row") if isinstance(payload.get("row"), dict) else {},
            require_refresh_token=not bool(payload.get("session_json")) and not bool(session_payload.get("cpa_callback_only")),
        )
        append_login_log(job_id, "Session 已转换为 CPA auth", "success", "convert")

        # 保存刷新结果到磁盘
        try:
            workspace_state().append_refresh_result(
                payload.get("_workspace_id", "public"),
                auth_file,
                email=auth_file.get("email") or payload.get("email"),
                job_id=job_id,
            )
            append_login_log(job_id, "已保存登录凭证至服务器", "info", "persist_success")
        except Exception as e:
            append_login_log(job_id, f"持久化凭证失败: {str(e)}", "warning", "persist_failed")

        # 检查是否配置了 CPA，如果配置了，则无论是否 login_only 都上传 CPA
        has_cpa = bool(coerce_text(payload.get("base_url")) and coerce_text(payload.get("management_key")))
        reg_password = session_payload.get("registration_password") if isinstance(session_payload, dict) else None

        if session_payload.get("cpa_callback_only"):
            append_login_log(job_id, "CPA 已通过 OAuth callback 自行更新凭证，跳过本地 auth JSON 覆盖", "success", "done")
            set_login_job_status(job_id, "success", result={
                "success": True,
                "cpa_update": True,
                "auth_file": auth_file,
                "result": {
                    "email": auth_file.get("email"),
                    "name": auth_file.get("name"),
                    "auth_file": auth_file,
                    "action": "cpa_oauth_callback",
                    "message": "CPA OAuth 回调已提交",
                    "ok": True,
                    "cpa_oauth_result": session_payload.get("cpa_oauth_result"),
                },
            })
            return

        if payload.get("login_only") and not has_cpa:
            append_login_log(job_id, "账号登录完成（未配置 CPA，跳过上传）", "success", "done")
            success_result = {
                "success": True,
                "login_only": True,
                "auth_file": auth_file,
                "result": {
                    "email": auth_file.get("email"),
                    "name": auth_file.get("name"),
                    "auth_file": auth_file,
                    "action": "login_success",
                    "message": "登录成功",
                    "ok": True,
                },
            }
            if reg_password:
                success_result["registration_password"] = reg_password
                success_result["result"]["registration_password"] = reg_password
            set_login_job_status(job_id, "success", result=success_result)
            return

        cpa_payload = {
            "base_url": payload.get("base_url"),
            "management_key": payload.get("management_key"),
            "name": payload.get("name") or auth_file.get("email"),
            "auth_file": auth_file,
        }
        append_login_log(job_id, "正在上传凭证至 CPA...", "info", "uploading")
        result = replace_cpa_auth_file(cpa_payload)
        if not result.get("success"):
            raise RuntimeError(result.get("error") or "CPA 上传失败")
        result["auth_file"] = auth_file
        if isinstance(result.get("result"), dict):
            result["result"]["auth_file"] = auth_file
        
        # 记录是否为带 CPA 上传的 login_only
        if payload.get("login_only"):
            result["login_only"] = True
            append_login_log(job_id, "账号登录完成并已自动上传更新 CPA", "success", "done")
        else:
            append_login_log(job_id, "已上传 CPA auth，并完成探测", "success", "upload")
            
        if reg_password:
            result["registration_password"] = reg_password
            if isinstance(result.get("result"), dict):
                result["result"]["registration_password"] = reg_password
        set_login_job_status(job_id, "success", result=result)
    except Exception as exc:
        details = classify_login_exception(exc)
        message = details["message"][:800]
        append_login_log(job_id, message, "error", details.get("code") or "failed")
        if details.get("hint") and details.get("hint") != message:
            append_login_log(job_id, details["hint"], "warning", "hint")
        set_login_job_status(
            job_id,
            "failed",
            error=message,
            error_code=details.get("code"),
            error_hint=details.get("hint"),
            retryable=details.get("retryable", True),
            http_status=details.get("status"),
        )


def start_cpa_login_job(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    email_addr = coerce_text(payload.get("email"))
    if "@" not in email_addr:
        raise RuntimeError("请选择带邮箱的账号")
    require_login_proxy_url(payload)
    login_only = bool(payload.get("login_only") or payload.get("loginOnly"))
    if not login_only and not coerce_text(payload.get("base_url") or payload.get("baseUrl")):
        raise RuntimeError("CPA 地址不能为空")
    if not login_only and not coerce_text(payload.get("management_key") or payload.get("managementKey")):
        raise RuntimeError("CPA 管理密钥不能为空")
    job_id = uuid.uuid4().hex
    payload = dict(payload)
    if coerce_text(payload.get("mode") or "login").lower() != "signup":
        payload.setdefault("force_email_code", True)
        payload.setdefault("email_code_login", True)
        if str(first_text(payload.get("force_email_code"), payload.get("email_code_login"))).lower() in {"1", "true", "yes", "on"}:
            payload["password"] = ""
    payload["_workspace_id"] = normalize_workspace_id(workspace_id)
    payload["login_only"] = login_only
    payload["base_url"] = normalize_cpa_base_url(coerce_text(payload.get("base_url") or payload.get("baseUrl")) or "http://localhost:8317")
    payload["management_key"] = coerce_text(payload.get("management_key") or payload.get("managementKey"))
    payload["job_id"] = job_id
    job = {
        "job_id": job_id,
        "status": "queued",
        "state": "queued",
        "email": email_addr,
        "name": coerce_text(payload.get("name")),
        "logs": [],
        "result": None,
        "error": "",
        "created_at": iso_now(),
        "updated_at": iso_now(),
        "started_at": iso_now(),
        "workspace_id": payload["_workspace_id"],
        "login_only": login_only,
        "site_url": payload.get("base_url") if not login_only or coerce_text(payload.get("base_url")) else "",
    }
    with LOGIN_JOBS_LOCK:
        LOGIN_JOBS[job_id] = job
    try:
        persist_login_job(job)
    except Exception:
        pass
    if payload.pop("_allow_stored_mail_credentials", False):
        summary = hydrate_login_mail_credentials(payload, payload["_workspace_id"])
        if summary.get("added") or summary.get("updated"):
            append_login_log(
                job_id,
                (
                    "邮箱取码凭证已从服务端补齐："
                    f"Outlook {summary.get('microsoft', 0)}，临时邮箱 {summary.get('temp', 0)}，"
                    f"普通邮箱 {summary.get('generic', 0)}"
                ),
                "info",
                "mail_credentials",
            )
    counts = login_mail_credential_counts(payload)
    append_login_log(
        job_id,
        (
            f"邮箱取码凭证：Outlook {counts.get('microsoft', 0)}，"
            f"临时邮箱 {counts.get('temp', 0)}，普通邮箱 {counts.get('generic', 0)}"
        ),
        "info" if counts.get("total", 0) else "warning",
        "mail_credentials",
    )
    thread = threading.Thread(target=run_cpa_login_job, args=(job_id, payload), daemon=True)
    thread.start()
    return {"success": True, "job": login_job_public(job)}


def get_cpa_login_job(job_id: str, workspace_id: str = "") -> dict[str, Any]:
    with LOGIN_JOBS_LOCK:
        job = LOGIN_JOBS.get(job_id)
        if not job:
            raise RuntimeError("登录任务不存在")
        expected_workspace = normalize_workspace_id(workspace_id)
        job_workspace = normalize_workspace_id(job.get("workspace_id"))
        if expected_workspace and job_workspace != expected_workspace:
            raise RuntimeError("登录任务不属于当前工作区")
        return {"success": True, "job": login_job_public(job)}


def login_mail_credential_counts(payload: dict[str, Any]) -> dict[str, int]:
    return MAILBOX_WORKSPACE_SERVICE.login_mail_credential_counts(payload)


def hydrate_login_mail_credentials(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, int]:
    return MAILBOX_WORKSPACE_SERVICE.hydrate_payload_with_workspace_mail_credentials(payload, workspace_id)


def transient_mail_accounts(payload: dict[str, Any]) -> tuple[list[MailAccount], list[str]]:
    return MAIL_FETCH_SERVICE.transient_mail_accounts(payload)


def transient_temp_addresses(payload: dict[str, Any]) -> tuple[list[TempAddress], list[str]]:
    return MAIL_FETCH_SERVICE.transient_temp_addresses(payload)


def transient_generic_accounts(payload: dict[str, Any]) -> tuple[list[GenericMailAccount], list[str]]:
    return MAIL_FETCH_SERVICE.transient_generic_accounts(payload)


def fetch_transient_client_mail(
    payload: dict[str, Any],
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    return MAIL_FETCH_SERVICE.fetch(payload, progress_callback=progress_callback)


def prepare_client_mail_fetch_request(payload: dict[str, Any], workspace_id: str) -> Any:
    workspace = normalize_workspace_id(workspace_id)
    hydrate_login_mail_credentials(payload, workspace)
    prepared = MAIL_FETCH_SERVICE.prepare_request(payload)
    if prepared.total_targets <= 0:
        raise RuntimeError("当前筛选下没有可刷新邮箱")
    return prepared


def persist_prepared_client_mail_fetch(
    workspace_id: str,
    prepared: Any,
    result: dict[str, Any],
) -> dict[str, Any]:
    workspace = normalize_workspace_id(workspace_id)
    MAILBOX_WORKSPACE_SERVICE.merge_fetched_targets_for_workspace(
        workspace,
        accounts=prepared.accounts,
        temp_addresses=prepared.temp_addresses,
        generic_accounts=prepared.generic_accounts,
    )
    return persist_workspace_mail_fetch_result(workspace, result)


def fetch_client_mail(payload: dict[str, Any], workspace_id: str) -> dict[str, Any]:
    prepared = prepare_client_mail_fetch_request(payload, workspace_id)
    result = MAIL_FETCH_SERVICE.fetch_prepared(prepared)
    return persist_prepared_client_mail_fetch(workspace_id, prepared, result)


def mail_fetch_job_public(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": job.get("job_id"),
        "status": job.get("status"),
        "workspace_id": job.get("workspace_id"),
        "created_at": job.get("created_at", ""),
        "updated_at": job.get("updated_at", ""),
        "finished_at": job.get("finished_at", ""),
        "total": int(job.get("total") or 0),
        "processed": int(job.get("processed") or 0),
        "current_email": coerce_text(job.get("current_email")),
        "result": job.get("result"),
        "error": job.get("error", ""),
    }


def set_mail_fetch_job(job_id: str, **updates: Any) -> None:
    with MAIL_FETCH_JOBS_LOCK:
        job = MAIL_FETCH_JOBS.get(job_id)
        if not job:
            return
        job.update(updates)
        job["updated_at"] = iso_now()
        if job.get("status") in {"success", "failed"} and not job.get("finished_at"):
            job["finished_at"] = job["updated_at"]


def trim_mail_fetch_jobs() -> None:
    with MAIL_FETCH_JOBS_LOCK:
        if len(MAIL_FETCH_JOBS) <= MAIL_FETCH_JOB_LIMIT:
            return
        ordered = sorted(
            MAIL_FETCH_JOBS.values(),
            key=lambda item: coerce_text(item.get("updated_at") or item.get("created_at")),
        )
        for job in ordered[:max(0, len(MAIL_FETCH_JOBS) - MAIL_FETCH_JOB_LIMIT)]:
            MAIL_FETCH_JOBS.pop(coerce_text(job.get("job_id")), None)


def run_client_mail_fetch_job(job_id: str, payload: dict[str, Any], workspace_id: str) -> None:
    try:
        workspace = normalize_workspace_id(workspace_id)
        prepared = payload.get("_prepared_mail_fetch_request")
        if prepared is not None:
            result = MAIL_FETCH_SERVICE.fetch_prepared(prepared, progress_callback=lambda progress: set_mail_fetch_job(job_id, **progress))
        else:
            result = fetch_transient_client_mail(payload, progress_callback=lambda progress: set_mail_fetch_job(job_id, **progress))
        lightweight = (
            persist_prepared_client_mail_fetch(workspace, prepared, result)
            if prepared is not None
            else persist_workspace_mail_fetch_result(workspace, result)
        )
        set_mail_fetch_job(job_id, status="success", processed=int(result.get("summary", {}).get("total") or 0), current_email="", result=lightweight)
    except Exception as exc:
        set_mail_fetch_job(job_id, status="failed", error=str(exc)[:500])


def start_client_mail_fetch_job(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    workspace = normalize_workspace_id(workspace_id)
    prepared = prepare_client_mail_fetch_request(payload, workspace)
    job_id = secrets.token_urlsafe(12)
    now = iso_now()
    job = {
        "job_id": job_id,
        "status": "running",
        "workspace_id": workspace,
        "created_at": now,
        "updated_at": now,
        "total": prepared.total_targets,
        "processed": 0,
        "current_email": "",
        "result": None,
        "error": "",
        "warnings": prepared.errors,
    }
    with MAIL_FETCH_JOBS_LOCK:
        MAIL_FETCH_JOBS[job_id] = job
    trim_mail_fetch_jobs()
    payload["_prepared_mail_fetch_request"] = prepared
    thread = threading.Thread(target=run_client_mail_fetch_job, args=(job_id, payload, workspace), daemon=True)
    thread.start()
    return {"success": True, "job": mail_fetch_job_public(job)}


def get_client_mail_fetch_job(job_id: str, workspace_id: str = "public") -> dict[str, Any]:
    expected_workspace = normalize_workspace_id(workspace_id)
    with MAIL_FETCH_JOBS_LOCK:
        job = MAIL_FETCH_JOBS.get(coerce_text(job_id))
        if not job:
            raise RuntimeError("收信任务不存在或已过期")
        if normalize_workspace_id(job.get("workspace_id")) != expected_workspace:
            raise RuntimeError("收信任务不属于当前工作区")
        return {"success": True, "job": mail_fetch_job_public(job)}


def admin_worker_headers(admin_password: str, site_password: str = "") -> dict[str, str]:
    headers = {
        **DEFAULT_HTTP_HEADERS,
        "x-lang": "zh",
    }
    if admin_password:
        headers["x-admin-auth"] = admin_password
    if site_password:
        headers["x-custom-auth"] = site_password
    return headers


def payload_rows(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    rows = payload.get("results") or payload.get("data") or payload.get("items") or []
    if not isinstance(rows, list):
        rows = []
    count = payload.get("count") or payload.get("total") or len(rows)
    try:
        count_int = int(count)
    except Exception:
        count_int = len(rows)
    return [row for row in rows if isinstance(row, dict)], count_int


def extract_admin_jwt(base_url: str, headers: dict[str, str], email_addr: str) -> dict[str, Any]:
    query_email = email_addr.strip()
    result: dict[str, Any] = {
        "email": query_email,
        "address": "",
        "id": "",
        "jwt": "",
        "ok": False,
        "error": "",
    }
    if "@" not in query_email:
        result["error"] = "invalid email"
        return result
    for page in range(20):
        params = urllib.parse.urlencode({
            "limit": "100",
            "offset": str(page * 100),
            "query": query_email,
            "sort_by": "id",
            "sort_order": "desc",
        })
        payload = http_json(f"{base_url}/admin/address?{params}", headers=headers, timeout=30)
        rows, count = payload_rows(payload)
        exact = None
        for row in rows:
            name = coerce_text(row.get("name") or row.get("address") or row.get("email"))
            if name.lower() == query_email.lower():
                exact = row
                break
        if exact:
            address_id = coerce_text(exact.get("id"))
            if not address_id:
                result["error"] = "address id missing"
                return result
            credential = http_json(
                f"{base_url}/admin/show_password/{urllib.parse.quote(address_id)}",
                headers=headers,
                timeout=30,
            )
            result.update({
                "address": coerce_text(exact.get("name") or exact.get("address") or exact.get("email")),
                "id": address_id,
                "jwt": coerce_text(credential.get("jwt")),
                "ok": bool(credential.get("jwt")),
                "error": "" if credential.get("jwt") else "jwt missing",
            })
            return result
        if not rows or (page + 1) * 100 >= count:
            break
    result["error"] = "not found"
    return result


def validate_admin_worker_url(base_url: str) -> None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError("Worker URL must start with http:// or https://")
    if not parsed.hostname:
        raise RuntimeError("Worker URL host missing")
    try:
        socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise RuntimeError(network_error_message(base_url, exc)) from exc


def extract_admin_jwts(payload: dict[str, Any]) -> dict[str, Any]:
    base_url = coerce_text(payload.get("base_url")).rstrip("/")
    admin_password = coerce_text(payload.get("admin_password"))
    site_password = coerce_text(payload.get("site_password"))
    emails = [line.strip() for line in str(payload.get("emails", "")).splitlines() if line.strip()]
    if isinstance(payload.get("email_list"), list):
        emails.extend(str(item).strip() for item in payload["email_list"] if str(item).strip())
    unique_emails = list(dict.fromkeys(email.lower() for email in emails))
    if not base_url:
        raise RuntimeError("base_url is required")
    if not unique_emails:
        return {"results": [], "count": 0}

    validate_admin_worker_url(base_url)
    headers = admin_worker_headers(admin_password, site_password)
    results: list[dict[str, Any]] = []
    for email_addr in unique_emails:
        try:
            results.append(extract_admin_jwt(base_url, headers, email_addr))
        except Exception as exc:
            error = str(exc)[:300]
            if "Temporary failure in name resolution" in error or "Name or service not known" in error:
                error = f"Temp API DNS lookup failed. Check the Worker URL: {error}"
            results.append({
                "email": email_addr,
                "address": "",
                "id": "",
                "jwt": "",
                "ok": False,
                "error": error,
            })
    return {"results": results, "count": len(results)}


def sync_temp_jwts_from_worker(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    result = extract_admin_jwts(payload)
    return MAILBOX_WORKSPACE_SERVICE.sync_temp_jwts_from_worker_result(result, payload, workspace_id)


def import_pickup_accounts(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    return MAILBOX_WORKSPACE_SERVICE.import_pickup_accounts_for_workspace(payload, workspace_id, replace_existing=True)


def import_temp_addresses(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    return MAILBOX_WORKSPACE_SERVICE.import_temp_addresses_for_workspace(payload, workspace_id, replace_existing=True)


def import_generic_accounts(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    return MAILBOX_WORKSPACE_SERVICE.import_generic_accounts_for_workspace(payload, workspace_id, replace_existing=True)


def delete_workspace_mail_credentials(payload: dict[str, Any], workspace_id: str = "public") -> dict[str, Any]:
    return MAILBOX_WORKSPACE_SERVICE.delete_workspace_mail_credentials_for_workspace(payload, workspace_id)


class Handler(BaseHTTPRequestHandler):
    server_version = f"GPTAccountManager/{APP_VERSION}"

    def allowed_cors_origin(self) -> str:
        origin = str(self.headers.get("Origin") or "").strip().rstrip("/")
        if not origin:
            return ""
        if origin in EXTRA_CORS_ORIGINS:
            return origin
        try:
            parsed = urllib.parse.urlparse(origin)
        except Exception:
            return ""
        host = (parsed.hostname or "").lower()
        scheme = (parsed.scheme or "").lower()
        if scheme == "http" and host in {"127.0.0.1", "localhost"}:
            return origin
        if scheme == "https" and (
            host.endswith(".workers.dev")
            or host.endswith(".pages.dev")
            or host.endswith(".github.io")
            or host in {"127.0.0.1", "localhost"}
        ):
            return origin
        return ""

    def cors_headers(self) -> dict[str, str]:
        origin = self.allowed_cors_origin()
        if not origin:
            return {}
        return {
            "Access-Control-Allow-Origin": origin,
            "Vary": "Origin",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-Workspace-Id",
            "Access-Control-Allow-Private-Network": "true",
            "Access-Control-Max-Age": "600",
        }

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        for key, value in self.cors_headers().items():
            self.send_header(key, value)
        self.end_headers()

    def do_GET(self) -> None:
        try:
            self._do_GET_impl()
        except RequestHandled:
            return
        except ConnectionAbortedError:
            return

    def _do_GET_impl(self) -> None:
        http_handlers().handle_get(self)

    def do_POST(self) -> None:
        try:
            self._do_POST_impl()
        except RequestHandled:
            return
        except ConnectionAbortedError:
            return

    def _do_POST_impl(self) -> None:
        http_handlers().handle_post(self)

    def workspace_id(self) -> str:
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        header_value = self.headers.get("X-Workspace-Id", "")
        query_value = query.get("workspace_id", [""])[0] or query.get("workspaceId", [""])[0]
        try:
            return request_workspace_id(header_value, query_value)
        except ValueError:
            self.send_json({
                "success": False,
                "error": "invalid workspace_id",
                "error_code": "invalid_workspace_id",
            }, status=HTTPStatus.BAD_REQUEST)
            raise RequestHandled()

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8-sig"))

    def send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        self.send_json_with_headers(payload, status=status)

    def send_json_with_headers(self, payload: dict[str, Any], headers: dict[str, str] | None = None, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        merged_headers = {**self.cors_headers(), **(headers or {})}
        for key, value in merged_headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._pending_cors_headers = self.cors_headers()
        super().send_error(code, message, explain)

    def end_headers(self) -> None:
        pending = getattr(self, "_pending_cors_headers", None)
        if pending:
            for key, value in pending.items():
                self.send_header(key, value)
            self._pending_cors_headers = None
        super().end_headers()

    def serve_static(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return
        if path in {"", "/"}:
            target = STATIC_DIR / "index.html"
        elif path in {"/converter", "/converter/"}:
            target = STATIC_DIR / "converter.html"
        elif path in {"/dashboard", "/dashboard/"}:
            target = STATIC_DIR / "dashboard.html"
        elif path in {"/refresh", "/refresh/"}:
            target = STATIC_DIR / "refresh.html"
        elif path in {"/mailboxes", "/mailboxes/"}:
            target = STATIC_DIR / "mailboxes.html"
        elif path in {"/warehouse", "/warehouse/"}:
            target = STATIC_DIR / "warehouse.html"
        elif path in {"/accounts", "/accounts/"}:
            target = STATIC_DIR / "accounts.html"
        else:
            target = (STATIC_DIR / path.lstrip("/")).resolve()
            if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
                self.send_error(HTTPStatus.FORBIDDEN)
                return
        self.serve_static_file(target)

    def serve_static_file(self, target: Path) -> None:
        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = "text/plain; charset=utf-8"
        if target.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        if target.suffix == ".html":
            body = target.read_text(encoding="utf-8").replace("{{APP_VERSION}}", APP_VERSION).encode("utf-8")
        else:
            body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}", flush=True)


def create_http_server(host: str, port: int, *, allow_fallback: bool = True) -> tuple[ThreadingHTTPServer, int]:
    attempts = 11 if allow_fallback else 1
    last_error: OSError | None = None
    for offset in range(attempts):
        candidate = port + offset
        if candidate > 65535:
            break
        try:
            return ThreadingHTTPServer((host, candidate), Handler), candidate
        except OSError as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise RuntimeError("Unable to bind HTTP server")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="GPT Account Manager (Personal Local Engine)")
    parser.add_argument("--port", type=int, default=None, help="Bind port (default from MAIL_PICKUP_PORT or 8765)")
    parser.add_argument("--open", action="store_true", help="Open browser after startup")
    parser.add_argument("--no-browser", action="store_true", help="Disable auto-opening browser in frozen mode")
    args, _ = parser.parse_known_args(argv)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        restored_jobs = {coerce_text(entry.get("job_id")): restore_login_job(entry) for entry in load_persisted_login_jobs() if coerce_text(entry.get("job_id"))}
        history = startup_login_history_entries()
        with LOGIN_JOBS_LOCK:
            for job_id, entry in restored_jobs.items():
                LOGIN_JOBS[job_id] = entry
            for entry in history:
                job_id = entry.get("job_id")
                if job_id and job_id not in LOGIN_JOBS:
                    state = normalize_refresh_state(entry.get("state") or entry.get("status") or "success")
                    LOGIN_JOBS[job_id] = {
                        "job_id": job_id,
                        "status": refresh_status_for_state(state),
                        "state": state,
                        "email": entry.get("email"),
                        "name": entry.get("name") or "",
                        "logs": [{"time": entry.get("finished_at") or entry.get("started_at") or iso_now(), "level": "info", "message": "从历史记录恢复任务"}],
                        "result": {"success": True, "login_only": entry.get("login_only"), "site_url": entry.get("site_url")} if entry.get("status") == "success" else None,
                        "error": entry.get("error") or "",
                        "created_at": entry.get("started_at") or iso_now(),
                        "updated_at": entry.get("finished_at") or iso_now(),
                        "workspace_id": normalize_workspace_id(entry.get("workspace_id")),
                        "finished_at": entry.get("finished_at") or "",
                        "started_at": entry.get("started_at") or "",
                        "login_only": bool(entry.get("login_only")),
                        "site_url": entry.get("site_url") or "",
                    }
    except Exception as e:
        print(f"Failed to load login history on startup: {e}", flush=True)

    target_port = args.port if args.port is not None else DEFAULT_PORT
    allow_fallback = args.port is None
    server, actual_port = create_http_server(DEFAULT_HOST, target_port, allow_fallback=allow_fallback)
    browser_host = "127.0.0.1" if DEFAULT_HOST in {"0.0.0.0", "::", ""} else DEFAULT_HOST
    launch_url = f"http://{browser_host}:{actual_port}"
    print(f"GPT Account Manager (Personal) running at {launch_url}", flush=True)
    should_open = bool(
        args.open
        or (getattr(sys, "frozen", False) and not args.no_browser and os.environ.get("MAIL_PICKUP_NO_BROWSER", "") != "1")
    )
    if should_open:
        threading.Timer(0.6, lambda: webbrowser.open(launch_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)


if __name__ == "__main__":
    main()
