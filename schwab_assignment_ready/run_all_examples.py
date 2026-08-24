"""
Runs all example scenarios back to back: greenfield, brownfield, ambiguous,
and the retry/recovery demo. This is the single script to run to see the
whole system work end to end.

Run: python run_all_examples.py
"""
import subprocess
import sys
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = [
    "examples/run_greenfield.py",
    "examples/run_brownfield.py",
    "examples/run_ambiguous.py",
    "examples/run_retry_demo.py",
]


def main():
    for script in SCRIPTS:
        print("\n" + "#" * 78)
        print(f"# Running {script}")
        print("#" * 78 + "\n")
        result = subprocess.run([sys.executable, script], cwd=ROOT)
        if result.returncode != 0:
            print(f"\n!!! {script} exited with code {result.returncode}")
            sys.exit(result.returncode)

    print("\nAll examples ran successfully. See output/<scenario>/engineering_summary.json "
          "for full details of each run.")


if __name__ == "__main__":
    main()
