"""Offline regression checks. Run with uv run python -m unittest discover -s launch_app."""

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from scoring import payback


class BreakEvenTest(unittest.TestCase):
    def test_exact_threshold_and_no_margin(self):
        exact = payback(1000, 100, 9.5, 26, 30, 17290)
        self.assertEqual(exact["break_even_per_day"], 100)
        self.assertEqual(exact["profit"], 0)
        self.assertIsNone(exact["months"])
        self.assertIsNone(payback(1000, 100, 10, 26, 100, 100)["break_even_per_day"])

    def test_missing_costs(self):
        result = payback(1000, 220, 9, 26, 30, 0)
        for field in ("profit", "months", "break_even_per_day"):
            self.assertIsNone(result[field])


class SavedDemoTest(unittest.TestCase):
    def click(self, label):
        next(b for b in self.app.button if b.label.startswith(label)).click().run()
        self.assertFalse(self.app.exception)

    def setUp(self):
        self.app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=10).run()
        self.app.radio[0].set_value("Saved results").run()
        self.click("Profile my customers (saved")
        self.click("Next:")
        self.click("Score my neighborhoods (saved")

    def test_demo_and_navigation(self):
        app = self.app
        self.assertIn("Ballard", app.success[0].value)
        app.slider(key="w_cost").set_value(60).run()
        self.assertIn("Columbia City", app.success[0].value)
        self.click("Reset")
        self.click("Next:")
        self.click("Build my launch checklist (saved")
        self.assertEqual(app.session_state["page_money"]["break_even_per_day"], 123)
        customers = next(s for s in app.slider if s.label == "Customers per day")
        customers.set_value(123).run()
        self.assertTrue(any("right at the target" in t.value for t in app.info))
        next(n for n in app.number_input if "Staff (" in n.label).set_value(18176)
        app.number_input(key="money-spend").set_value(10.0)
        next(s for s in app.slider if s.label == "Customers per day").set_value(130).run()
        self.assertIn("2 below target", app.error[0].value)
        self.assertEqual(app.session_state["page_money"]["monthly_profit"], -340)
        next(s for s in app.slider if s.label == "Customers per day").set_value(140).run()
        self.assertIn("8 above target", app.success[0].value)
        self.assertEqual(app.session_state["page_money"]["monthly_profit"], 1480)
        app.checkbox[0].check().run()
        previous = app.session_state["page_money"]
        self.click("Next:")
        self.click("Plan my next locations (saved")
        self.assertTrue(app.get("deck_gl_json_chart"))
        self.click("← Launch")
        self.assertTrue(app.checkbox[0].value)
        self.assertEqual(app.session_state["page_money"], previous)
        self.assertTrue(app.session_state["money_open"])  # the right panel starts open
        self.assertEqual(app.session_state["page_money"], previous)
        app.button(key="close-money").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["page_money"], previous)
        for cost in app.number_input:
            if cost.label.endswith("(monthly)"):
                cost.set_value(0)
        app.run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state["page_money"]["monthly_profit"])
        self.assertFalse({"Monthly profit", "Earned back in"} & {m.label for m in app.metric})
        self.click("Payback")  # the tab on the right edge reopens the panel
        self.assertTrue(app.session_state["money_open"])
        self.assertFalse(app.exception)

    def test_no_weights_and_wrong_first_site(self):
        app = self.app
        for slider in app.slider:
            if str(slider.key).startswith("w_"):
                slider.set_value(0)
        app.run()
        self.assertIn("Raise at least one", app.warning[0].value)
        self.assertFalse(any("Top pick" in m.value for m in app.success))
        self.assertFalse(app.get("deck_gl_json_chart"))
        self.click("Reset")
        app.selectbox(key="chosen_pick").select("Columbia City").run()
        self.click("Next:")
        self.click("Build my launch checklist (saved")
        self.assertIn("Ballard", app.warning[0].value)
        self.assertFalse(app.metric)
        self.click("Next:")
        self.click("Plan my next locations (saved")
        self.assertIn("starts in Ballard", app.warning[0].value)
        self.assertFalse(app.get("deck_gl_json_chart"))


if __name__ == "__main__":
    unittest.main()
