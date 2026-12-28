"""Unit tests, no Blender or API needed: python -m unittest discover tests"""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scene_director.tools import validate
from evals.run_evals import score, stub_bpy, CASES

class Validate(unittest.TestCase):
    def test_ok(self):
        self.assertIsNone(validate("run_blender_python", {"code":"x=1","purpose":"t"}))
    def test_missing(self):
        self.assertIsNotNone(validate("run_blender_python", {"code":"x=1"}))
    def test_wrong_type(self):
        self.assertIsNotNone(validate("render_preview", {"note": 3}))
    def test_unknown_tool(self):
        self.assertIsNotNone(validate("nope", {}))
    def test_unexpected_field(self):
        self.assertIsNotNone(validate("get_scene_info", {"x":1}))

class Scoring(unittest.TestCase):
    def test_ten_cases(self):
        self.assertEqual(len(CASES), 10)
    def test_stub_is_valid_python(self):
        compile(stub_bpy(["Desk","Candle"]), "<bpy>", "exec")
    def test_score_pass_and_fail(self):
        case = CASES[0]
        info = {"active_camera":"Camera","objects":[{"name":o} for o in case["objects"]]}
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"x"); path = Path(f.name)
        self.assertTrue(score(case, "x=1", info, path)["passed"])
        self.assertFalse(score(case, "x=(", info, path)["passed"])
        self.assertFalse(score(case, "x=1", {"objects":[]}, None)["passed"])

if __name__ == "__main__":
    unittest.main()
