import uuid

import pytest


def tc(id, module, name, priority="P1", critical=False, preconditions="App installed, backend seeded",
       steps="", test_data="", expected=""):
    return pytest.mark.tc(id=id, module=module, name=name, priority=priority, critical=critical,
                          preconditions=preconditions, steps=steps, test_data=test_data, expected=expected)


def case(id, module, name, *params, priority="P1", critical=False, **meta):
    """A parametrized row with its own distinct test-case metadata."""
    return pytest.param(*params, marks=[tc(id, module, name, priority, critical, **meta)], id=id)


def unique(prefix="AT"):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
