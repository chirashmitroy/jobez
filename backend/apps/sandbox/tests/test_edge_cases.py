import io

import pytest
from django.core.management import call_command


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_edge_case_lab_proves_every_rule(settings):
    settings.DEBUG = True
    out = io.StringIO()
    call_command("seed_edge_cases", stdout=out)
    printed = out.getvalue()
    assert "FAIL" not in printed
    assert "All 15 edge-case checks passed." in printed
