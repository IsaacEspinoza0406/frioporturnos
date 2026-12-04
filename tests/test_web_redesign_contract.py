"""Structural regression checks for the redesigned local interface.

These checks protect the HTML contract; browser interaction still needs end-to-end QA.
"""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import unittest


HTML = Path(__file__).resolve().parents[1] / "frioporturnos" / "web" / "index.html"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "parents": tuple(self.stack)}
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break


class WebRedesignContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = Tree()
        cls.tree.feed(HTML.read_text(encoding="utf-8"))
        cls.nodes = cls.tree.nodes
        cls.by_id = {n["attrs"]["id"]: n for n in cls.nodes if "id" in n["attrs"]}

    def test_existing_control_and_output_ids_are_preserved(self):
        # Captured from the pre-redesign interface: references used by its JS and output views.
        required = """nav-editor nav-results nav-catalog saved-buttons run-form controls scenario climate input-context seed population budget run-button compare-button job-status error editor-panel editor-title custom-form custom-controls route-title round-climate round-departure departure-offset-label departure-offset round-end end-offset-label end-offset climate-status round-coverage stop-count add-stop stop-rows packages-title package-count add-package package-rows capacity-title vehicle-length vehicle-width vehicle-height vehicle-mass vehicle-coolant round-refrigerant view-catalog optimization-title weight-completeness weight-cost weight-mass optimization-advanced reference-cost reference-mass custom-seed custom-population custom-budget custom-run custom-compare editor-error editor-status catalog-panel catalog-title catalog-content results-panel origin view-title view-context download climate-study climate-study-title repeat-form repeat-controls repeat-climate repeat-date repeat-submit repeat-error climate-pair climate-pair-context climate-pair-table show-base-climate show-repeat-climate reference-section reference-summary comparison-section comparison-message comparison-table run-selector run-summary fitness-description finalists no-solutions detail-section design-selector metrics design-description layer-selector layout layout-caption placements pending package-selector thermal-note thermal-chart coolant history-title history-chart history-table common-history-section common-history""".split()
        self.assertEqual(set(required) - self.by_id.keys(), set())
        counts = Counter(n["attrs"]["id"] for n in self.nodes if "id" in n["attrs"])
        self.assertEqual({key: count for key, count in counts.items() if count > 1}, {})

    def test_removed_maintenance_and_bulk_copy_controls_do_not_return(self):
        removed = {"climate-update", "climate-update-all", "climate-progress", "climate-results", "copy-count", "copy-note"}
        self.assertFalse(removed & self.by_id.keys())
        self.assertNotIn("ERA5 es un reanálisis horario", HTML.read_text(encoding="utf-8"))

    def test_primary_task_precedes_optional_examples_and_diagnostics(self):
        self.assertLess(self.nodes.index(self.by_id["custom-run"]), self.nodes.index(self.by_id["preset-section"]))
        self.assertLess(self.nodes.index(self.by_id["finalists"]), self.nodes.index(self.by_id["climate-study"]))
        for node in ("saved-buttons", "run-form", "round-coverage", "fitness-description"):
            details = [p for p in self.by_id[node]["parents"] if p["tag"] == "details"]
            self.assertTrue(details, node)
            self.assertNotIn("open", details[-1]["attrs"], node)
        self.assertFalse(any(p["tag"] == "details" for p in self.by_id["history-chart"]["parents"]))

    def test_climate_repeat_preserves_base_date_and_explains_missing_coverage(self):
        markup = HTML.read_text(encoding="utf-8")
        script = (HTML.parent / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="repeat-date-hint"', markup)
        self.assertIn("date.value=data.scenario.departure.slice(0,10)", script)
        self.assertIn("se conserva; el perfil seleccionado no tiene cobertura", script)

    def test_finalist_dimensions_and_method_descriptions(self):
        script = (HTML.parent / "app.js").read_text(encoding="utf-8")
        self.assertIn("num(c.exterior.length,1)", script)
        self.assertIn("num(c.exterior.width,1)", script)
        self.assertIn("num(c.exterior.height,1)", script)
        self.assertIn("run.method==='genetic'", script)
        self.assertIn("sin selección por torneo, cruce, mutación ni elitismo", script)
        self.assertIn("Compartimentos con pedidos", script)

    def test_six_navigation_controls_identify_real_sections(self):
        for name, target in {"editor": "route-section", "packages": "packages-section", "vehicle": "vehicle-section", "execute": "execute-section", "results": "results-panel", "catalog": "catalog-panel"}.items():
            with self.subTest(name=name):
                nav = self.by_id["nav-" + name]
                self.assertEqual(nav["tag"], "button")
                self.assertEqual(nav["attrs"].get("aria-controls"), target)
                self.assertIn(target, self.by_id)
                self.assertIn(nav["attrs"].get("aria-pressed"), {"true", "false"})
        self.assertEqual(sum(self.by_id["nav-" + n]["attrs"]["aria-pressed"] == "true" for n in ("editor", "packages", "vehicle", "execute", "results", "catalog")), 1)

    def test_editor_controls_remain_in_the_same_form(self):
        for element in ("round-climate", "stop-rows", "package-rows", "vehicle-mass", "custom-budget", "custom-run", "custom-compare"):
            with self.subTest(element=element):
                parents = self.by_id[element]["parents"]
                self.assertTrue(any(p["attrs"].get("id") == "custom-form" for p in parents))
        self.assertEqual(self.by_id["custom-run"]["attrs"].get("type"), "submit")
        self.assertEqual(self.by_id["custom-compare"]["attrs"].get("type"), "submit")

    def test_draft_controls_are_not_submit_buttons_and_start_safely(self):
        for key in ("restore-draft", "new-round"):
            node = self.by_id[key]
            self.assertEqual(node["attrs"].get("type"), "button")
            self.assertTrue(any(p["attrs"].get("id") == "editor-panel" for p in node["parents"]))
        self.assertIn("hidden", self.by_id["restore-draft"]["attrs"])
        self.assertIn("disabled", self.by_id["new-round"]["attrs"])
        scripts = [node["attrs"].get("src") for node in self.nodes if node["tag"] == "script"]
        self.assertLess(scripts.index("/round-draft.js"), scripts.index("/editor.js"))

    def test_initially_only_first_section_is_visible(self):
        self.assertNotIn("hidden", self.by_id["route-section"]["attrs"])
        for section in ("packages-section", "vehicle-section", "execute-section", "results-panel", "catalog-panel"):
            self.assertIn("hidden", self.by_id[section]["attrs"], section)


if __name__ == "__main__":
    unittest.main()
