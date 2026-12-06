from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable


PayloadHandler = Callable[[dict[str, Any]], dict[str, Any]]
WorkspacePayloadHandler = Callable[[dict[str, Any], str], dict[str, Any]]
WorkspaceLoader = Callable[[str], Any]
WorkspaceMessagesSender = Callable[..., None]
DashboardStatsBuilder = Callable[..., dict[str, Any]]
LoginExceptionClassifier = Callable[[Exception], dict[str, Any]]
AccountSubscriptionChecker = Callable[[dict[str, Any], str], dict[str, Any]]
WorkspaceMailCodeReader = Callable[[str, dict[str, Any]], dict[str, Any]]

REMOVED_EXACT_PATHS = {
    "/admin",
    "/admin.html",
    "/login",
    "/login.html",
    "/health",
    "/health.html",
    "/network-health",
    "/recover",
    "/recover.html",
    "/cdk",
    "/cdk.html",
    "/api.html",
    "/api-docs",
    "/plugins.html",
    "/public-pool",
    "/nav-links.js",
    "/client-api/public-stats",
    "/client-api/workspaces/recover",
    "/client-api/workspaces/recovery-password",
    "/client-api/workspaces/recover-by-password",
}
REMOVED_PREFIXES = ("/admin-api/", "/api/", "/auth/", "/login-debug/", "/public-pool/")


