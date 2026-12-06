import json
import unittest
from unittest.mock import patch

import server


class PoolAndProvisionTests(unittest.TestCase):
    def test_push_items_to_pool_pushes_to_cpa_with_safe_filename_and_headers(self):
        calls = []

        def fake_http(url, *, method="GET", data=None, headers=None, timeout=20, max_bytes=262144, allow_redirects=False, allow_private=False):
            calls.append({
                "url": url,
                "method": method,
                "data": data,
                "headers": headers,
                "allow_private": allow_private,
            })
            return 200, '{"status":"ok"}'

        with patch("server._safe_external_http_text", side_effect=fake_http):
            res = server.push_items_to_pool({
                "target_type": "cpa",
                "endpoint": "http://127.0.0.1:8317/management.html",
                "token": "mgmt-secret",
                "items": [{"email": "user@example.com", "auth_file": {"access_token": "at-1"}}],
            })
        self.assertEqual(res["success"], True)
        self.assertEqual(res["pushed"], 1)
        self.assertEqual(res["failed"], 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["method"], "POST")
        self.assertEqual(calls[0]["allow_private"], True)
        self.assertEqual(calls[0]["url"], "http://127.0.0.1:8317/v0/management/auth-files?name=user%40example.com.json")
        self.assertEqual(calls[0]["headers"]["X-Management-Key"], "mgmt-secret")
        self.assertEqual(json.loads(calls[0]["data"].decode("utf-8")), {"access_token": "at-1"})

    def test_push_items_to_pool_pushes_to_sub2api_data_import_and_txt_lines(self):
        captured = {}

        def fake_http(url, *, method="GET", data=None, headers=None, **_kwargs):
            captured["url"] = url
            captured["data"] = data
            captured["headers"] = headers
            return 200, '{"code":0,"message":"success","data":{"account_created":1,"account_failed":0,"errors":[]}}'

        with patch("server._safe_external_http_text", side_effect=fake_http):
            res = server.push_items_to_pool({
                "target_type": "sub2api",
                "endpoint": "https://sub2api.example.com",
                "token": "admin-jwt-tok",
                "items": [{
                    "email": "a@outlook.com",
                    "auth_file": {
                        "email": "a@outlook.com",
                        "access_token": "at-1",
                        "refresh_token": "rt-1",
                        "account_id": "acct-1",
                    },
                }],
            })
        self.assertEqual(res["success"], True)
        self.assertEqual(res["pushed"], 1)
        self.assertEqual(res["failed"], 0)
        self.assertEqual(captured["url"], "https://sub2api.example.com/api/v1/admin/accounts/data")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer admin-jwt-tok")
        sent = json.loads(captured["data"].decode("utf-8"))
        self.assertEqual(sent["data"]["type"], "sub2api-data")
        self.assertEqual(sent["data"]["version"], 1)
        self.assertEqual(sent["data"]["accounts"][0]["platform"], "openai")
        self.assertEqual(sent["data"]["accounts"][0]["type"], "oauth")
        self.assertEqual(sent["data"]["accounts"][0]["credentials"]["access_token"], "at-1")
        self.assertEqual(sent["data"]["accounts"][0]["credentials"]["chatgpt_account_id"], "acct-1")

        # Sub2API error code!=0 should fail loudly
        with patch("server._safe_external_http_text", return_value=(200, '{"code":400,"message":"invalid data"}')):
            with self.assertRaises(RuntimeError):
                server.push_items_to_pool({
                    "target_type": "sub2api",
                    "endpoint": "https://sub2api.example.com",
                    "token": "admin-jwt-tok",
                    "items": [{"email": "a@outlook.com", "access_token": "at-1"}],
                })

        # Webhook + txt-lines still sends raw 4-part lines
        with patch("server._safe_external_http_text", side_effect=fake_http):
            txt_res = server.push_items_to_pool({
                "target_type": "webhook",
                "payload_format": "txt-lines",
                "endpoint": "https://hook.example.com/import",
                "items": [{
                    "email": "a@outlook.com",
                    "source": "microsoft",
                    "password": "pwd",
                    "client_id": "cid",
                    "refresh_token": "rt",
                    "category": "存活",
                }],
            })
        self.assertEqual(txt_res["pushed"], 1)
        self.assertEqual(captured["data"].decode("utf-8"), "a@outlook.com----pwd----cid----rt----存活")

    def test_provision_mailbox_address_supports_icloud_and_cfmail(self):
        icloud_resp = json.dumps({
            "code": 1,
            "data": {
                "email": "new1@icloud.com",
                "share_token": "tok-share-1",
            },
        })
        with patch("server._safe_external_http_text", return_value=(200, icloud_resp)) as mocked_http:
            res = server.provision_mailbox_address({
                "provider": "icloud",
                "base_url": "https://icloud-mail.example",
                "api_key": "ic-key",
                "mail_type": "icloud-code",
                "service": "openai",
            })
        self.assertEqual(res["success"], True)
        self.assertEqual(res["account"]["mode"], "icloud-api")
        self.assertEqual(res["account"]["email"], "new1@icloud.com")
        self.assertEqual(res["account"]["imap_host"], "https://icloud-mail.example/api/share/tok-share-1")
        self.assertEqual(res["account"]["password"], "")
        self.assertIn("share=1", mocked_http.call_args[0][0])

        cfmail_resp = json.dumps({"address": "t1@temp.example.com", "jwt": "jwt-new-1"})
        with patch("server._safe_external_http_text", return_value=(200, cfmail_resp)) as mocked_http:
            cf_res = server.provision_mailbox_address({
                "provider": "cfmail",
                "base_url": "https://temp.example.com",
                "site_password": "site-sec",
            })
        self.assertEqual(cf_res["success"], True)
        self.assertEqual(cf_res["account"]["source"], "temp")
        self.assertEqual(cf_res["account"]["email"], "t1@temp.example.com")
        self.assertEqual(cf_res["account"]["jwt"], "jwt-new-1")
        self.assertEqual(mocked_http.call_args[0][0], "https://temp.example.com/api/new_address")


if __name__ == "__main__":
    unittest.main()
