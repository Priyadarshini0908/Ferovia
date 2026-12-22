"""What counts as test data, in ONE place.

The live Selenium suite signs in as the demo accounts and creates batches with these code prefixes (and removes them afterwards).
Reference ('golden') runs are not anybody's work either: the seed attributes them to the operator account. None of this may show up
in what a person sees about themselves (Recent activity, the profile counters), and none of it is written to the activity log.
"""

from django.db.models import Q

TEST_BATCH_PREFIXES = ("SELTEST-", "SEL-RBAC-")     # selenium-tests: test_07/08/11 (SELTEST-), test_05 (SEL-RBAC-)
REFERENCE_BATCH_PREFIX = "GOLD-"                    # seeded reference runs (is_golden)


def is_test_code(code) -> bool:
    c = str(code or "")
    return c.startswith(TEST_BATCH_PREFIXES) or c.startswith(REFERENCE_BATCH_PREFIX)


def own_batches(user):
    """Batches a person created for real: no test rows, no seeded reference runs."""
    qs = user.batches.filter(is_golden=False).exclude(batch_code__startswith=REFERENCE_BATCH_PREFIX)
    for p in TEST_BATCH_PREFIXES:
        qs = qs.exclude(batch_code__startswith=p)
    return qs


def exclude_test_batches(qs, field="batch__batch_code"):
    """Drop rows that belong to a test or reference batch (field = the lookup path to the batch code)."""
    for p in (*TEST_BATCH_PREFIXES, REFERENCE_BATCH_PREFIX):
        qs = qs.exclude(**{f"{field}__startswith": p})
    return qs


def activity_about_tests() -> Q:
    """Activity-log rows that name a test / reference batch (their text carries the batch code)."""
    q = Q()
    for p in (*TEST_BATCH_PREFIXES, REFERENCE_BATCH_PREFIX):
        q |= Q(text__contains=p)
    return q
