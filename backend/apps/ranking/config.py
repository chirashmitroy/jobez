from django.core.cache import cache
from django.db.models import Q

from apps.ranking.defaults import DEFAULT_PARAMS, DEFAULT_WEIGHTS
from apps.ranking.models import RankingConfig

CONFIG_CACHE_SECONDS = 300


def config_cache_key(project_type_id) -> str:
    return f"ranking_config:{project_type_id or 'global'}"


def build_config(project_type_id) -> dict:
    rows = RankingConfig.objects.filter(is_active=True).filter(
        Q(project_type__isnull=True) | Q(project_type_id=project_type_id)
    )
    global_row = next((row for row in rows if row.project_type_id is None), None)
    type_row = next((row for row in rows if row.project_type_id is not None), None)
    weights = {**DEFAULT_WEIGHTS, **(global_row.weights if global_row else {})}
    params = {**DEFAULT_PARAMS, **(global_row.params if global_row else {})}
    version = global_row.version if global_row else 1
    if type_row is not None:
        weights.update(type_row.weights)
        params.update(type_row.params)
        version = type_row.version
    return {"weights": weights, "params": params, "version": version}


def load_config(project_type_id) -> dict:
    key = config_cache_key(project_type_id)
    config = cache.get(key)
    if config is None:
        config = build_config(project_type_id)
        cache.set(key, config, CONFIG_CACHE_SECONDS)
    return config


def forget_configs() -> None:
    cache.delete_many([config_cache_key(None)] + [config_cache_key(pk) for pk in project_type_ids()])


def project_type_ids():
    return RankingConfig.objects.exclude(project_type__isnull=True).values_list("project_type_id", flat=True)
