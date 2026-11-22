"""A reachable HTTPS listener can still have stale or mismatched manager data."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import json
import ssl
import unittest
from unittest.mock import patch

from robot_deployment.web_service import browser_status


class BrowserStatusTests(unittest.TestCase):
    site = dict(robot_id="robot", network=dict(hostname="localhost", web_port=8443),
                credentials=dict(tls_certificate_file="/test/cert"))

    @patch("robot_deployment.web_service.HTTPSConnection")
    @patch("robot_deployment.web_service.ssl.create_default_context")
    def test_status_requires_current_identity_and_freshness(self, context, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        for fresh, revision, expected in ((True, "selected", "fresh"), (False, "selected", "stale"),
                                          (True, "another", "different profile")):
            with self.subTest(expected=expected):
                response.read.return_value = json.dumps(dict(api_version=1, fresh=fresh, robot_id="robot",
                                                             config_revision=revision)).encode()
                result = browser_status(self.site, "selected")
                self.assertEqual(result, dict(https="verified", manager_data=expected))
        response.read.return_value = b"{}"
        self.assertEqual(browser_status(self.site, "selected")["https"], "unavailable")
        context.assert_called_with(cafile="/test/cert")

    @patch("robot_deployment.web_service.ssl.create_default_context")
    def test_certificate_error_is_visible(self, context):
        context.side_effect = ssl.SSLError("certificate verify failed")
        result = browser_status(self.site, "selected")
        self.assertEqual(result["https"], "unavailable")
        self.assertIn("certificate verify failed", result["reason"])
