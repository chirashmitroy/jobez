from django.db import transaction

from apps.core.exceptions import RuleBroken
from apps.core.signals import profile_ranking_inputs_changed
from apps.users.models import MAX_WORK_AREAS, PortfolioItem, Profile, WorkArea


def announce_ranking_inputs_changed(profile: Profile) -> None:
    transaction.on_commit(lambda: profile_ranking_inputs_changed.send(sender=Profile, profile=profile))


def copy_locality(area: WorkArea, locality, radius_km) -> None:
    area.latitude = locality.latitude
    area.longitude = locality.longitude
    area.radius_km = radius_km or locality.default_radius_km


def apply_area_fields(area: WorkArea, data: dict) -> None:
    if "label" in data:
        area.label = data["label"]
    if "locality" in data:
        area.locality = data["locality"]
        if area.locality is not None and "latitude" not in data:
            copy_locality(area, area.locality, data.get("radius_km"))
            return
    for field in ("latitude", "longitude", "radius_km"):
        if field in data:
            setattr(area, field, data[field])
    if area.latitude is None or area.longitude is None or area.radius_km is None:
        raise RuleBroken("Choose a locality or set a pin with a radius.")


def add_work_area(profile: Profile, data: dict) -> WorkArea:
    with transaction.atomic():
        Profile.objects.select_for_update().get(pk=profile.pk)
        if WorkArea.objects.filter(profile=profile).count() >= MAX_WORK_AREAS:
            raise RuleBroken(f"You can add up to {MAX_WORK_AREAS} work areas.")
        area = WorkArea(profile=profile)
        apply_area_fields(area, data)
        area.save()
        announce_ranking_inputs_changed(profile)
    return area


def update_work_area(area: WorkArea, data: dict) -> WorkArea:
    with transaction.atomic():
        apply_area_fields(area, data)
        area.save()
        announce_ranking_inputs_changed(area.profile)
    return area


def delete_work_area(area: WorkArea) -> None:
    with transaction.atomic():
        area.delete()
        announce_ranking_inputs_changed(area.profile)


def save_portfolio_item(profile: Profile, data: dict, item: PortfolioItem | None = None) -> PortfolioItem:
    item = item or PortfolioItem(profile=profile)
    for field in ("title", "url", "description"):
        if field in data:
            setattr(item, field, data[field])
    item.save()
    return item
