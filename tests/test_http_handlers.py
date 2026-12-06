import unittest
from http import HTTPStatus

from http_handlers import HttpHandlers


class DummyItem:
    def __init__(self, email: str):
        self.email = email

    def public(self):
        return {"email": self.email}


class DummyCpaHandlers:
    def __init__(self):
        self.get_calls = []
        self.post_calls = []

    def handle_client_get(self, handler, parsed_request):
        self.get_calls.append(parsed_request.path)
        return parsed_request.path == "/client-api/cpa/test"

    def handle_client_post(self, handler):
        self.post_calls.append(handler.path)
        return handler.path == "/client-api/cpa/test"


class DummyHandler:
    def __init__(self, *, path="/", payload=None, workspace_id="ws_demo"):
        self.path = path
        self._payload = payload if payload is not None else {}
        self._workspace_id = workspace_id
        self.sent = []
        self.errors = []
        self.static_files = []
        self.headers_sent = []
        self.response_status = None
        self.response_headers = []
        self.ended = False

    def workspace_id(self):
        return self._workspace_id

    def read_json(self):
        return dict(self._payload)

    def send_json(self, payload, status=HTTPStatus.OK):
        self.sent.append((payload, status))

    def send_json_with_headers(self, payload, headers, status=HTTPStatus.OK):
        self.headers_sent.append((payload, headers, status))

    def serve_static(self):
        self.static_files.append("serve_static")

    def serve_static_file(self, target):
        self.static_files.append(str(target))

    def send_response(self, status):
        self.response_status = status

    def send_header(self, key, value):
        self.response_headers.append((key, value))

    def end_headers(self):
        self.ended = True

    def send_error(self, status):
        self.errors.append(status)


