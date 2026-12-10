"""Optional tooling only. Launch existing Chrome; never download a browser."""

import os
from pathlib import Path


def launch_options():
    executable = os.environ.get("CHROME_EXECUTABLE")
    if executable:
        path = Path(executable).expanduser().resolve()
        if not path.is_file():
            raise RuntimeError("CHROME_EXECUTABLE must point to an existing Chrome executable")
        return {"executable_path": str(path)}
    return {"channel": "chrome"}
