# docs/api

| File | What it is |
|---|---|
| [ENDPOINTS.md](ENDPOINTS.md) | Every endpoint with a plain explanation and a real request and response |
| [api-client.js](api-client.js) | Copy-paste JavaScript helper (cookies, CSRF, refresh, errors, uploads, WebSocket) |
| [FindMyCoworker.postman_collection.json](FindMyCoworker.postman_collection.json) | Postman collection with saved example responses |
| [openapi.yaml](openapi.yaml) | OpenAPI 3.0 file (open at https://editor.swagger.io or generate a typed client) |
| [examples.json](examples.json) | Raw recordings the other files are built from |

Start with [../API_GUIDE.md](../API_GUIDE.md).

Everything here except `api-client.js` is generated. To refresh it after changing the API:

```bash
python manage.py seed_demo --reset --with-cases
python manage.py export_api_examples
```

The export signs in as the demo users, calls every endpoint for real inside a database transaction, and rolls everything back at the end, so the demo data is left untouched.