class HttpHandlersTests(unittest.TestCase):
    def make_handlers(self):
        self.cpa = DummyCpaHandlers()
        return HttpHandlers(
            app_version="2.2.0",
            public_app_title="GPT账号管理助手",
            static_dir=__import__("pathlib").Path("/static"),
            cpa_http_handlers=self.cpa,
            check_account_subscriptions=lambda payload, workspace: {"workspace": workspace, "checked": payload},
            workspace_mail_code_response=lambda workspace, payload: {"workspace": workspace, "mail_code": payload},
            get_client_mail_fetch_job=lambda job_id, workspace: {"job_id": job_id, "workspace": workspace},
            send_workspace_messages_json=lambda handler, workspace_id, **kwargs: handler.send_json({"workspace": workspace_id, "messages": []}),
            dashboard_stats_response=lambda workspace_id, **kwargs: {"workspace": workspace_id, "stats": True},
            load_workspace_accounts=lambda workspace_id: {"a": DummyItem("a@example.com")},
            load_workspace_temp_addresses=lambda workspace_id: {"t": DummyItem("t@example.com")},
            load_workspace_generic_accounts=lambda workspace_id: {"g": DummyItem("g@example.com")},
            load_refresh_results_for_workspace=lambda workspace_id: [{"email": "r@example.com"}],
            fetch_client_mail=lambda payload, workspace: {
                "workspace": workspace,
                "result": {"payload": {**payload, "hydrated": workspace}},
            },
            start_client_mail_fetch_job=lambda payload, workspace: {"workspace": workspace, "job": payload},
            delete_workspace_mail_messages=lambda payload, workspace: {"workspace": workspace, "deleted": payload},
            check_proxy_egress=lambda payload: {"proxy": payload},
            classify_login_exception=lambda exc: {"message": str(exc), "code": "bad_request", "hint": "", "retryable": True},
            sync_temp_jwts_from_worker=lambda payload, workspace: {"workspace": workspace, "synced": payload},
            import_pickup_accounts=lambda payload, workspace: {"workspace": workspace, "imported": payload},
            import_temp_addresses=lambda payload, workspace: {"workspace": workspace, "temp": payload},
            import_generic_accounts=lambda payload, workspace: {"workspace": workspace, "generic": payload},
            delete_workspace_mail_credentials=lambda payload, workspace: {"workspace": workspace, "deleted": payload},
            poll_phone_code=lambda payload: {"code": "123456", "payload": payload},
            phone_provider_balance=lambda payload: {"balance": "12.50", "payload": payload},
            phone_provider_active_activations=lambda payload: {"items": [], "payload": payload},
            phone_provider_activation_action=lambda payload: {"action": "resend", "payload": payload},
            push_items_to_pool=lambda payload: {"success": True, "pushed": len(payload.get("items", [])), "payload": payload},
            provision_mailbox_address=lambda payload: {"success": True, "provider": payload.get("provider", "icloud")},
        )

    def test_healthz_get_returns_personal_mode(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/healthz")

        handlers.handle_get(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["app"], "gpt-account-manager")
        self.assertEqual(payload["version"], "2.2.0")
        self.assertEqual(payload["mode"], "personal")
        self.assertEqual(payload["engine"], "local")
        self.assertIn("icloud-api", payload["capabilities"])
        self.assertIn("external-api", payload["capabilities"])
        self.assertIn("pool-push", payload["capabilities"])
        self.assertIn("mail-pool-config", payload["capabilities"])
        self.assertIn("mail-provision", payload["capabilities"])

    def test_public_config_get_returns_personal_payload(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/public-config")

        handlers.handle_get(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["title"], "GPT账号管理助手")
        self.assertEqual(payload["version"], "2.2.0")
        self.assertEqual(payload["mode"], "personal")
        self.assertEqual(payload["engine"], "local")
        self.assertEqual(payload["announcement"], "")
        self.assertEqual(payload["top_links"], [])
        self.assertIn("releases/latest", payload["portable_download_url"])
        self.assertIn("icloud-api", payload["capabilities"])

    def test_settings_alias_and_pool_provision_routes(self):
        handlers = self.make_handlers()
        settings_get = DummyHandler(path="/settings")
        handlers.handle_get(settings_get)
        self.assertTrue(any(p.endswith("settings.html") for p in settings_get.static_files))

        mail_pool_get = DummyHandler(path="/mail-pool")
        handlers.handle_get(mail_pool_get)
        self.assertTrue(any(p.endswith("cf.html") for p in mail_pool_get.static_files))

        push_post = DummyHandler(path="/client-api/pool/push", payload={"items": [{"email": "a@example.com"}]})
        handlers.handle_post(push_post)
        self.assertEqual(push_post.sent[0][1], HTTPStatus.OK)
        self.assertEqual(push_post.sent[0][0]["pushed"], 1)

        provision_post = DummyHandler(path="/client-api/mail/provision", payload={"provider": "cfmail"})
        handlers.handle_post(provision_post)
        self.assertEqual(provision_post.sent[0][1], HTTPStatus.OK)
        self.assertEqual(provision_post.sent[0][0]["provider"], "cfmail")

    def test_handler_options_returns_cors_and_private_network_headers(self):
        import server

        handler = server.Handler.__new__(server.Handler)
        handler.headers = {"Origin": "https://demo.workers.dev"}
        recorded_status = []
        recorded_headers = []
        ended = []
        handler.send_response = lambda code: recorded_status.append(code)
        handler.send_header = lambda k, v: recorded_headers.append((k, v))
        handler.end_headers = lambda: ended.append(True)

        handler.do_OPTIONS()
        header_map = dict(recorded_headers)
        self.assertEqual(recorded_status, [HTTPStatus.NO_CONTENT])
        self.assertEqual(header_map.get("Access-Control-Allow-Origin"), "https://demo.workers.dev")
        self.assertEqual(header_map.get("Access-Control-Allow-Private-Network"), "true")
        self.assertEqual(ended, [True])

        blocked = server.Handler.__new__(server.Handler)
        blocked.headers = {"Origin": "https://evil.example"}
        blocked_headers = []
        blocked.send_response = lambda _code: None
        blocked.send_header = lambda k, v: blocked_headers.append((k, v))
        blocked.end_headers = lambda: None
        blocked.do_OPTIONS()
        self.assertNotIn("Access-Control-Allow-Origin", dict(blocked_headers))

    def test_removed_admin_and_multi_tenant_paths_return_404(self):
        handlers = self.make_handlers()
        removed_get_paths = [
            "/admin.html",
            "/login.html",
            "/health",
            "/health.html",
            "/network-health",
            "/recover.html",
            "/cdk.html",
            "/api.html",
            "/plugins.html",
            "/admin-api/workspaces/recover",
            "/api/messages?query=hello",
            "/client-api/public-stats",
            "/client-api/workspaces/recover?workspace_id=ws_demo",
        ]
        for path in removed_get_paths:
            handler = DummyHandler(path=path)
            handlers.handle_get(handler)
            self.assertEqual(handler.errors, [HTTPStatus.NOT_FOUND], f"Expected 404 for GET {path}")

        removed_post_paths = [
            "/auth/login",
            "/admin-api/extract-jwts",
            "/admin-api/public-pool/push",
            "/admin-api/upgrade/request",
            "/api/import",
            "/client-api/workspaces/recovery-password",
            "/client-api/workspaces/recover-by-password",
        ]
        for path in removed_post_paths:
            handler = DummyHandler(path=path, payload={"token": "x"})
            handlers.handle_post(handler)
            self.assertEqual(handler.errors, [HTTPStatus.NOT_FOUND], f"Expected 404 for POST {path}")

    def test_client_accounts_get_returns_public_rows(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/client-api/accounts")

        handlers.handle_get(handler)

        self.assertEqual(handler.sent[0][0], {"accounts": [{"email": "a@example.com"}]})

    def test_client_mail_code_get_routes_to_workspace(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/client-api/mail-code?email=a%40example.com&live=1")

        handlers.handle_get(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["workspace"], "ws_demo")
        self.assertEqual(payload["mail_code"]["email"], "a@example.com")
        self.assertEqual(payload["mail_code"]["live"], "1")

    def test_client_fetch_post_hydrates_and_persists(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/client-api/fetch", payload={"email": "user@example.com"})

        handlers.handle_post(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["workspace"], "ws_demo")
        self.assertEqual(payload["result"]["payload"]["hydrated"], "ws_demo")

    def test_client_account_subscription_check_routes_to_workspace(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/client-api/accounts/check-subscription", payload={"items": [{"email": "a@example.com"}]})

        handlers.handle_post(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["workspace"], "ws_demo")
        self.assertEqual(payload["checked"], {"items": [{"email": "a@example.com"}]})

    def test_client_mail_code_post_routes_to_workspace(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/client-api/mail-code", payload={"email": "a@example.com", "live": True})

        handlers.handle_post(handler)

        payload, status = handler.sent[0]
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["workspace"], "ws_demo")
        self.assertEqual(payload["mail_code"], {"email": "a@example.com", "live": True})

    def test_phone_provider_routes_forward_payload(self):
        handlers = self.make_handlers()
        balance = DummyHandler(path="/client-api/phone-provider/balance", payload={"provider": "herosms"})
        activations = DummyHandler(path="/client-api/phone-provider/active-activations", payload={"provider": "smsbower"})
        action = DummyHandler(path="/client-api/phone-provider/activation-action", payload={"provider": "herosms", "action": "resend"})

        handlers.handle_post(balance)
        handlers.handle_post(activations)
        handlers.handle_post(action)

        self.assertEqual(balance.sent[0][0]["balance"], "12.50")
        self.assertEqual(balance.sent[0][0]["payload"], {"provider": "herosms"})
        self.assertEqual(activations.sent[0][0]["items"], [])
        self.assertEqual(activations.sent[0][0]["payload"], {"provider": "smsbower"})
        self.assertEqual(action.sent[0][0]["action"], "resend")
        self.assertEqual(action.sent[0][0]["payload"], {"provider": "herosms", "action": "resend"})

    def test_unknown_path_falls_back_to_static(self):
        handlers = self.make_handlers()
        handler = DummyHandler(path="/unknown")

        handlers.handle_get(handler)

        self.assertEqual(handler.static_files, ["serve_static"])


if __name__ == "__main__":
    unittest.main()
