"""Read back the data block of a built dashboard page, for the tests that build one."""

import json
import re
from typing import Any


def data_of(text: str) -> dict[str, Any]:
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', text, re.DOTALL)
    assert found is not None
    return json.loads(found.group(1))
