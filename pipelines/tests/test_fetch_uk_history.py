from email.message import Message
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from pipelines.fetch_uk_history import DOCUMENT_API, PUBLIC_API, CompaniesHouse


class CompaniesHouseTest(TestCase):
    def test_api_credential_does_not_follow_the_document_redirect(self):
        client = CompaniesHouse("example-test-key")
        url = DOCUMENT_API + "/document/example/content"
        headers = Message()
        headers["Location"] = "https://example.ch.gov.uk/example.pdf"
        redirect = HTTPError(url, 302, "Found", headers, BytesIO())
        with patch.object(client, "open", side_effect=[redirect, BytesIO(b"%PDF-1.6")]) as request, patch("time.sleep"):
            self.assertEqual(client.request(url, "application/pdf", allow_redirect=True), b"%PDF-1.6")
        original, download = (call.args[0] for call in request.call_args_list)
        self.assertIsNotNone(original.get_header("Authorization"))
        self.assertIsNone(download.get_header("Authorization"))

    def test_wrong_document_host_is_rejected_before_credentials_are_sent(self):
        client = CompaniesHouse("example-test-key")
        with patch.object(client, "open") as request:
            with self.assertRaisesRegex(ValueError, "Invalid Companies House document reference"):
                client.document("https://example.com/document/example")
            request.assert_not_called()

    def test_filing_history_uses_the_offsets_returned_by_page_lengths(self):
        client = CompaniesHouse("example-test-key")
        pages = ({"total_count": 2, "items": [{"transaction_id": "first"}]},
                 {"total_count": 2, "items": [{"transaction_id": "second"}]})
        with patch.object(client, "get_json", side_effect=pages) as request:
            self.assertEqual([item["transaction_id"] for item in client.accounts("06059130")],
                             ["first", "second"])
        self.assertEqual([call.args[0] for call in request.call_args_list], [
            PUBLIC_API + "/company/06059130/filing-history?category=accounts&items_per_page=100&start_index=0",
            PUBLIC_API + "/company/06059130/filing-history?category=accounts&items_per_page=100&start_index=1",
        ])
