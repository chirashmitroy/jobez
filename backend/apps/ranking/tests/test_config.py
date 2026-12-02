import pytest

from apps.market.tests.factories import ProjectTypeFactory
from apps.ranking.config import load_config
from apps.ranking.defaults import DEFAULT_PARAMS, DEFAULT_WEIGHTS
from apps.ranking.models import RankingConfig


@pytest.fixture
def global_config(db):
    RankingConfig.objects.filter(project_type__isnull=True).delete()
    return RankingConfig.objects.create(version=1, weights=DEFAULT_WEIGHTS, params=DEFAULT_PARAMS)


def test_global_config_is_used_by_default(global_config):
    config = load_config(None)

    assert config["weights"] == DEFAULT_WEIGHTS
    assert config["version"] == 1


def test_type_config_overrides_global(global_config):
    project_type = ProjectTypeFactory()
    RankingConfig.objects.create(
        project_type=project_type, version=3, weights={"fit": 0.5}, params={"rising_share": 0.3}
    )

    config = load_config(project_type.pk)

    assert config["weights"]["fit"] == 0.5
    assert config["weights"]["reputation"] == DEFAULT_WEIGHTS["reputation"]
    assert config["params"]["rising_share"] == 0.3
    assert config["version"] == 3


def test_only_one_active_global_config(global_config):
    from django.db import IntegrityError

    with pytest.raises(IntegrityError):
        RankingConfig.objects.create(version=2, weights={}, params={})
