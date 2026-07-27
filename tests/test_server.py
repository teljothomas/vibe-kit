import tempfile
import unittest
from pathlib import Path

from providers import LocalPlanningProvider
from server import AIOSStore


class AIOSStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.store = AIOSStore(Path(self.temp_directory.name) / "workspace.json", LocalPlanningProvider())
        self.store.bootstrap()
        self.project_id = self.store.snapshot()["projects"][0]["id"]

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_phase_must_pass_a_human_gate_before_next_phase_runs(self):
        first_run = self.store.run_phase(self.project_id, "vision")
        self.assertEqual(first_run["status"], "in_review")

        blocked = self.store.run_phase(self.project_id, "business_architecture")
        self.assertEqual(blocked["status"], "blocked")
        self.assertTrue(blocked["blockers"])

        self.store.gate_phase(self.project_id, "vision", "accepted", "Asha", "Vision reviewed against product outcomes.")
        second_run = self.store.run_phase(self.project_id, "business_architecture")
        self.assertEqual(second_run["status"], "in_review")

    def test_context_retrieval_returns_traceable_knowledge(self):
        context = self.store.context(self.project_id, "knowledge architecture context", budget=5)
        self.assertLessEqual(len(context["items"]), 5)
        self.assertTrue(any(item["title"] == "Knowledge Engine" for item in context["items"]))
        self.assertGreater(context["token_budget"], 0)

    def test_new_knowledge_is_persisted(self):
        created = self.store.add_knowledge(self.project_id, {"title": "Security baseline", "content": "Every critical action requires a traceable human decision.", "kind": "requirement"})
        project = self.store.project(self.project_id)
        self.assertIn(created["id"], {item["id"] for item in project["knowledge"]})


if __name__ == "__main__":
    unittest.main()
