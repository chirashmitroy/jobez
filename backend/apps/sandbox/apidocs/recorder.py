import json
from dataclasses import dataclass, field

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
MAX_LIST_ITEMS = 3


def shorten(value):
    if isinstance(value, list):
        return [shorten(item) for item in value[:MAX_LIST_ITEMS]]
    if isinstance(value, dict):
        return {key: shorten(item) for key, item in value.items()}
    return value


def sample_pdf(name: str = "document.pdf") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, SAMPLE_PDF, content_type="application/pdf")


@dataclass
class Call:
    section: str
    title: str
    explain: str
    who: str
    method: str
    path: str
    body: dict | None
    multipart: bool
    status: int
    response: object
    total_items: int | None = None


@dataclass
class Browser:
    who: str
    ip: str
    client: Client = field(init=False)

    def __post_init__(self):
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", REMOTE_ADDR=self.ip)
        self.client.get("/api/auth/csrf/")

    def csrf(self) -> str:
        cookie = self.client.cookies.get("csrftoken")
        return cookie.value if cookie else ""

    def send(self, method: str, path: str, body=None, multipart=False):
        headers = {"HTTP_X_CSRFTOKEN": self.csrf()}
        if method == "GET":
            return self.client.get(path, **headers)
        if multipart:
            return self.client.post(path, body, **headers)
        data = json.dumps(body) if body is not None else ""
        return getattr(self.client, method.lower())(path, data, content_type="application/json", **headers)


def response_body(response):
    content_type = response.get("Content-Type", "")
    if "application/json" in content_type:
        return response.json()
    if response.status_code in (204, 302):
        return None
    disposition = response.get("Content-Disposition", "")
    return f"<file download: {content_type} {disposition}>".strip()


def readable_body(body):
    if body is None or isinstance(body, list):
        return body
    return {key: f"<file: {value.name}>" if hasattr(value, "read") else value for key, value in body.items()}


class Recorder:
    def __init__(self):
        self.calls = []
        self.browsers = {}

    def browser(self, who: str) -> Browser:
        if who not in self.browsers:
            self.browsers[who] = Browser(
                who, f"10.0.{len(self.browsers) // 250}.{len(self.browsers) % 250 + 1}"
            )
        return self.browsers[who]

    def sign_in(self, who: str, email: str):
        browser = self.browser(who)
        response = browser.send("POST", "/api/auth/dev-login/", {"email": email})
        if response.status_code != 200:
            raise RuntimeError(f"Dev login failed for {email}: {response.status_code}")
        return browser

    def call(self, section, title, explain, who, method, path, body=None, multipart=False):
        if multipart:
            for value in (body or {}).values():
                if hasattr(value, "seek"):
                    value.seek(0)
        response = self.browser(who).send(method, path, body, multipart)
        content = response_body(response)
        total = (
            len(content["results"])
            if isinstance(content, dict) and isinstance(content.get("results"), list)
            else None
        )
        if isinstance(content, list):
            total = len(content)
        self.calls.append(
            Call(
                section,
                title,
                explain,
                who,
                method,
                path,
                readable_body(body),
                multipart,
                response.status_code,
                shorten(content),
                total,
            )
        )
        return content
