"""Verify CLI and direct Python use same code."""
import subprocess
import sys
from pathlib import Path

# Test 1: Check import location
print("=" * 60)
print("Test 1: Where is chunkhive imported from?")
print("=" * 60)
import chunkhive
print(f"chunkhive.__file__ = {chunkhive.__file__}")
print(f"Expected: ends with src/chunkhive/__init__.py")

# Test 2: Check CLI uses same location
print("\n" + "=" * 60)
print("Test 2: Which Python does 'chunkhive' command use?")
print("=" * 60)
result = subprocess.run(
    ["chunkhive", "--version"], 
    capture_output=True, 
    text=True
)
print(result.stdout)
print(result.stderr)

# Test 3: Compare chunk counts
print("\n" + "=" * 60)
print("Test 3: Do both methods give same results?")
print("=" * 60)

# Direct Python
from examples.repo_pipeline import main as direct_main
# Run chunking...
print("Direct Python: [run your chunking]")

# CLI
result = subprocess.run(
    ["chunkhive", "chunk", "repo", ".", "-o", "test_cli.jsonl"],
    capture_output=True,
    text=True
)
print("CLI:", result.stdout)

print("\n✅ If numbers match → synchronized!")
print("❌ If numbers differ → still using old code!")