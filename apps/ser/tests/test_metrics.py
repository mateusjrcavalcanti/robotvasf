import tempfile
import unittest
from pathlib import Path

from runtime.metrics import SystemMetrics


def stat_text(aggregate, cores):
    lines = ["cpu " + " ".join(map(str, aggregate))]
    for index, values in enumerate(cores):
        lines.append(f"cpu{index} " + " ".join(map(str, values)))
    lines.append("intr 0")
    return "\n".join(lines) + "\n"


class MetricsTests(unittest.TestCase):
    def test_per_core_cpu_percentages(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory)
            # (user, nice, system, idle, iowait, irq, softirq, steal)
            (proc / "stat").write_text(stat_text(
                [100, 0, 100, 800, 0, 0, 0, 0],
                [[50, 0, 50, 400, 0, 0, 0, 0], [50, 0, 50, 400, 0, 0, 0, 0]],
            ))
            (proc / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 500 kB\n")
            (proc / "uptime").write_text("42.0 0\n")
            metrics = SystemMetrics(proc=proc, temperature=proc / "missing", sample_interval=0)

            first = metrics.read()
            self.assertEqual(first["cpus"], [None, None])

            # core0: busy +100 em +200 -> 50%; core1: busy +0 em +200 -> 0%
            (proc / "stat").write_text(stat_text(
                [200, 0, 200, 1400, 0, 0, 0, 0],
                [[100, 0, 100, 500, 0, 0, 0, 0], [50, 0, 50, 600, 0, 0, 0, 0]],
            ))
            second = metrics.read()
            self.assertEqual(second["cpus"], [50.0, 0.0])
            # Aggregate delta: busy +200, total +800 -> 25% busy... idle +600 of +800 => 25% 
            self.assertEqual(second["cpu"], 25.0)
            self.assertEqual(second["memory"], 50.0)
            self.assertEqual(second["uptime_seconds"], 42)


if __name__ == "__main__":
    unittest.main()
