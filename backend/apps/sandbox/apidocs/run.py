from django.db import transaction

from apps.sandbox.apidocs import steps_account, steps_cases, steps_market
from apps.sandbox.apidocs.context import NEW_USER_EMAIL, build_context, create_new_user
from apps.sandbox.apidocs.recorder import Recorder
from apps.sandbox.apidocs.steps_cases import CLIENT, DINESH, KAVITA, ROHAN, WORKER
from apps.sandbox.demo.people import demo_email

PERSONAS = {
    WORKER: "varun",
    CLIENT: "omkar",
    KAVITA: "kavita",
    DINESH: "dinesh",
    ROHAN: "rohan",
}


class RolledBack(Exception):
    pass


def record_everything() -> Recorder:
    recorder = Recorder()
    try:
        with transaction.atomic():
            run_steps(recorder)
            raise RolledBack
    except RolledBack:
        pass
    except Exception as error:
        last = recorder.calls[-1] if recorder.calls else None
        detail = (
            f"{last.method} {last.path} -> {last.status} {last.response}" if last else "before the first call"
        )
        raise RuntimeError(f"Recording stopped after: {detail}") from error
    return recorder


def run_steps(rec: Recorder) -> None:
    ctx = build_context()
    create_new_user()
    for who, key in PERSONAS.items():
        rec.sign_in(who, demo_email(key))
    steps_account.getting_started(rec, ctx)
    steps_account.my_profile(rec, ctx)
    steps_account.plans_and_payments(rec, ctx)
    steps_market.finding_work(rec, ctx)
    project = steps_market.posting_projects(rec, ctx)
    application = steps_market.applying(rec, ctx, project)
    steps_market.ranking(rec, ctx)
    steps_market.chat(rec, ctx, application)
    steps_market.notifications(rec, ctx)
    steps_cases.verification(rec, ctx)
    steps_cases.safety(rec, ctx)
    steps_account.privacy(rec, ctx)
    steps_cases.cases(rec, ctx, application)
    steps_account.session(rec, ctx)


__all__ = ["NEW_USER_EMAIL", "record_everything"]
