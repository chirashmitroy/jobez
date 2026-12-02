from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.views import View

from apps.console.permissions import can_do, can_view_page
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.network import client_ip

ROW_LIMIT = 200


def cell_link(text, url) -> dict:
    return {"text": text, "url": url}


class ConsoleView(View):
    admin_site = None
    page = ""
    title = ""
    template_name = "console/table.html"

    def dispatch(self, request, *args, **kwargs):
        if not can_view_page(request.user, self.page):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def ip(self) -> str:
        return client_ip(self.request)

    def render(self, context: dict, template_name: str = ""):
        full = {**self.admin_site.each_context(self.request), "title": self.title, **context}
        return TemplateResponse(self.request, template_name or self.template_name, full)


class TableView(ConsoleView):
    columns = []

    def rows(self) -> list:
        raise NotImplementedError

    def get(self, request, *args, **kwargs):
        return self.render({"columns": self.columns, "rows": self.rows(), "query": request.GET.get("q", "")})


class ActionView(ConsoleView):
    action = ""
    form_class = None
    template_name = "console/confirm.html"

    def dispatch(self, request, *args, **kwargs):
        if not can_do(request.user, self.action):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def target(self):
        raise NotImplementedError

    def describe(self, target) -> str:
        raise NotImplementedError

    def perform(self, target, data: dict):
        raise NotImplementedError

    def done_url(self, target) -> str:
        raise NotImplementedError

    def show(self, target, form):
        return self.render({"form": form, "summary": self.describe(target), "action": self.action})

    def get(self, request, *args, **kwargs):
        target = self.target()
        return self.show(target, self.form_class())

    def post(self, request, *args, **kwargs):
        target = self.target()
        form = self.form_class(request.POST)
        if not form.is_valid():
            return self.show(target, form)
        try:
            self.perform(target, form.cleaned_data)
        except (RuleBroken, NotAllowed) as error:
            form.add_error(None, error.message)
            return self.show(target, form)
        messages.success(request, "Done.")
        return redirect(self.done_url(target))
