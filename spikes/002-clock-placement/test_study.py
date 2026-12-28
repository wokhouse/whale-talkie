import unittest, math
import study as m


class Study(unittest.TestCase):
    def test_rigid(self):
        a, b = m.lands((36.1, 37.1, 0))
        self.assertAlmostEqual(a[0], 35.275)
        self.assertAlmostEqual(b[0], 36.925)
        self.assertLess(math.dist(m.lands((36.1, 37.1, 90))[1], (36.1, 36.275)), 1e-6)

    def test_locks(self):
        self.assertRaises(ValueError, m.validate, dict(m.pos, U1=[46, 32, -90]))
        self.assertRaises(ValueError, m.validate, dict(m.pos, TP5=[36, 34.25, 0]))
        self.assertRaises(ValueError, m.validate, dict(m.pos, R2=[36, 34.25, 31]))
        self.assertRaises(ValueError, m.validate, dict(m.pos, R2=[37.6, 46.55, 0]))

    def test_corridor(self):
        tr, vi = m.corridor()
        self.assertNotEqual(tr, m.tr)
        self.assertEqual([v for v in vi if v[0] == "AMP_EN"], [v for v in m.vi if v[0] == "AMP_EN"])
        self.assertFalse(any(v[0] == "BOOT" for v in vi))
        self.assertFalse(any(t[1] != "F" for t in tr if t[0] == "BOOT"))
        self.assertEqual(
            [t for t in tr if t[0] == "BOOT" and max(t[3][1], t[4][1]) > 32.4],
            [t for t in m.tr if t[0] == "BOOT" and max(t[3][1], t[4][1]) > 32.4],
        )

    def test_branch(self):
        for mode in ("ortho", "free"):
            info, d = m.solve(mode, 42)
            self.assertEqual(info["attempts"], 960)
            self.assertEqual(info["unique_tilted"] > 0, mode == "free")
            self.assertLess(d["length"], 8)
            self.assertTrue(mode == "free" or d["R2"][2] % 90 == 0)
            self.assertLess(math.dist(d["path"][-1], d["TP5"][:2]), 1e-6)
            self.assertIn(m.lands(d["R2"])[1], d["path"])


if __name__ == "__main__":
    unittest.main()
