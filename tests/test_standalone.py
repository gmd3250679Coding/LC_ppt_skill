"""Exercise the packaged skill with only synthetic scoring fixtures and local tools."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class StandaloneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="inspur-smoke-"))
        bundle = cls.root / "skill.zip"
        subprocess.run([sys.executable, ROOT / "scripts/package_skill.py", bundle], check=True)
        with ZipFile(bundle) as package:
            package.extractall(cls.root)
        cls.skill = cls.root / "inspur-ppt-skill"
        cls.job = cls.root / "job"

    def cli(self, *args):
        cmd = [sys.executable, "-B", self.skill / "scripts/inspur.py", *args]
        result = subprocess.run(cmd, cwd=self.root, text=True, capture_output=True,
                                env={"PATH": "", "PYTHONNOUSERSITE": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def test_size(self):
        self.assertLessEqual((self.root / "skill.zip").stat().st_size, 1_000_000)
        self.assertLessEqual(sum(p.stat().st_size for p in self.skill.rglob("*") if p.is_file()), 1_000_000)
        self.assertFalse(list(self.skill.rglob("*.zip")))

    def test_local_pipeline(self):
        brief = self.write("brief.json", [{"title": "容量验证", "content": "测试", "source": "测试来源"}])
        self.cli("init", self.job, "--brief", brief, "--threshold", "100", "--max-rounds", "2")
        for i, shade in enumerate((0, 220), 1):
            # Two contrast targets, no real user content or model calls.
            image = self.root / f"{i}.png"
            Image.frombytes("L", (320, 180), bytes([shade, 255]) * 28800).save(image)
            prompt = self.write("prompt.txt", f"测试 {i} <script>")
            self.cli("begin", self.job, "--page", "1", "--prompt", prompt,
                     *(["--base", "1"] if i == 2 else []))
            review = self.write("review.json", {
                "fidelity": 95, "layout": 80, "readability": 80, "brand": 90,
                "boxes": [[30, 40, 250, 170]], "evidence": "模拟审核", "blockers": []})
            status = self.cli("grade", self.job, "--page", "1", "--attempt", str(i),
                              "--image", image, "--review", review)
        self.assertEqual(status["action"], "limit_best")
        self.assertGreater(status["best"]["raw"]["contrast"], status["latest"]["raw"]["contrast"])
        self.cli("select", self.job)
        selected = json.loads((self.job / "selected.json").read_text(encoding="utf-8"))
        self.assertEqual(selected[0]["round"], 1)
        report = (self.job / "review.html").read_text(encoding="utf-8")
        self.assertIn("data:image/jpeg;base64,", report)
        self.assertIn("测试来源", report)
        self.assertNotIn("<script>", report)
        scene = self.write("scene.json", [{"page": 1, "round": 1, "elements": [
            {"type": "title", "box": [55, 45, 810, 140]}]}])
        pptx = self.job / "test.pptx"
        self.cli("build", self.job, "--scene", scene, "--pptx", pptx)
        self.assertEqual(self.cli("check", self.job, "--pptx", pptx)["slides"][0]["texts"], 1)


if __name__ == "__main__":
    unittest.main()
