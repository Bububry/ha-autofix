"""Fixed code must behave like the original, not just look right."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from ha_autofix.engine import find_files, run
from ha_autofix.rules import Options, all_rules

CODE = """import asyncio

import async_timeout


async def slow(delay):
    async with async_timeout.timeout(delay):
        await asyncio.sleep(1)
"""


class AsyncTimeout(unittest.TestCase):
    def test_still_times_out_with_the_same_error(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "api.py"
            path.write_text(CODE, encoding="utf-8")
            result = run(path, find_files(path), all_rules(), Options())
        fixed = result.updated["api.py"].decode()
        self.assertNotIn("async_timeout", fixed)
        namespace = {}
        exec(compile(fixed, "api.py", "exec"), namespace)
        with self.assertRaises(asyncio.TimeoutError):
            asyncio.run(namespace["slow"](0.01))


if __name__ == "__main__":
    unittest.main()
