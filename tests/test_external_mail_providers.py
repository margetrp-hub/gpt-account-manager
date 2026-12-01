import json
import unittest
from unittest.mock import patch

import server


class ExternalMailProvidersTests(unittest.TestCase):
    def test_extract_codes_filters_css_noise_and_supports_dash_codes(self):
        noisy = """
        <style>
          .box { color: #123456; width: 100px; height: 200px; border-radius: 12px; }
        </style>
        <p>Your ChatGPT verification code is <strong>482915</strong>. Color #654321 should be ignored.</p>
        <p>Or enter backup code: ABCD-1234 within 10 minutes.</p>
        """
        codes = server.extract_codes(noisy)
        self.assertIn("482915", codes)
        self.assertIn("ABCD-1234", codes)
        self.assertNotIn("123456", codes)
        self.assertNotIn("654321", codes)

    def test_extract_codes_from_structured_payload_prefers_code_fields(self):
        payload = {
            "status": "ok",
            "data": {
                "code": "918273",
                "text": "Other reference number 111222 is secondary, code is 918273.",
            },
        }
        codes, texts = server.extract_codes_from_structured_payload(payload)
        self.assertGreaterEqual(len(codes), 1)
        self.assertEqual(codes[0], "918273")
        self.assertTrue(any("111222" in t for t in texts))

    def test_parse_generic_account_lines_supports_url_only_and_explicit_modes(self):
        text = "\n".join([
            "apple1@icloud.com----https://icloud.example/s/token-abc----Apple号段",
            "ext1@example.com----https://api.example.com/code?email={email}&token={token}----external-api----外部组",
            "apple2@icloud.com----secret-api-key----https://icloud.example/api/user/mail----icloud-api----API组",
        ])
        accounts, errors = server.parse_generic_account_lines(text)
        self.assertEqual(errors, [])
        self.assertEqual(len(accounts), 3)

        self.assertEqual(accounts[0].email, "apple1@icloud.com")
        self.assertEqual(accounts[0].mode, "icloud-api")
        self.assertEqual(accounts[0].password, "")
        self.assertEqual(accounts[0].imap_host, "https://icloud.example/s/token-abc")
        self.assertEqual(accounts[0].label, "Apple号段")

        self.assertEqual(accounts[1].email, "ext1@example.com")
        self.assertEqual(accounts[1].mode, "external-api")
        self.assertEqual(accounts[1].label, "外部组")

        self.assertEqual(accounts[2].email, "apple2@icloud.com")
        self.assertEqual(accounts[2].mode, "icloud-api")
        self.assertEqual(accounts[2].password, "secret-api-key")
        self.assertEqual(accounts[2].label, "API组")

    def test_fetch_icloud_api_messages_supports_share_link_and_user_mail_api(self):
        share_account = server.GenericMailAccount(
            email="apple1@icloud.com",
            password="",
            mode="icloud-api",
            imap_host="https://icloud.example/s/abc123",
        )
        share_json = json.dumps({
            "data": [{
                "id": "m-share-1",
                "from": "noreply@tm.openai.com",
                "subject": "Your ChatGPT code is 654987",
                "textBody": "Enter verification code 654987",
                "created_at": "2026-12-01T10:00:00Z",
            }],
        })
        with patch("server._safe_external_http_text", return_value=(200, share_json)) as mocked_http:
            messages = server.fetch_icloud_api_messages(share_account, limit=10)
        self.assertEqual(mocked_http.call_args[0][0], "https://icloud.example/s/abc123")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["provider"], "icloud-api")
        self.assertIn("654987", messages[0]["codes"])

        api_account = server.GenericMailAccount(
            email="apple2@icloud.com",
            password="key-xyz",
            mode="icloud-api",
            imap_host="https://icloud.example",
        )
        api_json = json.dumps({
            "code": 1,
            "data": [{
                "id": "m-api-1",
                "sender": "openai",
                "subject": "Verification",
                "code": "778899",
            }],
        })
        with patch("server._safe_external_http_text", return_value=(200, api_json)) as mocked_http:
            api_messages = server.fetch_icloud_api_messages(api_account, limit=10)
        called_url = mocked_http.call_args[0][0]
        self.assertIn("/api/user/mail?", called_url)
        self.assertIn("email=apple2%40icloud.com", called_url)
        self.assertIn("apikey=key-xyz", called_url)
        self.assertEqual(len(api_messages), 1)
        self.assertEqual(api_messages[0]["codes"][0], "778899")

    def test_fetch_external_api_messages_substitutes_placeholders_and_extracts_code(self):
        account = server.GenericMailAccount(
            email="u@example.com",
            password="tok 123",
            mode="external-api",
            imap_host="https://ext.example/api?email={email}&token={token}",
        )
        raw_payload = json.dumps({
            "otp": "314159",
            "message": "Your code is 314159",
        })
        with patch("server._safe_external_http_text", return_value=(200, raw_payload)) as mocked_http:
            messages = server.fetch_external_api_messages(account, limit=5)
        called_url = mocked_http.call_args[0][0]
        self.assertEqual(called_url, "https://ext.example/api?email=u%40example.com&token=tok%20123")
        self.assertEqual(mocked_http.call_args[1]["headers"], {})
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["provider"], "external-api")
        self.assertEqual(messages[0]["codes"][0], "314159")

    def test_fetch_temp_messages_prefers_parsed_mails_and_falls_back_on_404(self):
        address = server.TempAddress(
            email="temp@example.com",
            jwt="jwt-token",
            base_url="https://temp.example.com",
        )
        called_urls = []

        def fake_request(url, _address):
            called_urls.append(url)
            if "/api/parsed_mails" in url:
                raise FileNotFoundError("404 Not Found")
            return {
                "results": [{
                    "id": "t-1",
                    "source": "noreply@tm.openai.com",
                    "subject": "Your ChatGPT code is 556677",
                    "text": "Verification code: 556677",
                    "created_at": "2026-12-01T12:00:00Z",
                }],
            }

        with patch("server._request_temp_mails_endpoint", side_effect=fake_request):
            messages = server.fetch_temp_messages(address, limit=10)
        self.assertEqual(len(called_urls), 2)
        self.assertIn("/api/parsed_mails?", called_urls[0])
        self.assertIn("/api/mails?", called_urls[1])
        self.assertEqual(len(messages), 1)
        self.assertIn("556677", messages[0]["codes"])


if __name__ == "__main__":
    unittest.main()
