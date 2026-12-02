import pytest

from apps.core.signals import profile_ranking_inputs_changed
from apps.users.models import WorkArea
from apps.users.tests.factories import LocalityFactory, WorkAreaFactory, make_profile


@pytest.mark.django_db
def test_work_area_from_locality_copies_coordinates(signed_in):
    locality = LocalityFactory(latitude="23.030000", longitude="72.517000", default_radius_km="12.00")

    response = signed_in.post(
        "/api/me/work-areas/", {"label": "Satellite", "locality": locality.pk}, format="json"
    )

    assert response.status_code == 201
    assert response.json()["latitude"] == "23.030000"
    assert response.json()["radius_km"] == "12.00"


@pytest.mark.django_db
def test_custom_pin_needs_coordinates_and_radius(signed_in):
    response = signed_in.post("/api/me/work-areas/", {"label": "Pin", "latitude": "23.1"}, format="json")

    assert response.status_code == 400
    assert response.json() == {"detail": "Choose a locality or set a pin with a radius."}


@pytest.mark.django_db
def test_coordinates_and_radius_are_bounded(signed_in):
    response = signed_in.post(
        "/api/me/work-areas/",
        {"label": "Pin", "latitude": "95", "longitude": "72.5", "radius_km": "200"},
        format="json",
    )

    assert response.status_code == 400
    assert {"latitude", "radius_km"} <= set(response.json())


@pytest.mark.django_db
def test_at_most_five_work_areas(signed_in):
    for _ in range(5):
        WorkAreaFactory(profile=signed_in.profile)

    response = signed_in.post(
        "/api/me/work-areas/",
        {"label": "Sixth", "latitude": "23", "longitude": "72", "radius_km": "5"},
        format="json",
    )

    assert response.json() == {"detail": "You can add up to 5 work areas."}


@pytest.mark.django_db
def test_other_profiles_work_area_is_404(signed_in):
    other_area = WorkAreaFactory(profile=make_profile(first_name="Other"))

    assert (
        signed_in.patch(f"/api/me/work-areas/{other_area.pk}/", {"label": "x"}, format="json").status_code
        == 404
    )
    assert signed_in.delete(f"/api/me/work-areas/{other_area.pk}/").status_code == 404
    assert WorkArea.objects.filter(pk=other_area.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_work_area_change_announces_ranking_inputs(client_for):
    profile = make_profile()
    client = client_for(profile)
    received = []
    profile_ranking_inputs_changed.connect(
        lambda sender, profile, **kwargs: received.append(profile), weak=False
    )

    client.post(
        "/api/me/work-areas/",
        {"label": "Pin", "latitude": "23", "longitude": "72", "radius_km": "5"},
        format="json",
    )

    assert received == [profile]


@pytest.mark.django_db
def test_label_update_keeps_custom_radius(signed_in):
    locality = LocalityFactory(default_radius_km="12.00")
    area = WorkAreaFactory(profile=signed_in.profile, locality=locality, radius_km="3.00")

    signed_in.patch(f"/api/me/work-areas/{area.pk}/", {"label": "Office"}, format="json")

    area.refresh_from_db()
    assert str(area.radius_km) == "3.00"


@pytest.mark.django_db
def test_portfolio_rejects_unsafe_link(signed_in):
    response = signed_in.post(
        "/api/me/portfolio/", {"title": "Work", "url": "javascript:alert(1)"}, format="json"
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_portfolio_crud(signed_in):
    created = signed_in.post(
        "/api/me/portfolio/", {"title": "Shop fit-out", "url": "https://example.com/shop"}, format="json"
    )
    item_id = created.json()["id"]

    signed_in.patch(f"/api/me/portfolio/{item_id}/", {"title": "Showroom"}, format="json")

    assert signed_in.get("/api/me/portfolio/").json()[0]["title"] == "Showroom"
    assert signed_in.delete(f"/api/me/portfolio/{item_id}/").status_code == 204


@pytest.mark.django_db
def test_localities_search(signed_in):
    LocalityFactory(name="Navrangpura")
    LocalityFactory(name="Bopal")

    names = [item["name"] for item in signed_in.get("/api/localities/?search=nav").json()]

    assert names == ["Navrangpura"]
