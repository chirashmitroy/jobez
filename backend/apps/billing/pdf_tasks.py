from celery import shared_task

from apps.billing.pdf import render_document


@shared_task(queue="default")
def render_document_pdf(kind, document_id):
    render_document(kind, document_id)
