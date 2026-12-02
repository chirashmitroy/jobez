import secrets

from django.conf import settings
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.core.captcha import SANDBOX_CAPTCHA_ANSWER
from apps.core.validators import gstin_check_character
from apps.sandbox.models import SandboxDigilockerRequest, SandboxKycSession, SandboxSms
from apps.sandbox.services import new_id, queue_webhook
from apps.sandbox.views.auth import basic_auth_ok, json_body, unauthorised

KYC_OUTCOMES = {
    "verified": "Verified (name matches)",
    "verified_other_name": "Verified (name differs)",
    "failed": "Failed",
    "abandon": "Abandon",
}


def issued_documents(holder_name: str) -> list:
    return [
        {
            "doc_id": "DL-DEGREE",
            "kind": "DEGREE",
            "title": "B.Tech Civil Engineering",
            "issuer": "Gujarat Technological University",
            "year": 2019,
            "holder_name": holder_name,
        },
        {
            "doc_id": "DL-XII",
            "kind": "CERTIFICATE",
            "title": "Class XII Marksheet",
            "issuer": "GSHSEB",
            "year": 2015,
            "holder_name": holder_name,
        },
        {
            "doc_id": "DL-MISMATCH",
            "kind": "CERTIFICATE",
            "title": "Diploma in Design",
            "issuer": "NID",
            "year": 2018,
            "holder_name": "Someone Else",
        },
    ]


def with_query(url: str, query: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}{query}"


def safe_return(url: str) -> str:
    allowed = (settings.FRONTEND_ORIGIN, settings.SANDBOX_APP_BASE_URL)
    return (
        url
        if url.startswith(tuple(prefix.rstrip("/") + "/" for prefix in allowed))
        else settings.FRONTEND_ORIGIN
    )


def flow_context(source, step: str) -> dict:
    return {
        "step": step,
        "redirect_uri": safe_return(source.get("redirect_uri", "")),
        "state": source.get("state", "")[:80],
        "holder": source.get("holder", "")[:160],
    }


def digilocker_authorize(request):
    if request.method == "GET":
        return render(request, "sandbox/digilocker.html", flow_context(request.GET, "mobile"))
    context = flow_context(request.POST, "consent")
    if request.POST.get("step") == "otp":
        context["documents"] = issued_documents(context["holder"])
        return render(request, "sandbox/digilocker.html", context)
    if request.POST.get("decision") != "allow":
        return HttpResponseRedirect(
            with_query(context["redirect_uri"], f"error=access_denied&state={context['state']}")
        )
    record = SandboxDigilockerRequest.objects.create(
        state=context["state"],
        holder_name=context["holder"],
        redirect_uri=context["redirect_uri"],
        code=secrets.token_urlsafe(16),
        selected=request.POST.getlist("doc_ids"),
    )
    return HttpResponseRedirect(with_query(record.redirect_uri, f"code={record.code}&state={record.state}"))


@csrf_exempt
@require_POST
def digilocker_token(request):
    if not basic_auth_ok(request):
        return unauthorised()
    record = SandboxDigilockerRequest.objects.filter(
        code=json_body(request).get("code", ""), bearer=""
    ).first()
    if record is None:
        return JsonResponse({"error": "invalid_grant"}, status=400)
    record.bearer = secrets.token_urlsafe(24)
    record.save(update_fields=["bearer"])
    return JsonResponse({"access_token": record.bearer})


def digilocker_files(request):
    presented = request.headers.get("Authorization", "").partition(" ")[2]
    record = SandboxDigilockerRequest.objects.filter(bearer=presented).first() if presented else None
    if record is None:
        return unauthorised()
    documents = [doc for doc in issued_documents(record.holder_name) if doc["doc_id"] in record.selected]
    return JsonResponse({"items": documents})


@csrf_exempt
@require_POST
def kyc_create_session(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    session = SandboxKycSession.objects.create(
        name=str(data.get("name", ""))[:160], return_url=str(data.get("return_url", ""))[:500]
    )
    return JsonResponse({"id": session.pk, "url": f"/sandbox/kyc/session/{session.pk}/"})


def kyc_session(request, session_id):
    session = get_object_or_404(SandboxKycSession, pk=session_id)
    if request.method == "POST":
        outcome = request.POST.get("outcome", "abandon")
        if outcome not in KYC_OUTCOMES:
            raise Http404
        session.outcome = outcome
        session.code = secrets.token_urlsafe(16)
        session.save(update_fields=["outcome", "code"])
        return HttpResponseRedirect(with_query(safe_return(session.return_url), f"code={session.code}"))
    return render(request, "sandbox/kyc.html", {"session": session, "outcomes": KYC_OUTCOMES})


@csrf_exempt
@require_POST
def kyc_result(request):
    if not basic_auth_ok(request):
        return unauthorised()
    session = SandboxKycSession.objects.filter(code=json_body(request).get("code", "")).first()
    if session is None or session.outcome in ("", "abandon", "failed"):
        return JsonResponse(
            {"status": "FAILED", "provider_ref": f"kyc_{session.pk if session else 0}", "verified_name": ""}
        )
    name = session.name if session.outcome == "verified" else "Different Person"
    return JsonResponse({"status": "VERIFIED", "provider_ref": f"kyc_{session.pk}", "verified_name": name})


@csrf_exempt
@require_POST
def send_sms(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    sms = SandboxSms.objects.create(
        message_id=new_id("sms"), phone=str(data.get("to", ""))[:20], text=str(data.get("text", ""))[:1000]
    )
    status = "failed" if sms.phone.endswith("0000") else "delivered"
    report = {"message_id": sms.message_id, "status": status}
    queue_webhook("sms", f"sms.{status}", report, sms.message_id, delay_seconds=2)
    return JsonResponse({"message_id": sms.message_id})


def sms_inbox(request):
    messages = SandboxSms.objects.order_by("-created_at")[:200]
    return render(request, "sandbox/sms.html", {"messages": messages})


def gstin_lookup(request, gstin):
    if not basic_auth_ok(request):
        return unauthorised()
    gstin = gstin.upper()
    valid = len(gstin) == 15 and gstin_check_character(gstin[:14]) == gstin[14]
    if not valid:
        return JsonResponse({"error": "not_found"}, status=404)
    return JsonResponse(
        {
            "gstin": gstin,
            "status": "Cancelled" if gstin.endswith("Z9") else "Active",
            "trade_name": "Sandbox Traders",
        }
    )


def captcha(request):
    return render(request, "sandbox/captcha.html", {"answer": SANDBOX_CAPTCHA_ANSWER})
