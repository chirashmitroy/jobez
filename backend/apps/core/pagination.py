from rest_framework.exceptions import NotFound
from rest_framework.pagination import CursorPagination, PageNumberPagination

MAX_PAGE_NUMBER = 500


def page_number_from(request, query_param="page"):
    raw = request.query_params.get(query_param, "1")
    try:
        number = int(raw)
    except ValueError as error:
        raise NotFound("Invalid page.") from error
    if number < 1 or number > MAX_PAGE_NUMBER:
        raise NotFound("Invalid page.")
    return number


class StandardPagination(PageNumberPagination):
    page_size = 20

    def paginate_queryset(self, queryset, request, view=None):
        page_number_from(request, self.page_query_param)
        return super().paginate_queryset(queryset, request, view)


class FeedCursorPagination(CursorPagination):
    page_size = 20
    ordering = ("-created_at", "-id")
