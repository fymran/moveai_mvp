import os
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


class MoveAIAppUITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "ui_test.db"
        self._old_db_env = os.environ.get("MOVEAI_DB_PATH")
        os.environ["MOVEAI_DB_PATH"] = str(self.db_path)

    def tearDown(self):
        if self._old_db_env is None:
            os.environ.pop("MOVEAI_DB_PATH", None)
        else:
            os.environ["MOVEAI_DB_PATH"] = self._old_db_env
        self.temp_dir.cleanup()

    def test_simulation_benchmark_renders_kpis_and_echarts_without_errors(self):
        at = AppTest.from_file(APP_PATH, default_timeout=15).run()
        self.assertFalse(at.exception, f"Unexpected exception: {at.exception}")
        # 4 sidebar snapshot metrics + 4 main simulation KPI metrics = 8 metrics
        self.assertEqual(len(at.metric), 8)
        self.assertEqual(len(at.echarts_chart), 3)

    def test_end_to_end_passenger_operator_driver_ui_workflow(self):
        at = AppTest.from_file(APP_PATH, default_timeout=15).run()
        self.assertFalse(at.exception)

        # 1. Switch to Passenger portal and submit a ride request
        at.segmented_control(key="workspace_selector").set_value("Passenger portal").run()
        self.assertFalse(at.exception, f"Passenger view exception: {at.exception}")
        at.form_submit_button[0].click().run()
        self.assertFalse(at.exception, f"Passenger submit exception: {at.exception}")
        self.assertTrue(at.success)

        # 2. Switch to Operator console, generate draft plan, review, approve, and dispatch shuttle
        at.segmented_control(key="workspace_selector").set_value("Operator console").run()
        self.assertFalse(at.exception, f"Operator view exception: {at.exception}")

        at.button(key="gen_draft_btn").click().run()
        self.assertFalse(at.exception, f"Generate draft exception: {at.exception}")

        # Check the mandatory review checkbox and approve the run
        review_boxes = [cb for cb in at.checkbox if cb.key and cb.key.startswith("review_plan_")]
        self.assertEqual(len(review_boxes), 1)
        run_id = review_boxes[0].key.removeprefix("review_plan_")
        review_boxes[0].check().run()
        self.assertFalse(at.exception)

        at.button(key=f"approve_btn_{run_id}").click().run()
        self.assertFalse(at.exception, f"Approve run exception: {at.exception}")

        # Dispatch Route V01 to default available shuttle & driver
        at.button(key=f"assign_btn_{run_id}_V01").click().run()
        self.assertFalse(at.exception, f"Dispatch exception: {at.exception}")

        # 3. Switch to Driver manifest, start trip, complete pickup and Transit Station drop-off
        at.segmented_control(key="workspace_selector").set_value("Driver manifest").run()
        self.assertFalse(at.exception, f"Driver view exception: {at.exception}")

        start_buttons = [b for b in at.button if b.key and b.key.startswith("start_trip_")]
        self.assertEqual(len(start_buttons), 1)
        start_buttons[0].click().run()
        self.assertFalse(at.exception, f"Driver start exception: {at.exception}")

        # Complete Stop 1 (pickup) and Stop 2 (Transit Station drop-off)
        at.form_submit_button[0].click().run()
        self.assertFalse(at.exception, f"Driver stop 1 exception: {at.exception}")
        at.form_submit_button[0].click().run()
        self.assertFalse(at.exception, f"Driver stop 2 exception: {at.exception}")

        # Sidebar 'Completed rides' metric should now reflect 1 completed request
        self.assertEqual(at.sidebar.metric[3].value, "1")


if __name__ == "__main__":
    unittest.main()
