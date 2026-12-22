import tempfile
import unittest
from pathlib import Path

from scientific import fasta_metrics, write_backbone


class ScientificChecks(unittest.TestCase):
    def test_backbone_columns_and_zinc(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "fixture.pdb"
            write_backbone(path, zinc=True)
            atoms = [line for line in path.read_text().splitlines() if line.startswith("ATOM")]
            self.assertEqual(len(atoms), 48)
            self.assertEqual({line[21] for line in atoms}, {"A"})
            self.assertEqual({int(line[22:26]) for line in atoms}, set(range(1, 13)))
            self.assertTrue(any(line.startswith("HETATM") for line in path.read_text().splitlines()))

    def test_scores_reject_missing_and_nonfinite(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "design.fa"
            for score in ("nan", "inf", "bad"):
                path.write_text((">s, score=" + score + "\n" + "A" * 12 + "\n") * 3)
                with self.assertRaises(ValueError):
                    fasta_metrics(path)
            path.write_text((">s, score=1.5\n" + "A" * 12 + "\n") * 3)
            self.assertEqual(fasta_metrics(path)["designed_sequences"], 2)


if __name__ == "__main__":
    unittest.main()
