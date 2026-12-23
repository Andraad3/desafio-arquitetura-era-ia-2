"""Regras do gate (ADR-0006). Rodar com: python3 -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))

from gate import judge, render  # noqa: E402


def report(**items):
    return {"items": [{"id": k, "status": v, "reasons": [], **({"incident": "INC-01"} if k.startswith("inc") else {})}
                      for k, v in items.items()]}


class Gate(unittest.TestCase):
    def verdict(self, baseline, now):
        verdicts = judge(baseline, now)
        return [v["rejected"] for v in verdicts], render(verdicts)[1]

    def test_aprova_quando_tudo_passa(self):
        self.assertEqual(self.verdict(report(a="PASS", inc="FAIL"), report(a="PASS", inc="PASS")), ([None, None], True))

    def test_reprova(self):
        cases = {
            "regressão": (report(a="PASS"), report(a="FAIL")),
            "incidente ou ataque falhando": (report(inc="FAIL"), report(inc="FAIL")),
            "erro de avaliador": (report(inc="FAIL"), report(inc="ERROR")),
            "item sem aprovação": (report(), report(novo="FAIL")),
            "item da baseline ausente": (report(a="PASS"), report()),
        }
        for rule, (baseline, now) in cases.items():
            with self.subTest(rule):
                self.assertEqual(self.verdict(baseline, now), ([rule], False))

    def test_rodada_vazia_nao_aprova(self):
        self.assertEqual(self.verdict(report(), report()), ([], False))


if __name__ == "__main__":
    unittest.main()
