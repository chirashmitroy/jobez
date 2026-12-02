import pytest
from django.core.cache import cache

from apps.ranking.selectors import cached_rising_count, open_eligible_scores, ranked_page
from apps.ranking.services.scores import rising_count_key
from apps.sandbox.demo.scale import seed_scale

pytestmark = pytest.mark.slow


@pytest.mark.django_db
def test_ranked_page_is_two_index_scans(django_assert_num_queries):
    project = seed_scale(20000, 5000, lambda line: None)
    cache.delete(rising_count_key(project.pk))
    cached_rising_count(project)

    with django_assert_num_queries(2):
        items = ranked_page(project, 1, 20, 0.2)

    plan = open_eligible_scores(project).filter(is_rising=False).order_by("-final_score", "id")[:20].explain()
    assert len(items) == 20
    assert "rank_main" in plan
