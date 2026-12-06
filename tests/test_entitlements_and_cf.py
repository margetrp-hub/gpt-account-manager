import unittest
from unittest.mock import patch

import server
from cpa_client import CpaClient
from refresh_lifecycle_service import RefreshLifecycleService


class EntitlementsAndCfTests(unittest.TestCase):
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
        self.assertEqual(ent["billing_period"], "monthly")
        self.assertEqual(ent["expires_at"], "2026-12-31T00:00:00Z")
        self.assertTrue(ent["will_renew"])
        self.assertEqual(ent["workspace_count"], 2)
        self.assertIn("codex", ent["features"])
        self.assertIn("deep_research", ent["features"])

    def test_evaluate_plus_promo_eligibility_covers_trial_discount_history_and_active(self):
        free_state = {"plan_type": "free", "has_active_subscription": False, "has_had_subscription": False, "raw_promo_hints": []}

        # 1. Explicit 0-yuan free trial from promotions API
        trial_res = server.evaluate_plus_promo_eligibility(
            free_state,
            promo_data={"promotions": [{"id": "trial30", "name": "30-day Free Trial", "free_trial": True, "trial_days": 30}]},
            promo_http_statuses=[200],
        )
        self.assertEqual(trial_res["promo_status"], "free_trial_eligible")
        self.assertIn("0元试用可用", trial_res["promo_label"])
        self.assertEqual(trial_res["promo_evidence"], "verified_api")

        # 2. Explicit Plus discount from promotions API
        disc_res = server.evaluate_plus_promo_eligibility(
            free_state,
            promo_data={"offers": [{"title": "Plus 50% Off", "percent_off": 50}]},
            promo_http_statuses=[200],
        )
        self.assertEqual(disc_res["promo_status"], "discount_eligible")
        self.assertIn("50%", disc_res["promo_label"])

        # 3. Free account with no history and empty 200 -> candidate_new_account (inferred)
        new_acct = server.evaluate_plus_promo_eligibility(free_state, promo_data={"promotions": []}, promo_http_statuses=[200])
        self.assertEqual(new_acct["promo_status"], "candidate_new_account")
        self.assertEqual(new_acct["promo_evidence"], "inferred_history")

        # 4. Old account with subscription history -> not_eligible
        old_acct = server.evaluate_plus_promo_eligibility(
            {**free_state, "has_had_subscription": True},
            promo_data={"promotions": []},
            promo_http_statuses=[200],
        )
        self.assertEqual(old_acct["promo_status"], "not_eligible")

        # 5. Active Plus account -> already_subscribed
        active_res = server.evaluate_plus_promo_eligibility({"plan_type": "plus", "has_active_subscription": True})
        self.assertEqual(active_res["promo_status"], "already_subscribed")

    def test_check_account_subscriptions_with_promo_and_entitlements(self):
        def fake_http_get(url, **kwargs):
            if "accounts/check" in url:
                return 200, {
                    "accounts": {
                        "default": {
                            "account": {"id": "acct-free-1", "plan_type": "free", "features": ["gpt5", "search"]},
                            "entitlement": {"subscription_plan": "free", "has_active_subscription": False},
                        }
                    }
                }, ""
            if "subscriptions" in url:
                return 200, {"is_eligible_for_free_trial": True, "trial_days": 30}, ""
            return 200, {}, ""

        with (
            patch.object(server, "require_login_proxy_url", return_value="http://127.0.0.1:9999"),
            patch.object(server, "http_get_json_status", side_effect=fake_http_get),
        ):
            res = server.check_account_subscriptions({
                "proxy_url": "http://127.0.0.1:9999",
                "fingerprint": "Mozilla/5.0",
                "risk_confirmed": True,
                "check_promo": True,
                "items": [{"id": "1", "email": "trial@example.com", "access_token": "hdr.e30.sig"}],
            })

        self.assertTrue(res["success"])
        self.assertEqual(res["summary"]["free_trial_eligible"], 1)
        row = res["results"][0]
        self.assertEqual(row["status"], "free")
        self.assertEqual(row["promo_status"], "free_trial_eligible")
        self.assertIn("gpt5", row["features"])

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
                    return True, 200, {"result": {"bindings": [{"name": "SEC", "type": "secret_text"}, {"name": "ANNOUNCEMENT", "type": "plain_text", "text": "hi"}]}}
                return True, 200, {"result": {"bindings": [{"name": "SEC", "type": "secret_text", "text": "secret-val"}, {"name": "ANNOUNCEMENT", "type": "plain_text", "text": "old"}]}}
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


if __name__ == "__main__":
    unittest.main()
