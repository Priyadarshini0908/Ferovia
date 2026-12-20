import pytest
from django.core.management import call_command

from batches.data_checks import impossible_samples
from batches.models import Batch, BatchMode, Sample


def _batch(code="DC-1", mode=BatchMode.BATCH):
    return Batch.objects.create(batch_code=code, name=code, organism="Saccharomyces cerevisiae", volume_liters=5, mode=mode)


def _s(b, t, x, s, p):
    return Sample.objects.create(batch=b, time_h=t, biomass_g_l=x, substrate_g_l=s, product_g_l=p)


@pytest.mark.django_db
def test_the_sce_001_row_is_flagged_and_a_clean_run_is_not():
    bad = _batch("SCE-T")
    for t, x, s, p in [(0, 1.0, 20.0, 0.0), (2, 1.6, 17.5, 1.1), (6, 3.8, 7.6, 5.6), (10, 4.25, 0.2, 8.9)]:
        _s(bad, t, x, s, p)
    assert impossible_samples(bad) == []
    row = _s(bad, 24, 3.2, 32.0, 23.0)
    found = impossible_samples(bad)
    assert [f["sample_id"] for f in found] == [row.pk]
    assert any("above the starting" in r for r in found[0]["reasons"])
    assert any("only" in r and "consumed" in r for r in found[0]["reasons"])


@pytest.mark.django_db
def test_substrate_noise_within_tolerance_is_fine_and_fed_batch_is_skipped():
    b = _batch("DC-NOISE")
    _s(b, 0, 1, 20.0, 0); _s(b, 4, 2, 12.0, 3); _s(b, 6, 2.5, 12.3, 3.5)
    assert impossible_samples(b) == []
    fed = _batch("DC-FED", BatchMode.FED_BATCH)
    _s(fed, 0, 1, 20.0, 0); _s(fed, 4, 2, 30.0, 3)
    assert impossible_samples(fed) == []


@pytest.mark.django_db
def test_audit_command_reports_and_changes_nothing(capsys):
    b = _batch("DC-CMD")
    _s(b, 0, 1, 20.0, 0); bad = _s(b, 5, 2, 25.0, 1)
    call_command("audit_samples", "DC-CMD")
    out = capsys.readouterr().out
    assert "DC-CMD" in out and f"sample {bad.pk}" in out and "1 suspicious" in out
    assert Sample.objects.filter(batch=b).count() == 2   # read-only
