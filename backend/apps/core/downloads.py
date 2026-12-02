from django.conf import settings
from django.http import FileResponse, Http404, HttpResponseRedirect


def presigned_download(field_file, download_name: str):
    disposition = f'attachment; filename="{download_name}"'
    url = field_file.storage.url(field_file.name, parameters={"ResponseContentDisposition": disposition})
    response = HttpResponseRedirect(url)
    response["Cache-Control"] = "private, no-store"
    return response


def private_file_response(field_file, download_name: str):
    if not field_file:
        raise Http404
    if settings.USE_OBJECT_STORAGE:
        return presigned_download(field_file, download_name)
    try:
        handle = field_file.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(handle, as_attachment=True, filename=download_name)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
