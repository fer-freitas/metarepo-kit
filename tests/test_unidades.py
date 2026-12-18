"""Testes de unidade dos filtros de saída (sem workspace)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "vendor"))

from metarepo import datadog, execsaida  # noqa: E402

BUILD = "\n".join(
    ["  Restaurando...", *[f"  info linha {i}" for i in range(2000)],
     "/src/A.cs(10,5): error CS0103: The name 'x' does not exist [/src/A.csproj]",
     "/src/A.cs(10,5): error CS0103: The name 'x' does not exist [/src/A.csproj]",
     "/src/B.cs(3,1): warning CS8618: Non-nullable [/src/A.csproj]",
     "Build FAILED."])
TESTE = "\n".join([*[f"  passou {i}" for i in range(500)],
                   "  Failed Pagamentos.Testes.CriarTests.Deve_criar [12 ms]",
                   "  Error Message:", "   Assert.Equal() Failure: Expected: 1 Actual: 2",
                   "Failed!  - Failed:     1, Passed:   499, Skipped:     0, Total:   500"])
PLAN = "\n".join(["Refreshing state...", *["  ~ attr" for _ in range(800)],
                  "  # aws_sqs_queue.pagamentos will be updated in-place",
                  "  # aws_s3_bucket.x must be replaced", "Plan: 0 to add, 1 to change, 1 to destroy."])


class Filtros(unittest.TestCase):
    def test_build(self):
        r = execsaida.resumir("dotnet build -c Release", 1, BUILD)
        self.assertLessEqual(len(r), 40)
        self.assertIn("build: 1 erro(s) distintos, 1 aviso(s)", r[0])
        self.assertTrue(any("CS0103" in l for l in r))

    def test_teste(self):
        r = execsaida.resumir("dotnet test", 1, TESTE)
        txt = "\n".join(r)
        self.assertIn("Failed!", txt)
        self.assertIn("Deve_criar", txt)
        self.assertIn("Assert.Equal", txt)
        self.assertLessEqual(len(r), 40)

    def test_terraform(self):
        r = execsaida.resumir("terraform plan", 0, PLAN)
        txt = "\n".join(r)
        self.assertIn("aws_sqs_queue.pagamentos will be updated in-place", txt)
        self.assertIn("Plan: 0 to add, 1 to change, 1 to destroy.", txt)
        self.assertLess(len(r), 10)

    def test_datadog_agrega(self):
        evs = [{"attributes": {"message": f"Timeout ao chamar pagamento 9{i:04d} após 3000ms", "service": "pagamentos-api",
                               "timestamp": f"2026-12-18T00:0{i % 10}:00Z"}} for i in range(1500)]
        evs += [{"attributes": {"message": "NullReferenceException em CriarAsync", "service": "pagamentos-api",
                                "timestamp": "2026-12-18T00:05:00Z"}}]
        r = datadog.agregar(evs)
        self.assertIn("1501 evento(s), 2 padrão(ões)", r[0])
        self.assertIn("×1500", r[1])
        self.assertLess(len(r), 10)


if __name__ == "__main__":
    unittest.main()
