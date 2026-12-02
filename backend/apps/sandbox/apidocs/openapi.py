import re
from urllib.parse import parse_qsl, urlsplit

from django.urls import resolve

CONVERTER = re.compile(r"<(?:(\w+):)?(\w+)>")
SECURITY_SCHEMES = {
    "accessCookie": {"type": "apiKey", "in": "cookie", "name": "access"},
    "csrfHeader": {"type": "apiKey", "in": "header", "name": "X-CSRFToken"},
}
PUBLIC_PATHS = {
    "/api/auth/csrf/",
    "/api/privacy/info/",
    "/api/billing/plans/",
    "/api/auth/dev-login/",
    "/api/auth/google/",
    "/api/auth/refresh/",
    "/api/auth/logout/",
    "/api/health/",
}


def schema_for(value) -> dict:
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        return {"type": "array", "items": schema_for(value[0]) if value else {}}
    if isinstance(value, dict):
        return {"type": "object", "properties": {key: schema_for(item) for key, item in value.items()}}
    return {"nullable": True}


def template_of(path: str) -> tuple[str, list]:
    route = "/" + resolve(path).route
    names = CONVERTER.findall(route)
    template = CONVERTER.sub(lambda match: "{" + match.group(2) + "}", route)
    parameters = [
        {
            "name": name,
            "in": "path",
            "required": True,
            "schema": {"type": "integer" if kind == "int" else "string"},
        }
        for kind, name in names
    ]
    return template, parameters


def query_parameters(query: str) -> list:
    return [
        {"name": name, "in": "query", "required": False, "schema": {"type": "string"}, "example": value}
        for name, value in parse_qsl(query)
    ]


def request_body(call) -> dict | None:
    if call.body is None:
        return None
    media = "multipart/form-data" if call.multipart else "application/json"
    schema = schema_for(call.body)
    if call.multipart:
        schema = {
            "type": "object",
            "properties": {
                key: {"type": "string", "format": "binary"}
                if str(value).startswith("<file")
                else {"type": "string"}
                for key, value in call.body.items()
            },
        }
    return {"required": True, "content": {media: {"schema": schema, "example": call.body}}}


def response_entry(call) -> dict:
    entry = {"description": call.title}
    if call.response is not None and not isinstance(call.response, str):
        entry["content"] = {
            "application/json": {"schema": schema_for(call.response), "example": call.response}
        }
    return entry


def operation_for(call, parameters: list) -> dict:
    operation = {
        "tags": [call.section],
        "summary": call.title,
        "description": f"{call.explain}\n\nExample recorded as: {call.who}.".strip(),
        "parameters": parameters,
        "responses": {},
    }
    body = request_body(call)
    if body:
        operation["requestBody"] = body
    return operation


def add_call(paths: dict, call) -> None:
    parts = urlsplit(call.path)
    template, path_params = template_of(parts.path)
    method = call.method.lower()
    operation = paths.setdefault(template, {}).get(method)
    if operation is None:
        operation = operation_for(call, path_params + query_parameters(parts.query))
        if template in PUBLIC_PATHS:
            operation["security"] = []
        paths[template][method] = operation
    elif "requestBody" not in operation and request_body(call):
        operation["requestBody"] = request_body(call)
    operation["responses"].setdefault(str(call.status), response_entry(call))


def openapi_document(calls) -> dict:
    paths = {}
    for call in calls:
        add_call(paths, call)
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Find My Co-worker API",
            "version": "1.0.0",
            "description": "Every operation below was recorded from a real call. Read docs/API_GUIDE.md for "
            "sign-in, cookies, CSRF and error handling.",
        },
        "servers": [{"url": "http://localhost:8000", "description": "Local development"}],
        "components": {"securitySchemes": SECURITY_SCHEMES},
        "security": [{"accessCookie": [], "csrfHeader": []}],
        "tags": [{"name": section} for section in dict.fromkeys(call.section for call in calls)],
        "paths": dict(sorted(paths.items())),
    }
