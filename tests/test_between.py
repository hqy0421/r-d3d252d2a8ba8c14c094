"""Tests for between-grade trial samples (档间试样)."""

import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from seamgrade import between, model, patterns
from seamgrade.grade import between as core


SAMPLE = Path(__file__).resolve().parents[1] / "seamgrade" / "samples" / "lantern.json"
NS = {"s": "http://www.w3.org/2000/svg"}


class PlacementTests(unittest.TestCase):
    def test_midpoint_is_a_unique_interior_position(self):
        verdict = core.evaluate_placement(1050, 1020, 1080, "M", "L", "chest")
        self.assertEqual(verdict.status, core.STATUS_BETWEEN)
        self.assertAlmostEqual(verdict.factor, 0.5)
        self.assertFalse(verdict.needs_prompt)
        self.assertTrue(verdict.accepted)
        self.assertIn("t=0.500", verdict.message)
        self.assertIn("M", verdict.message)
        self.assertIn("L", verdict.message)

    def test_exact_grade_endpoints_are_unique_but_flagged_as_endpoint(self):
        low = core.evaluate_placement(1020, 1020, 1080)
        high = core.evaluate_placement(1080, 1020, 1080)
        self.assertEqual(low.status, core.STATUS_AT_LOW)
        self.assertEqual(high.status, core.STATUS_AT_HIGH)
        self.assertEqual(low.factor, 0.0)
        self.assertEqual(high.factor, 1.0)
        self.assertFalse(low.needs_prompt)

    def test_measurement_outside_the_gap_prompts(self):
        below = core.evaluate_placement(990, 1020, 1080, "M", "L")
        above = core.evaluate_placement(1120, 1020, 1080, "M", "L")
        self.assertEqual(below.status, core.STATUS_OUTSIDE_LOW)
        self.assertEqual(above.status, core.STATUS_OUTSIDE_HIGH)
        self.assertTrue(below.needs_prompt and above.needs_prompt)
        self.assertFalse(below.accepted)
        self.assertIn("不落在", below.message)
        self.assertIn("不落在", above.message)

    def test_equal_grade_values_have_no_unique_factor(self):
        verdict = core.evaluate_placement(1050, 1000, 1000)
        self.assertEqual(verdict.status, core.STATUS_AMBIGUOUS)
        self.assertIsNone(verdict.factor)
        self.assertTrue(verdict.needs_prompt)
        self.assertIn("唯一", verdict.message)


class SampleDocumentTests(unittest.TestCase):
    def setUp(self):
        self.project = model.load(SAMPLE)

    def test_sample_chart_rows_are_part_of_the_project(self):
        chest = self.project.measure_row("chest")
        self.assertIsNotNone(chest)
        self.assertEqual(chest.values, {"S": 960.0, "M": 1020.0, "L": 1080.0})
        self.assertEqual(core.adjacent_pairs(self.project.sizes), (("S", "M"), ("M", "L")))
        self.assertTrue(core.is_adjacent_pair(self.project, "M", "L"))
        self.assertFalse(core.is_adjacent_pair(self.project, "S", "L"))

    def make_mid_sample(self, **overrides):
        params = dict(name="Actor A", measure="chest", measure_name="Chest",
                      low="M", high="L", body_mm=1050)
        params.update(overrides)
        return core.make_sample(self.project, **params)

    def test_factory_uses_chart_values_and_assigns_id(self):
        sample = self.make_mid_sample()
        self.assertEqual(sample.id, "between-1")
        self.assertEqual((sample.low_mm, sample.high_mm), (1020.0, 1080.0))
        self.assertAlmostEqual(sample.factor, 0.5)
        self.assertEqual(sample.token, "M+L")
        self.assertEqual(sample.range_label, "M–L")

    def test_factory_rejects_non_adjacent_and_unknown_sizes(self):
        with self.assertRaisesRegex(ValueError, "adjacent"):
            core.make_sample(self.project, name="x", low="S", high="L", body_mm=1000,
                             low_mm=960, high_mm=1080)
        with self.assertRaises(ValueError):
            core.make_sample(self.project, name="x", low="M", high="X", body_mm=1000,
                             low_mm=1020, high_mm=1080)

    def test_factory_rejects_equal_chart_span(self):
        with self.assertRaisesRegex(ValueError, "no unique between"):
            core.make_sample(self.project, name="x", low="M", high="L", body_mm=1050,
                             low_mm=1000, high_mm=1000)

    def test_out_of_range_sample_is_recorded_with_placement_verdict(self):
        sample = self.make_mid_sample(body_mm=1120)
        verdict = core.sample_placement(sample)
        self.assertTrue(verdict.needs_prompt)
        # Extrapolation geometry is still resolvable, but the UI/SVG warn.
        proof = patterns.prepare_between(self.project, sample)
        self.assertEqual(proof.size, "M+L")

    def test_save_reopen_round_trips_sample_and_measure_chart(self):
        sample = self.make_mid_sample()
        project = self.project.add_sample(sample)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trial.json"
            model.save(project, path)
            stored = model.load(path)
        self.assertEqual(stored, project)
        self.assertEqual(len(stored.samples), 1)
        reopened = stored.samples[0]
        self.assertEqual((reopened.low, reopened.high, reopened.body_mm), ("M", "L", 1050.0))
        self.assertEqual(reopened.measure, "chest")
        self.assertEqual(stored.measure_row("waist").values["L"], 880.0)
        # The reopened document still drives a sample proof.
        proof = patterns.prepare_between(stored, reopened)
        self.assertEqual(proof.size, "M+L")

    def test_duplicate_sample_id_and_removal(self):
        sample = self.make_mid_sample(sample_id="keep")
        project = self.project.add_sample(sample)
        with self.assertRaisesRegex(ValueError, "Repeated"):
            project.add_sample(sample)
        removed = project.remove_sample("keep")
        self.assertEqual(removed.samples, ())
        # The loaded baseline document itself carries no samples.
        self.assertEqual(self.project.samples, ())


