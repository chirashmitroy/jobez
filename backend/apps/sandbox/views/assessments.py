from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.sandbox.models import SandboxTest
from apps.sandbox.questions import MAX_VIOLATIONS, PASS_MARK, grade, questions_for
from apps.sandbox.services import new_id, queue_webhook
from apps.sandbox.views.auth import basic_auth_ok, json_body, unauthorised

TIME_LIMIT_MINUTES = 20


@csrf_exempt
@require_POST
def invite(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    test = SandboxTest.objects.create(
        provider_ref=new_id("test"),
        skill=str(data.get("skill", ""))[:80],
        candidate=str(data.get("candidate", ""))[:160],
    )
    return JsonResponse(
        {"provider_ref": test.provider_ref, "test_url": f"/sandbox/assessments/{test.provider_ref}/"}
    )


def submit(test: SandboxTest, answers: dict) -> None:
    test.score = grade(test.skill, answers)
    flagged = test.violations > MAX_VIOLATIONS
    passed = test.score >= PASS_MARK and not flagged
    test.status = "flagged" if flagged else "completed"
    test.save(update_fields=["score", "status"])
    payload = {"provider_ref": test.provider_ref, "score": test.score, "passed": passed, "flagged": flagged}
    queue_webhook("assessments", "assessment.completed", payload, test.provider_ref)


def take_test(request, provider_ref):
    test = get_object_or_404(SandboxTest, provider_ref=provider_ref)
    if request.method == "POST" and test.status == "invited":
        if request.POST.get("action") == "tab_switch":
            test.violations += 1
            test.save(update_fields=["violations"])
            return HttpResponseRedirect(request.path)
        submit(
            test, {key.removeprefix("q"): value for key, value in request.POST.items() if key.startswith("q")}
        )
        return HttpResponseRedirect(request.path)
    context = {
        "test": test,
        "questions": list(enumerate(questions_for(test.skill))),
        "minutes": TIME_LIMIT_MINUTES,
        "pass_mark": PASS_MARK,
    }
    return render(request, "sandbox/assessment.html", context)
