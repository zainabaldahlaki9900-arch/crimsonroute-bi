import unittest
from crimson_engine import *

class TestCrimson(unittest.TestCase):
    def setUp(self):
        self.p = RoutePortfolio(sample_records())

    def test_initial(self):
        self.assertEqual(len(self.p), 10)
        self.assertIsInstance(self.p.find("CR-101"), StandardRoute)
        self.assertIsInstance(self.p.find("CR-102"), ExpressRoute)

    def test_manual_formula(self):
        r = self.p.find("CR-101")
        m = r.metrics()
        self.assertAlmostEqual(m["revenue"], 46*3.8)
        self.assertAlmostEqual(m["cost"], 54/12*.91 + 5*4.5 + 46*.15 + 9)
        self.assertAlmostEqual(m["profit"], m["revenue"]-m["cost"])

    def test_polymorphism(self):
        self.assertEqual(self.p.find("CR-101").handling_rate(), .15)
        self.assertEqual(self.p.find("CR-102").handling_rate(), .65)

    def test_aggregate(self):
        t = DecisionEngine.report(self.p)["totals"]
        self.assertAlmostEqual(t["profit"], t["revenue"]-t["cost"])
        self.assertAlmostEqual(t["completion"], 100*t["delivered"]/t["planned"])

    def test_add_duplicate(self):
        with self.assertRaises(ValueError):
            self.p.add(Route.from_dict(sample_records()[0]))
        new = sample_records()[0] | {"route_id":"CR-999"}
        self.p.add(Route.from_dict(new))
        self.assertEqual(len(self.p), 11)

    def test_atomic_update(self):
        with self.assertRaises(ValueError):
            self.p.update("CR-101", {"delivered":999})
        self.assertEqual(self.p.find("CR-101").delivered,46)
        self.p.update("CR-101", {"delivered":45})
        self.assertEqual(self.p.find("CR-101").delivered,45)

    def test_delete(self):
        self.p.delete("CR-101")
        self.assertEqual(len(self.p),9)
        self.assertIsNone(self.p.find("CR-101"))
        self.assertEqual(self.p.audit[-1],("DELETE","CR-101"))

    def test_invalid_efficiency(self):
        with self.assertRaises(ValueError):
            Route.from_dict(sample_records()[0] | {"efficiency":0})

    def test_invalid_branch(self):
        with self.assertRaises(ValueError):
            Route.from_dict(sample_records()[0] | {"branch":"Invalid"})

    def test_filter(self):
        self.assertEqual(len(self.p.filter("Aqaba")),2)
        self.assertEqual(len(self.p.filter(query="CR-108")),1)

    def test_scenario(self):
        a=DecisionEngine.report(self.p)["totals"]
        b=DecisionEngine.report(self.p,20)["totals"]
        self.assertAlmostEqual(a["profit"]-b["profit"],a["fuel"]*.2)

    def test_no_revenue(self):
        route=Route.from_dict(sample_records()[0] | {"delivered":0})
        self.assertIsNone(route.metrics()["margin"])
        self.assertEqual(route.metrics()["status"],"Loss")

    def test_empty(self):
        t=DecisionEngine.report([])["totals"]
        self.assertEqual(t["profit"],0)
        self.assertIsNone(t["completion"])

    def test_break_even(self):
        self.assertEqual(DecisionEngine.break_even(self.p.find("CR-101")),10)
        self.assertIsNone(DecisionEngine.break_even(self.p.find("CR-105")))

    def test_csv(self):
        self.assertEqual(len(self.p.export_csv().splitlines()),11)
    def test_course_operations(self):
        d=course_demo(self.p)
        self.assertTrue(d["has_report"])
        self.assertEqual(d["next_task"],"PRIORITY")

    def test_all_course_types(self):
        d=course_coverage_lab(self.p)
        self.assertEqual(len(d["types"]),15)
        self.assertTrue(all(k == v for k,v in d["types"].items()))
        self.assertTrue(d["manifest_ok"])
        self.assertEqual(d["hub_offset"],5)
        self.assertEqual(d["casts"],(2,2.0))

    def test_course_operators(self):
        d=course_coverage_lab(self.p)
        self.assertEqual(d["arithmetic"],(19,11,60,3.75,3,3,225))
        self.assertEqual(d["comparisons"],(False,True,True,False,True,False))
        self.assertEqual(d["logical"],(True,True,True))
        self.assertEqual(d["flags"],(3,1))

    def test_course_business_exercises(self):
        d=course_coverage_lab(self.p)
        self.assertEqual(d["contribution"],90)
        self.assertEqual(d["handling_cost"],150)
        self.assertAlmostEqual(d["final_invoice"],135.0)
        self.assertEqual(d["calendar"],"Weekend")
        self.assertEqual(d["performance"],["Pass","Review","Pass"])
        self.assertEqual(d["direction"],"Unchanged")

    def test_course_lists(self):
        d=course_coverage_lab(self.p)
        self.assertEqual(d["first_third"],("CR-101","CR-103"))
        self.assertEqual(d["stepped"],["CR-101","CR-103"])
        self.assertEqual(d["reverse"][0],"CR-104")
        self.assertEqual(d["popped"],"QA")
        self.assertEqual(d["joined"][-2:],["DONE","DONE"])
        self.assertTrue(d["membership"])
        self.assertEqual(d["ordered"],[1,10,"2"])

    def test_course_dictionaries_and_loops(self):
        d=course_coverage_lab(self.p)
        self.assertTrue(d["removed"])
        self.assertEqual(d["dictionary"]["priority"],"High")
        self.assertEqual(d["dictionary_keys"],["route","priority","status"])
        self.assertEqual(d["slots"],[1,7,10])
        self.assertEqual(d["parity"],["Odd","Even","Odd","Even","Odd"])
        self.assertEqual(d["matrix"],[1,2,3,2,4,6])
        self.assertEqual(d["label_chars"],["C","R"])

    def test_console_input_and_output(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        stream = StringIO()
        with patch("builtins.input", side_effect=["1", "2", "CR-101",
                                                  "3", "20", "bad", "0"]):
            with redirect_stdout(stream):
                console_menu()
        output = stream.getvalue()
        self.assertIn("Contribution: JOD",output)
        self.assertIn("CR-101",output)
        self.assertIn("Scenario contribution:",output)
        self.assertIn("Invalid choice",output)

if __name__=="__main__":
    unittest.main(verbosity=2)
