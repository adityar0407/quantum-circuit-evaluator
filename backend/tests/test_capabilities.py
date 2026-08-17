from __future__ import annotations

import unittest
from unittest.mock import patch

from backend.api.routes.capabilities import _qdk_status
from backend.api.routes.capabilities import architecture_capabilities
from backend.api.routes.capabilities import resource_estimation_capabilities


class TestCapabilitiesRoutes(unittest.TestCase):
    def test_architecture_capabilities_returns_presets(self) -> None:
        payload = architecture_capabilities()

        self.assertIn("architectures", payload)
        self.assertGreater(len(payload["architectures"]), 0)

    def test_resource_estimation_capabilities_reports_unavailable_without_fallback(self) -> None:
        with patch("backend.api.routes.capabilities._qdk_status", return_value=(False, None, "qdk.qre is missing")):
            payload = resource_estimation_capabilities()

        self.assertFalse(payload["estimator"]["available"])
        self.assertFalse(payload["estimator"]["fallback_available"])
        self.assertEqual(payload["estimator"]["unavailable_reason"], "qdk.qre is missing")

    def test_resource_estimation_capabilities_exposes_native_operations(self) -> None:
        payload = resource_estimation_capabilities()

        self.assertEqual(payload["estimator"]["key"], "microsoft_qre")
        self.assertEqual(payload["estimator"]["api"], "qdk.qre.Trace.estimate")
        self.assertTrue(payload["estimator"]["available"])
        self.assertIsNotNone(payload["estimator"]["package_version"])
        self.assertIn("native_operations", payload)
        self.assertIn("CX", payload["native_operations"])
        self.assertIn("SX", payload["native_operations"])
        self.assertIn("SWAP", payload["native_operations"])

    def test_qdk_status_is_concrete(self) -> None:
        available, version, reason = _qdk_status()
        self.assertTrue(available)
        self.assertIsNotNone(version)
        self.assertIsNone(reason)

    def test_qdk_status_fails_closed_when_required_imports_are_unavailable(self) -> None:
        with patch.dict("sys.modules", {"qdk.qre": None}):
            available, version, reason = _qdk_status()

        self.assertFalse(available)
        self.assertIsNone(version)
        self.assertIn("imports failed", reason or "")


if __name__ == "__main__":
    unittest.main()
