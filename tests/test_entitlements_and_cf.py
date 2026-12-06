import base64
import json
import os
import unittest
from unittest.mock import patch

import server
from cpa_client import CpaClient
from refresh_lifecycle_service import RefreshLifecycleService


def _fake_jwt(claims: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode("utf-8")).decode("ascii").rstrip("=")
    return f"eyJhbGciOiJub25lIn0.{payload}.sig"


class EntitlementsAndCfTests(unittest.TestCase):
    def test_detect_deploy_mode_local_server_and_explicit(self):
        with patch.object(server.sys, "frozen", False, create=True):
            with patch.dict(os.environ, {"GPT_ACCOUNT_MANAGER_DEPLOY_MODE": "auto", "MAIL_PICKUP_HOST": "127.0.0.1"}, clear=False):
                self.assertEqual(server.detect_deploy_mode(), "local")
                self.assertEqual(server.healthz_payload()["deploy_mode"], "local")
                self.assertEqual(server.public_config_payload()["deploy_mode"], "local")
            with patch.dict(os.environ, {"GPT_ACCOUNT_MANAGER_DEPLOY_MODE": "auto", "MAIL_PICKUP_HOST": "0.0.0.0"}, clear=False):
                self.assertEqual(server.detect_deploy_mode(), "server")
            with patch.dict(os.environ, {"GPT_ACCOUNT_MANAGER_DEPLOY_MODE": "local", "MAIL_PICKUP_HOST": "0.0.0.0"}, clear=False):
                self.assertEqual(server.detect_deploy_mode(), "local")
            with patch.dict(os.environ, {"GPT_ACCOUNT_MANAGER_DEPLOY_MODE": "server", "MAIL_PICKUP_HOST": "127.0.0.1"}, clear=False):
                self.assertEqual(server.detect_deploy_mode(), "server")

    def test_extract_account_entitlements_parses_workspaces_expiry_and_features(self):
        payload = {
            "accounts": {
                "default": {
                    "account": {
                        "id": "acct-main",
                        "account_id": "acct-main",
                        "plan_type": "plus",
                        "structure": "personal",
                        "features": ["codex", "deep_research", "voice", "random_flag"],
                    },
                    "entitlement": {
                        "subscription_plan": "chatgptplusplan",
                        "has_active_subscription": True,
                        "is_active_subscription_gratis": True,
                        "billing_period": "monthly",
                        "billing_currency": "USD",
                        "expires_at": "2026-12-31T00:00:00Z",
                        "will_renew": True,
                    },
                },
                "team-ws": {
                    "account": {
                        "id": "acct-team",
                        "name": "Lab Team",
                        "plan_type": "team",
                        "structure": "workspace",
                    },
                    "entitlement": {
                        "subscription_plan": "chatgptteamplan",
                        "has_active_subscription": True,
                    },
                },
            }
        }
        ent = server.extract_account_entitlements(payload)
        self.assertEqual(ent["plan_type"], "plus")
        self.assertTrue(ent["has_active_subscription"])
        self.assertTrue(ent["is_gratis"])
        self.assertEqual(ent["billing_period"], "monthly")
        self.assertEqual(ent["expires_at"], "2026-12-31T00:00:00Z")
        self.assertTrue(ent["will_renew"])
        self.assertEqual(ent["workspace_count"], 2)
        self.assertIn("codex", ent["features"])
        self.assertIn("deep_research", ent["features"])

    def test_reg_factory_zero_price_and_discount_rules(self):
        # 1. accounts/check plus campaign 100% -> zero_price (free_trial_eligible)
        payload_zero = {
            "accounts": {
                "default": {
                    "account": {"id": "a1", "plan_type": "free"},
                    "entitlement": {"subscription_plan": "chatgptfreeplan", "has_active_subscription": False},
                    "eligible_promo_campaigns": {
                        "plus": {
                            "id": "plus-1-month-free",
                            "metadata": {
                                "title": "1 Month Free Plus",
                                "discount": {"percentage": 100},
                                "duration": {"num_periods": 1, "period": "month"},
                            },
                        }
                    },
                }
            }
        }
        res_zero = server.evaluate_plus_promo_eligibility(server.account_check_status_from_payload(payload_zero))
        self.assertEqual(res_zero["promo_status"], "free_trial_eligible")
        self.assertEqual(res_zero["promo_evidence"], "accounts_check:200:zero_price")
        self.assertEqual(res_zero["promo_duration"], "1个月")

        # 2. accounts/check plus campaign 50% -> discount_eligible (NEVER zero price!)
        payload_half = {
            "accounts": {
                "default": {
                    "account": {"id": "a2", "plan_type": "free"},
                    "entitlement": {"subscription_plan": "chatgptfreeplan", "has_active_subscription": False},
                    "eligible_promo_campaigns": {
                        "plus": {
                            "id": "plus-half-off",
                            "metadata": {
                                "title": "50% Off Plus",
                                "discount": {"percentage": 50},
                                "credit": {"amount_due": 0},
                            },
                        }
                    },
                }
            }
        }
        res_half = server.evaluate_plus_promo_eligibility(server.account_check_status_from_payload(payload_half))
        self.assertEqual(res_half["promo_status"], "discount_eligible")
        self.assertIn("50%", res_half["promo_label"])
        self.assertEqual(res_half["promo_evidence"], "accounts_check:200:discount")

        # 3. credit.amount_due == 0 or discount.price == 0 must NOT count as zero-price
        self.assertEqual(server._zero_price_offer({"credit": {"amount_due": 0}, "discount": {"price": "$0"}}), "")
        self.assertEqual(server._zero_price_offer({"offer": {"amount_due": 0}}), "offer.amount_due")

        # 4. Ineligible when no campaign & check_coupon ineligible (NEVER "疑似可试")
        payload_none = {
            "accounts": {
                "default": {
                    "account": {"id": "a3", "plan_type": "free"},
                    "entitlement": {"subscription_plan": "chatgptfreeplan", "has_active_subscription": False},
                }
            }
        }
        res_none = server.evaluate_plus_promo_eligibility(
            server.account_check_status_from_payload(payload_none),
            coupon_checks=[
                server.parse_chatgpt_coupon_check("plus-1-month-free", 200, {"state": "ineligible"}),
                server.parse_chatgpt_coupon_check("team-1-month-free", 200, {"state": "ineligible"}),
            ],
        )
        self.assertEqual(res_none["promo_status"], "not_eligible")

        # 5. Active Plus subscription -> already_subscribed
        res_active = server.evaluate_plus_promo_eligibility({"plan_type": "plus", "has_active_subscription": True})
        self.assertEqual(res_active["promo_status"], "already_subscribed")

    def test_check_account_subscriptions_uses_real_endpoints_and_headers(self):
        seen_calls = []

        def fake_http_get(url, headers=None, **kwargs):
            seen_calls.append((url, dict(headers or {})))
            if "accounts/check" in url:
                return 200, {
                    "accounts": {
                        "acct-free-1": {
                            "account": {"id": "acct-free-1", "account_id": "acct-free-1", "plan_type": "", "features": ["gpt5", "search"]},
                            "entitlement": {"subscription_plan": "", "has_active_subscription": False},
                        }
                    }
                }, ""
            if "wham/usage" in url:
                return 200, {"plan_type": "free"}, ""
            if "coupon=plus-1-month-free" in url:
                return 200, {"state": "ineligible", "is_eligible": False}, ""
            if "coupon=team-1-month-free" in url:
                return 200, {"state": "eligible", "is_eligible": True, "price": "$0"}, ""
            return 404, {}, ""

        jwt_tok = _fake_jwt({
            "email": "trial@example.com",
            "https://api.openai.com/auth": {"chatgpt_account_id": "acct-free-1"},
        })
        with (
            patch.object(server, "require_login_proxy_url", return_value="http://127.0.0.1:9999"),
            patch.object(server, "http_get_json_status", side_effect=fake_http_get),
        ):
            res = server.check_account_subscriptions({
                "proxy_url": "http://127.0.0.1:9999",
                "fingerprint": "Mozilla/5.0",
                "risk_confirmed": True,
                "check_promo": True,
                "items": [{"id": "1", "email": "trial@example.com", "access_token": jwt_tok}],
            })

        self.assertTrue(res["success"])
        self.assertEqual(res["summary"]["team_trial_eligible"], 1)
        row = res["results"][0]
        self.assertEqual(row["status"], "free")
        self.assertEqual(row["promo_status"], "team_trial_eligible")
        self.assertEqual(len(row["coupon_checks"]), 2)
        self.assertIn("gpt5", row["features"])
        # Confirm authentic ChatGPT app headers from reg-factory
        first_url, first_headers = seen_calls[0]
        self.assertIn("/backend-api/accounts/check/v4-2023-04-27", first_url)
        self.assertTrue(first_headers.get("oai-device-id"))
        self.assertEqual(first_headers.get("x-openai-target-path"), "/backend-api/accounts/check/v4-2023-04-27")
        self.assertEqual(first_headers.get("Chatgpt-Account-Id"), "acct-free-1")

    def test_post_refresh_probe_in_lifecycle_service_and_cpa_repair_401(self):
        service = RefreshLifecycleService(
            coerce_text=lambda v: str(v or "").strip(),
            first_text=lambda *vals: next((str(v).strip() for v in vals if str(v or "").strip()), ""),
            refresh_openai_with_rt=lambda rt: (200, {"access_token": "at-new", "refresh_token": "rt-new"}, ""),
            refresh_openai_with_session_token=lambda st: (401, {}, ""),
            probe_openai_access_token=lambda tok: {"status": "session_expired", "message": "HTTP 401"},
            access_token_expires_at=lambda tok: "2026-12-31T00:00:00+00:00",
            session_to_cpa_auth=lambda sp, fb: {
                "email": fb.get("email"),
                "access_token": sp["access_token"],
                "refresh_token": sp["refresh_token"],
            },
        )
        res = service.refresh_item({"email": "dead401@example.com", "refresh_token": "rt-old"})
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "post_refresh_401")
        self.assertFalse(res["verified_alive"])

        # Now test CpaClient.repair_401 verifies after upload
        def fake_cpa_http(url, **kwargs):
            if "auth-files?name=" in url and kwargs.get("method") == "POST":
                return {"status": "ok"}
            if url.endswith("/v0/management/auth-files"):
                return {"files": [{"name": "fixed@example.com.json", "email": "fixed@example.com", "auth_index": "idx1"}]}
            if url.endswith("/v0/management/api-call"):
                return {"status_code": 200}
            return {}

        client = CpaClient(
            coerce_text=lambda v: str(v or "").strip(),
            first_text=lambda *vals: next((str(v).strip() for v in vals if str(v or "").strip()), ""),
            http_request_json=fake_cpa_http,
            normalize_cpa_base_url=lambda v: str(v or "").strip().rstrip("/"),
            validate_cpa_base_url=lambda v: None,
            cpa_status_message=lambda v, status_code=None, action="": (action or str(status_code), str(v)),
            lifecycle_status_label=lambda s: s,
            refresh_lifecycle_item=lambda p: {"ok": True},
            lifecycle_summary=lambda r, uploaded=0: {"total": len(r), "uploaded": uploaded},
            run_chatgpt_login_with_protocol=lambda j, p: {"refresh_token": "rt-new"},
            session_to_cpa_auth=lambda sp, fb, require_refresh_token=False: {"email": fb.get("email"), "access_token": "at-1", "refresh_token": "rt-new"},
            probe_user_agent="probe-ua",
        )
        repair_res = client.repair_401({
            "base_url": "http://127.0.0.1:8317",
            "management_key": "k",
            "items": [{"name": "fixed@example.com.json", "email": "fixed@example.com", "runtime_only": True}],
            "accounts": [{"email": "fixed@example.com", "password": "pw"}],
        })
        self.assertEqual(repair_res["summary"]["verified_alive"], 1)
        self.assertEqual(repair_res["results"][0]["action"], "uploaded_verified")
        self.assertTrue(repair_res["results"][0]["verified_alive"])

    def test_probe_account_tokens_batch_buckets(self):
        def fake_probe(token):
            if token == "good-at":
                return {"status": "active", "http_status": 200, "plan_type": "plus", "message": "账号可用"}
            if token == "401-at":
                return {"status": "session_expired", "http_status": 401, "plan_type": "", "message": "401 expired"}
            return {"status": "banned", "http_status": 403, "plan_type": "", "message": "banned"}

        with patch.object(server, "probe_openai_access_token", side_effect=fake_probe):
            res = server.probe_account_tokens({
                "items": [
                    {"id": "1", "email": "good@example.com", "access_token": "good-at"},
                    {"id": "2", "email": "dead@example.com", "access_token": "401-at"},
                    {"id": "3", "email": "ban@example.com", "access_token": "ban-at"},
                ]
            })
        self.assertTrue(res["success"])
        self.assertEqual(res["summary"]["total"], 3)
        self.assertEqual(res["summary"]["alive"], 1)
        self.assertEqual(res["summary"]["unauthorized_401"], 1)
        self.assertEqual(res["summary"]["banned"], 1)

    def test_cf_fleet_action_all_actions_and_path_safety(self):
        with self.assertRaises(RuntimeError):
            server.cf_fleet_action({"action": "verify"})
        with self.assertRaises(RuntimeError):
            server.cf_fleet_action({"action": "list-dns", "api_token": "tok", "zone_id": "../../bad"})
        with self.assertRaises(RuntimeError):
            server.cf_fleet_action({"action": "worker-settings", "api_token": "tok", "account_id": "acct12345678", "script_name": "../hack"})
        with self.assertRaises(RuntimeError):
            server.cf_fleet_action({"action": "unknown_op", "api_token": "tok"})

        def fake_cf_req(token, path, **kwargs):
            if path == "/user/tokens/verify":
                return True, 200, {"result": {"status": "active"}}
            if path == "/accounts?per_page=20":
                return True, 200, {"result": [{"id": "acct12345678", "name": "Main", "type": "standard"}]}
            if path == "/accounts/acct12345678/workers/scripts":
                return True, 200, {"result": [{"id": "gam-worker", "usage_model": "bundled"}]}
            if path == "/accounts/acct12345678/workers/subdomain":
                return True, 200, {"result": {"subdomain": "myteam"}}
            if path == "/accounts/acct12345678/workers/domains":
                return True, 200, {"result": []}
            if path.startswith("/zones?account.id="):
                return True, 200, {"result": [{"id": "zone12345678", "name": "example.org", "status": "active", "plan": {"name": "Free"}}]}
            if path.startswith("/zones/zone12345678/dns_records"):
                if kwargs.get("method") == "POST":
                    return True, 200, {"result": {"id": "rec12345678", "type": "A", "name": "api", "content": "1.2.3.4"}}
                return True, 200, {"result": [{"id": "rec12345678", "type": "A", "name": "api.example.org", "content": "1.2.3.4", "proxied": True, "ttl": 1}]}
            if path.endswith("/settings"):
                if kwargs.get("method") == "PATCH":
                    raw_body = kwargs.get("raw_body") or b""
                    decoded = raw_body.decode("utf-8", errors="replace")
                    assert "extra_readonly_field" not in decoded
                    assert '"bindings"' in decoded
                    return True, 200, {"result": {"bindings": [{"name": "SEC", "type": "secret_text"}, {"name": "ANNOUNCEMENT", "type": "plain_text", "text": "hi"}]}}
                return True, 200, {"result": {"extra_readonly_field": "should_not_echo", "bindings": [{"name": "SEC", "type": "secret_text", "text": "secret-val"}, {"name": "ANNOUNCEMENT", "type": "plain_text", "text": "old"}]}}
            return True, 200, {"result": {}}

        with patch.object(server, "_cf_api_request", side_effect=fake_cf_req):
            ver = server.cf_fleet_action({"action": "verify", "api_token": "tok"})
            self.assertEqual(ver["default_account_id"], "acct12345678")

            ov = server.cf_fleet_action({"action": "overview", "api_token": "tok"})
            self.assertEqual(ov["summary"]["workers_count"], 1)
            self.assertEqual(ov["workers"][0]["workers_dev_url"], "https://gam-worker.myteam.workers.dev")
            self.assertEqual(ov["summary"]["zones_count"], 1)

            ws = server.cf_fleet_action({"action": "worker-settings", "api_token": "tok", "account_id": "acct12345678", "script_name": "gam-worker"})
            sec = next(b for b in ws["bindings"] if b["name"] == "SEC")
            self.assertTrue(sec["masked"])
            self.assertEqual(sec["text"], "")

            up = server.cf_fleet_action({
                "action": "update-worker-vars",
                "api_token": "tok",
                "account_id": "acct12345678",
                "script_name": "gam-worker",
                "vars": {"ANNOUNCEMENT": "hi"},
            })
            self.assertEqual(len(up["bindings"]), 2)

            dns = server.cf_fleet_action({"action": "list-dns", "api_token": "tok", "zone_id": "zone12345678"})
            self.assertEqual(dns["records"][0]["name"], "api.example.org")

            up_dns = server.cf_fleet_action({
                "action": "upsert-dns",
                "api_token": "tok",
                "zone_id": "zone12345678",
                "record": {"type": "A", "name": "api", "content": "1.2.3.4"},
            })
            self.assertEqual(up_dns["record"]["id"], "rec12345678")

    def test_probe_openai_access_token_uses_wham_usage_and_app_headers(self):
        captured = []

        def fake_get(url, headers=None, **kwargs):
            captured.append((url, dict(headers or {})))
            return 200, {"plan_type": "plus"}, ""

        tok = _fake_jwt({"email": "u@example.com", "https://api.openai.com/auth": {"chatgpt_account_id": "acct-xyz"}})
        with patch.object(server, "http_get_json_status", side_effect=fake_get):
            res = server.probe_openai_access_token(tok)
        self.assertEqual(res["status"], "active")
        self.assertEqual(res["plan_type"], "plus")
        self.assertEqual(captured[0][0], server.CHATGPT_WHAM_USAGE_URL)
        self.assertEqual(captured[0][1].get("x-openai-target-path"), "/backend-api/wham/usage")
        self.assertEqual(captured[0][1].get("Chatgpt-Account-Id"), "acct-xyz")
        self.assertTrue(captured[0][1].get("oai-device-id"))


if __name__ == "__main__":
    unittest.main()
