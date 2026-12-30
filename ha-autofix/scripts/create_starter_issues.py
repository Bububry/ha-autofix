"""Open the issues in docs/starter-issues.md (needs the GitHub CLI, `gh`).

    python scripts/create_starter_issues.py --dry-run
    python scripts/create_starter_issues.py
"""

import subprocess
import sys
from pathlib import Path

text = (Path(__file__).parent.parent / "docs" / "starter-issues.md").read_text(
    encoding="utf-8"
)
for section in text.split("\n## ")[1:]:
    title, _, body = section.partition("\n")
    if "--dry-run" in sys.argv:
        print(f"- {title}")
        continue
    subprocess.run(
        ["gh", "issue", "create", "--title", title, "--body", body.strip(),
         "--label", "good first issue"],
        check=True,
    )
