"""Report samples that break basic physics (see batches/data_checks.py). Read-only: it never edits or deletes anything.

    python manage.py audit_samples            # every batch
    python manage.py audit_samples SCE-001    # one batch code
"""
from django.core.management.base import BaseCommand

from batches.data_checks import impossible_samples
from batches.models import Batch


class Command(BaseCommand):
    help = "List samples that cannot be real (substrate rising in a batch run, product above substrate consumed). Read-only."

    def add_arguments(self, parser):
        parser.add_argument("batch_codes", nargs="*", help="limit to these batch codes")

    def handle(self, *args, batch_codes=(), **options):
        qs = Batch.objects.order_by("batch_code")
        if batch_codes:
            qs = qs.filter(batch_code__in=batch_codes)
        total = 0
        for batch in qs:
            for row in impossible_samples(batch):
                total += 1
                self.stdout.write(f"{batch.batch_code}  sample {row['sample_id']}  t = {row['time_h']:g} h: " + "; ".join(row["reasons"]))
        self.stdout.write(self.style.WARNING(f"{total} suspicious sample(s)") if total else self.style.SUCCESS("no suspicious samples"))
