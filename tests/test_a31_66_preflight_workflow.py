import unittest
from pathlib import Path


WORKFLOW = Path(__file__).parents[1] / ".github/workflows/a31-6.6-preflight.yml"


class PreflightWorkflowContractTests(unittest.TestCase):
    def test_artifact_round_trip_has_one_permissions_map_and_token(self):
        text = WORKFLOW.read_text()
        self.assertEqual(text.count("\npermissions:\n"), 1)
        self.assertIn("  actions: read\n", text)
        self.assertIn("  contents: read\n", text)
        self.assertIn("          github-token: ${{ github.token }}\n", text)


if __name__ == "__main__":
    unittest.main()