class BlendedGeometryTests(unittest.TestCase):
    def setUp(self):
        self.project = model.load(SAMPLE)
        self.sample = core.make_sample(self.project, name="Actor A", measure="chest",
                                       measure_name="Chest", low="M", high="L", body_mm=1050)

    def test_blended_points_are_exact_lerp_of_the_two_grades(self):
        blended = core.resolve_between(self.project, self.sample)
        self.assertEqual(blended["front"].points["side-curve"], (151.0, 83.5))
        self.assertEqual(blended["front"].points["shoulder"],
                         ((120 + 130) / 2, (0 + 0) / 2))
        self.assertEqual(blended["back"].points["side-curve"], (-50.0, 83.5))
        # The blended trace closes the ring exactly like a real size layer.
        self.assertEqual(blended["front"].traces["side"].points[-1],
                         blended["front"].traces["hem"].points[0])
        self.assertEqual(blended["front"].size, "M+L")

    def test_editing_one_source_control_reflows_sample_but_not_the_other_grade(self):
        before = patterns.prepare_between(self.project, self.sample)
        before_control = before.pieces["back"].points["side-curve"]
        before_walk = before.walks["body-side"]
        self.assertEqual(before_control, (-50.0, 83.5))
        self.assertFalse(before_walk.fits)
        self.assertGreater(abs(before_walk.difference), 5)

        # The README correction: L back side-curve DeltaX -48 -> 0.
        edited = self.project.edit_point("L", "back", "side-curve", (0, 7))
        after = patterns.prepare_between(edited, self.sample)
        self.assertEqual(after.pieces["back"].points["side-curve"], (-26.0, 83.5))
        self.assertTrue(after.walks["body-side"].fits)
        # The edited back edge is the walk's second edge: its tape length moves.
        self.assertNotAlmostEqual(after.walks["body-side"].right_length,
                                  before.walks["body-side"].right_length)
        self.assertAlmostEqual(after.walks["body-side"].right_length,
                               after.walks["body-side"].left_length, places=6)
        # The M grade and the S grade layers are untouched by the L edit.
        self.assertEqual(edited.offset("S", "back", "side-curve"), (0.0, -6.0))
        m_proof = patterns.prepare(edited, "M")
        self.assertEqual(m_proof.pieces["back"].points["side-curve"], (-26, 80))
        l_proof = patterns.prepare(edited, "L")
        self.assertEqual(l_proof.pieces["back"].points["side-curve"], (-26, 87))

    def test_sample_walk_positions_follow_the_blended_geometry(self):
        proof = patterns.prepare_between(self.project, self.sample)
        row = proof.walks["body-side"]
        from seamgrade import walking
        p_left, p_right = walking.walk_positions(row.match, proof.pieces, 40.0)
        self.assertTrue(all(isinstance(coordinate, float) for coordinate in (*p_left, *p_right)))
        self.assertGreater(row.left_length, 160)


class SampleSheetTests(unittest.TestCase):
    def setUp(self):
        self.project = model.load(SAMPLE)
        self.sample = core.make_sample(self.project, name="Actor A", measure="chest",
                                       measure_name="Chest circumference", low="M",
                                       high="L", body_mm=1050)

    def test_sample_svg_names_both_grades_and_measurement(self):
        sheet = ET.fromstring(patterns.svg(patterns.prepare_between(self.project, self.sample)))
        self.assertEqual(sheet.attrib["data-between"], "M,L")
        self.assertEqual(sheet.attrib["data-between-low"], "M")
        self.assertEqual(sheet.attrib["data-between-high"], "L")
        groups = sheet.findall("s:g[@data-size='M+L']", NS)
        self.assertEqual(len(groups), 3)
        self.assertEqual(len(sheet.findall("s:g[@data-between='M,L']", NS)), 3)
        text = " ".join(node.text or "" for node in sheet.findall(".//s:text", NS))
        self.assertIn("档间试样", text)
        self.assertIn("Chest circumference", text)
        self.assertIn("1050", text)
        self.assertIn("M", text)
        self.assertIn("L", text)
        self.assertIn("t=0.500", text)
        scale = sheet.find("s:line[@class='scale-reference']", NS)
        self.assertAlmostEqual(float(scale.attrib["x2"]) - float(scale.attrib["x1"]), 100)
        self.assertTrue(sheet.attrib["width"].endswith("mm"))

    def test_original_grade_sheets_keep_their_own_markers(self):
        for size in ("S", "M", "L"):
            sheet = ET.fromstring(patterns.svg(patterns.prepare(self.project, size)))
            self.assertNotIn("data-between", sheet.attrib)
            self.assertEqual(len(sheet.findall(f"s:g[@data-size='{size}']", NS)), 3)
        m_text = " ".join(node.text or "" for node in
                          ET.fromstring(patterns.svg(patterns.prepare(self.project, "M"))).findall(".//s:text", NS))
        self.assertNotIn("档间试样", m_text)

    def test_facade_module_exposes_public_api(self):
        self.assertIs(between.make_sample, core.make_sample)
        self.assertIsNotNone(between.prepare_between)
        self.assertTrue(hasattr(between, "BetweenSample"))


if __name__ == "__main__":
    unittest.main()