@dataclass(frozen=True)
class HttpHandlers:
    app_version: str
    public_app_title: str
    static_dir: Path
    cpa_http_handlers: Any
    check_account_subscriptions: AccountSubscriptionChecker
    workspace_mail_code_response: WorkspaceMailCodeReader
    get_client_mail_fetch_job: Callable[[str, str], dict[str, Any]]
    send_workspace_messages_json: WorkspaceMessagesSender
    dashboard_stats_response: DashboardStatsBuilder
    load_workspace_accounts: WorkspaceLoader
    load_workspace_temp_addresses: WorkspaceLoader
    load_workspace_generic_accounts: WorkspaceLoader
    load_refresh_results_for_workspace: WorkspaceLoader
    fetch_client_mail: WorkspacePayloadHandler
    start_client_mail_fetch_job: WorkspacePayloadHandler
    delete_workspace_mail_messages: WorkspacePayloadHandler
    check_proxy_egress: PayloadHandler
    classify_login_exception: LoginExceptionClassifier
    sync_temp_jwts_from_worker: WorkspacePayloadHandler
    import_pickup_accounts: WorkspacePayloadHandler
    import_temp_addresses: WorkspacePayloadHandler
    import_generic_accounts: WorkspacePayloadHandler
    delete_workspace_mail_credentials: WorkspacePayloadHandler
    poll_phone_code: PayloadHandler
    phone_provider_balance: PayloadHandler
    phone_provider_active_activations: PayloadHandler
    phone_provider_activation_action: PayloadHandler
    public_config_payload: Callable[[], dict[str, Any]] | None = None
    healthz_payload: Callable[[], dict[str, Any]] | None = None
    push_items_to_pool: PayloadHandler | None = None
    provision_mailbox_address: PayloadHandler | None = None
    cf_fleet_action: PayloadHandler | None = None
    probe_account_tokens: PayloadHandler | None = None

    def handle_get(self, handler: Any) -> bool:
        parsed_request = urllib.parse.urlparse(handler.path)
        for router in (
            self._handle_removed_get,
            self._handle_public_get,
            self._handle_client_get,
        ):
            if router(handler, parsed_request):
                return True
        handler.serve_static()
        return True

    def handle_post(self, handler: Any) -> bool:
        if self._handle_client_post(handler):
            return True
        handler.send_error(HTTPStatus.NOT_FOUND)
        return True

    def _bad_request(self, handler: Any, exc: Exception, *, code: str = "") -> bool:
        payload = {"success": False, "error": str(exc)[:500]}
        if code:
            payload["error_code"] = code
        handler.send_json(payload, status=HTTPStatus.BAD_REQUEST)
        return True

    def _classified_bad_request(
        self,
        handler: Any,
        exc: Exception,
        *,
        default_code: str,
        include_retryable: bool = False,
    ) -> bool:
        details = self.classify_login_exception(exc)
        payload = {
            "success": False,
            "error": details.get("message", str(exc))[:500],
            "error_code": details.get("code", default_code),
            "error_hint": details.get("hint", ""),
        }
        if include_retryable:
            payload["retryable"] = details.get("retryable", True)
        handler.send_json(payload, status=HTTPStatus.BAD_REQUEST)
        return True

    def _public_rows(self, items: Any) -> list[dict[str, Any]]:
        if isinstance(items, dict):
            values = items.values()
        else:
            values = items or []
        rows: list[dict[str, Any]] = []
        for item in values:
            if hasattr(item, "public"):
                rows.append(item.public())
        return rows

    def _handle_removed_get(self, handler: Any, parsed_request: urllib.parse.ParseResult) -> bool:
        normalized = parsed_request.path.lower().rstrip("/") or "/"
        if normalized in REMOVED_EXACT_PATHS or any(normalized.startswith(prefix) for prefix in REMOVED_PREFIXES):
            handler.send_error(HTTPStatus.NOT_FOUND)
            return True
        return False

    def _handle_public_get(self, handler: Any, parsed_request: urllib.parse.ParseResult) -> bool:
        request_path = parsed_request.path
        if request_path == "/healthz":
            if self.healthz_payload is not None:
                handler.send_json(self.healthz_payload())
            else:
                handler.send_json({
                    "ok": True,
                    "app": "gpt-account-manager",
                    "version": self.app_version,
                    "mode": "personal",
                    "engine": "local",
                    "deploy_mode": "local",
                    "capabilities": [
                        "graph", "imap", "pop3", "temp", "icloud-api", "external-api",
                        "cloudmail", "cpa", "refresh", "phone", "subscription", "converter",
                        "pool-push", "mail-provision", "cf-fleet", "mail-pool-config", "entitlements",
                        "promo-check", "post-refresh-probe", "token-probe",
                    ],
                })
            return True
        if request_path == "/public-config":
            if self.public_config_payload is not None:
                handler.send_json(self.public_config_payload())
            else:
                handler.send_json({
                    "title": self.public_app_title,
                    "version": self.app_version,
                    "mode": "personal",
                    "engine": "local",
                    "deploy_mode": "local",
                    "capabilities": [
                        "graph", "imap", "pop3", "temp", "icloud-api", "external-api",
                        "cloudmail", "cpa", "refresh", "phone", "subscription", "converter",
                        "pool-push", "mail-provision", "cf-fleet", "mail-pool-config", "entitlements",
                        "promo-check", "post-refresh-probe", "token-probe",
                    ],
                    "announcement": "",
                    "top_links": [],
                    "portable_download_url": "https://github.com/margetrp-hub/gpt-account-manager/releases/latest",
                })
            return True
        static_aliases = {
            "/inbox": "index.html",
            "/accounts": "accounts.html",
            "/converter": "converter.html",
            "/dashboard": "dashboard.html",
            "/cf": "cf.html",
            "/mail-pool": "cf.html",
            "/pool-config": "cf.html",
            "/refresh": "refresh.html",
            "/mailboxes": "mailboxes.html",
            "/warehouse": "warehouse.html",
            "/settings": "settings.html",
        }
        normalized = request_path.lower().rstrip("/")
        if normalized in static_aliases:
            handler.serve_static_file(self.static_dir / static_aliases[normalized])
            return True
        return False

    def _handle_client_get(self, handler: Any, parsed_request: urllib.parse.ParseResult) -> bool:
        if self.cpa_http_handlers.handle_client_get(handler, parsed_request):
            return True
        if parsed_request.path == "/client-api/fetch-status":
            try:
                params = urllib.parse.parse_qs(parsed_request.query)
                handler.send_json(self.get_client_mail_fetch_job(params.get("job_id", [""])[0], handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/messages":
            try:
                params = urllib.parse.parse_qs(parsed_request.query)
                self.send_workspace_messages_json(handler, handler.workspace_id(), params=params)
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/mail-code":
            try:
                params = urllib.parse.parse_qs(parsed_request.query)
                payload = {
                    "email": params.get("email", [""])[0] or params.get("account", [""])[0],
                    "source": params.get("source", ["all"])[0],
                    "sender": params.get("sender", [""])[0],
                    "query": params.get("query", [""])[0],
                    "category": params.get("category", ["all"])[0],
                    "provider": params.get("provider", ["auto"])[0],
                    "limit": params.get("limit", ["20"])[0],
                    "live": params.get("live", [""])[0],
                }
                handler.send_json(self.workspace_mail_code_response(handler.workspace_id(), payload))
            except Exception as exc:
                return self._bad_request(handler, exc, code="mail_code_read_failed")
            return True
        if parsed_request.path == "/client-api/dashboard-stats":
            try:
                params = urllib.parse.parse_qs(parsed_request.query)
                handler.send_json(self.dashboard_stats_response(
                    handler.workspace_id(),
                    days=params.get("days", ["30"])[0],
                    limit=params.get("limit", ["300"])[0],
                    tz_offset_minutes=params.get("tz_offset", ["480"])[0],
                ))
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/accounts":
            try:
                handler.send_json({"accounts": self._public_rows(self.load_workspace_accounts(handler.workspace_id()))})
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/temp-addresses":
            try:
                handler.send_json({"addresses": self._public_rows(self.load_workspace_temp_addresses(handler.workspace_id()))})
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/generic-accounts":
            try:
                handler.send_json({"accounts": self._public_rows(self.load_workspace_generic_accounts(handler.workspace_id()))})
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if parsed_request.path == "/client-api/refresh-results":
            try:
                handler.send_json({"results": self.load_refresh_results_for_workspace(handler.workspace_id())})
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        return False

    def _handle_client_post(self, handler: Any) -> bool:
        if handler.path == "/client-api/fetch":
            try:
                payload = handler.read_json()
                workspace = handler.workspace_id()
                handler.send_json(self.fetch_client_mail(payload, workspace))
            except Exception as exc:
                handler.send_json({"error": str(exc)[:500]}, status=HTTPStatus.BAD_REQUEST)
            return True
        if handler.path == "/client-api/fetch-start":
            try:
                handler.send_json(self.start_client_mail_fetch_job(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if handler.path == "/client-api/messages/delete":
            try:
                handler.send_json(self.delete_workspace_mail_messages(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc)
            return True
        if handler.path == "/client-api/mail-code":
            try:
                handler.send_json(self.workspace_mail_code_response(handler.workspace_id(), handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="mail_code_read_failed")
            return True
        if self.cpa_http_handlers.handle_client_post(handler):
            return True
        if handler.path == "/client-api/proxy/check":
            try:
                handler.send_json(self.check_proxy_egress(handler.read_json()))
            except Exception as exc:
                return self._classified_bad_request(handler, exc, default_code="proxy_check_failed")
            return True
        if handler.path == "/client-api/temp-addresses/sync-jwts":
            try:
                handler.send_json(self.sync_temp_jwts_from_worker(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="temp_sync_failed")
            return True
        if handler.path == "/client-api/accounts/import-pickup":
            try:
                handler.send_json(self.import_pickup_accounts(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="pickup_import_failed")
            return True
        if handler.path == "/client-api/temp-addresses/import":
            try:
                handler.send_json(self.import_temp_addresses(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="temp_import_failed")
            return True
        if handler.path == "/client-api/generic-accounts/import":
            try:
                handler.send_json(self.import_generic_accounts(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="generic_import_failed")
            return True
        if handler.path == "/client-api/accounts/delete":
            try:
                handler.send_json(self.delete_workspace_mail_credentials(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._bad_request(handler, exc, code="delete_failed")
            return True
        if handler.path == "/client-api/accounts/check-subscription":
            try:
                handler.send_json(self.check_account_subscriptions(handler.read_json(), handler.workspace_id()))
            except Exception as exc:
                return self._classified_bad_request(
                    handler,
                    exc,
                    default_code="account_subscription_check_failed",
                    include_retryable=True,
                )
            return True
        if handler.path == "/client-api/phone-code/poll":
            try:
                handler.send_json(self.poll_phone_code(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "phone_code_fetch_failed"))
            return True
        if handler.path == "/client-api/phone-provider/balance":
            try:
                handler.send_json(self.phone_provider_balance(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "phone_provider_balance_failed"))
            return True
        if handler.path == "/client-api/phone-provider/active-activations":
            try:
                handler.send_json(self.phone_provider_active_activations(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "phone_provider_sync_failed"))
            return True
        if handler.path == "/client-api/phone-provider/activation-action":
            try:
                handler.send_json(self.phone_provider_activation_action(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "phone_provider_action_failed"))
            return True
        if handler.path == "/client-api/pool/push" and self.push_items_to_pool is not None:
            try:
                handler.send_json(self.push_items_to_pool(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "pool_push_failed"))
            return True
        if handler.path == "/client-api/mail/provision" and self.provision_mailbox_address is not None:
            try:
                handler.send_json(self.provision_mailbox_address(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "mail_provision_failed"))
            return True
        if handler.path == "/client-api/cf/action" and self.cf_fleet_action is not None:
            try:
                handler.send_json(self.cf_fleet_action(handler.read_json()))
            except Exception as exc:
                return self._bad_request(handler, exc, code=getattr(exc, "error_code", "cf_fleet_failed"))
            return True
        if handler.path == "/client-api/accounts/probe-tokens" and self.probe_account_tokens is not None:
            try:
                handler.send_json(self.probe_account_tokens(handler.read_json()))
            except Exception as exc:
                return self._classified_bad_request(
                    handler,
                    exc,
                    default_code="account_token_probe_failed",
                    include_retryable=True,
                )
            return True
        return False
