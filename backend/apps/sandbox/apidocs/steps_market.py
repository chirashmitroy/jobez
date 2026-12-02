from datetime import timedelta

from django.utils import timezone

from apps.sandbox.apidocs.recorder import sample_pdf

FEED = "4. Finding work (feed, search, saved searches)"
PROJECTS = "5. Posting and managing projects"
APPLYING = "6. Applying, hiring, finishing and reviews"
RANKING = "7. Ranked applicants (the matching algorithm)"
CHAT = "8. Chat"
NOTIFY = "9. Notifications"
VERIFY = "10. Verification (credentials, DigiLocker, skill tests)"
TRUST = "11. Safety (reports, strikes, appeals)"
CASES = "14. Disputes, scam reports and protection claims"
CLIENT = "Client (Omkar)"
WORKER = "Worker (Varun)"
NEW = "New user (Asha)"


def finding_work(rec, ctx):
    rec.call(
        FEED,
        "Project feed",
        "Newest first, 20 per page. The response has `count`, `next`, `previous` and "
        "`results`. Your own projects, projects you applied to or passed are not shown.",
        WORKER,
        "GET",
        "/api/projects/",
    )
    skill_ids = f"{ctx.skills['Carpentry'].pk},{ctx.skills['Interior Design'].pk}"
    rec.call(
        FEED,
        "Filtered feed",
        "Combine any of: `search`, `type` (project type id), `industry`, `skills` "
        "(comma-separated ids), `work_mode` (ONSITE/REMOTE/HYBRID), `min_payment`, `max_payment`, `ordering` "
        "(created_at, -created_at, payment_amount, -payment_amount), `page`.",
        WORKER,
        "GET",
        f"/api/projects/?skills={skill_ids}&min_payment=100000&ordering=-payment_amount",
    )
    rec.call(
        FEED,
        "Projects near a point",
        "`near=latitude,longitude` and `radius_km` (default 10). Each result gets "
        "`distance_km`. Sorted nearest first.",
        WORKER,
        "GET",
        "/api/projects/?near=23.0365,72.5611&radius_km=15",
    )
    rec.call(
        FEED,
        "Recommended for me",
        "Projects that best match the user's skills, distance and record.",
        WORKER,
        "GET",
        "/api/projects/?recommended=true",
    )
    rec.call(FEED, "Project details", "", WORKER, "GET", f"/api/projects/{ctx.showroom.pk}/")
    search = rec.call(
        FEED,
        "Save a search",
        "`query` holds the same filters as the feed. With `notify: true` the user "
        "gets a notification when a new matching project is posted.",
        WORKER,
        "POST",
        "/api/saved-searches/",
        {
            "name": "Carpentry near home",
            "notify": True,
            "query": {"skills": str(ctx.skills["Carpentry"].pk), "near": "23.0365,72.5611"},
        },
    )
    rec.call(FEED, "My saved searches", "", WORKER, "GET", "/api/saved-searches/")
    rec.call(
        FEED,
        "Change a saved search",
        "",
        WORKER,
        "PATCH",
        f"/api/saved-searches/{search['id']}/",
        {"notify": False},
    )
    rec.call(FEED, "Delete a saved search", "", WORKER, "DELETE", f"/api/saved-searches/{search['id']}/")


def posting_projects(rec, ctx):
    body = {
        "title": "Office reception desk",
        "description": "Custom reception desk with storage for a 12-seat office in Navrangpura.",
        "project_type": ctx.project_type.pk,
        "industry": ctx.industry.pk,
        "deadline": str(timezone.localdate() + timedelta(days=30)),
        "work_mode": "ONSITE",
        "location_name": "Navrangpura, Ahmedabad",
        "latitude": "23.036500",
        "longitude": "72.561100",
        "distance_rule": "FLEXIBLE",
        "max_distance_km": "20",
        "payment_amount": "90000",
        "payment_terms": "40% advance, 60% on completion.",
        "status": "ACTIVE",
        "skill_ids": [ctx.skills["Interior Design"].pk],
        "mandatory_skill_ids": [ctx.skills["Carpentry"].pk],
        "min_years": {str(ctx.skills["Carpentry"].pk): 2},
    }
    project = rec.call(
        PROJECTS,
        "Post a project",
        "`status` DRAFT keeps it private; ACTIVE publishes it. "
        "`mandatory_skill_ids` are hard requirements, `skill_ids` are nice-to-have, `min_years` maps a "
        "skill id to minimum years. ONSITE and HYBRID need latitude/longitude. `distance_rule` STRICT "
        "means workers must be inside `max_distance_km`; FLEXIBLE lets slightly farther people apply "
        "with a lower score.",
        CLIENT,
        "POST",
        "/api/projects/",
        body,
    )
    rec.call(PROJECTS, "My projects", "", CLIENT, "GET", "/api/projects/mine/")
    rec.call(
        PROJECTS,
        "Edit a project",
        "Send only what changes.",
        CLIENT,
        "PATCH",
        f"/api/projects/{project['id']}/",
        {"payment_amount": "95000"},
    )
    rec.call(
        PROJECTS,
        "Validation error example",
        "A 400 lists the problem per field.",
        CLIENT,
        "POST",
        "/api/projects/",
        {"title": "", "payment_amount": "-5"},
    )
    return project


def applying(rec, ctx, project):
    application = rec.call(
        APPLYING,
        "Apply to a project",
        "`quoted_amount` and `timeline_days` are optional. The "
        "cover note is checked for scams (outside payment requests, phone numbers); a clearly "
        "unsafe note is refused.",
        WORKER,
        "POST",
        f"/api/projects/{project['id']}/apply/",
        {
            "cover_note": "I have built 40+ reception desks. I can start Monday.",
            "quoted_amount": "88000",
            "timeline_days": 12,
        },
    )
    rec.call(
        APPLYING,
        "Applying twice is refused",
        "",
        WORKER,
        "POST",
        f"/api/projects/{project['id']}/apply/",
        {"cover_note": "Again"},
    )
    rec.call(
        APPLYING,
        "Pass on a project",
        "Hides the project from this user's feed.",
        WORKER,
        "POST",
        f"/api/projects/{ctx.dashboard.pk}/pass/",
    )
    rec.call(APPLYING, "My applications", "", WORKER, "GET", "/api/applications/")
    for status_value in ("SHORTLISTED", "ACCEPTED"):
        rec.call(
            APPLYING,
            f"Client marks the application {status_value}",
            "`status` is SHORTLISTED, ACCEPTED or REJECTED. The worker is notified.",
            CLIENT,
            "PATCH",
            f"/api/applications/{application['id']}/",
            {"status": status_value},
        )
    rec.call(
        APPLYING,
        "Add a payment note",
        "Either side records what was paid offline (shown in the case timeline if there is a dispute).",
        CLIENT,
        "POST",
        f"/api/applications/{application['id']}/payment-note/",
        {"note": "Paid 40% advance (₹38,000) by UPI on Monday."},
    )
    rec.call(
        APPLYING,
        "Finish the project",
        "One outcome per accepted application: COMPLETED, ABANDONED or "
        "CANCELLED_AFTER_ACCEPT. `delivered_on_time` feeds the worker's on-time rate.",
        CLIENT,
        "POST",
        f"/api/projects/{project['id']}/complete/",
        {
            "outcomes": [
                {"application_id": application["id"], "outcome": "COMPLETED", "delivered_on_time": True}
            ]
        },
    )
    rec.call(
        APPLYING,
        "Client reviews the worker",
        "Rating 1 to 5. Reviews from more credible reviewers count more.",
        CLIENT,
        "POST",
        f"/api/projects/{project['id']}/reviews/",
        {"reviewee_id": ctx.varun.pk, "rating": 5, "comment": "Excellent finish, on time."},
    )
    rec.call(
        APPLYING,
        "Worker reviews the client",
        "",
        WORKER,
        "POST",
        f"/api/projects/{project['id']}/reviews/",
        {"reviewee_id": ctx.omkar.pk, "rating": 5, "comment": "Clear brief, paid on time."},
    )
    rec.call(APPLYING, "Reviews of a profile", "", WORKER, "GET", f"/api/profiles/{ctx.varun.pk}/reviews/")
    return application


def ranking(rec, ctx):
    url = f"/api/projects/{ctx.showroom.pk}/applicants/"
    rec.call(
        RANKING,
        "Ranked applicants (page 1)",
        "Only the project owner can see this. Best match first, 20 per page (`?page=2`). Each row has "
        "`final_score` (0-100), `reasons` (short plain-English badges to show as chips), "
        "`is_rising` (a promising newcomer given a fair chance on page 1), `distance_km`, "
        "`eligible` and `conversation_id` (null until a chat is opened).",
        CLIENT,
        "GET",
        url,
    )
    rec.call(
        RANKING,
        "Applicants who are not eligible",
        "`tab=not_eligible` lists people who fail a hard rule, each "
        "with the reason (too far, missing a mandatory skill, remote-only...).",
        CLIENT,
        "GET",
        f"{url}?tab=not_eligible",
    )
    rec.call(
        RANKING,
        "Applicants still being scored",
        "`tab=scoring`: new applications are scored within seconds.",
        CLIENT,
        "GET",
        f"{url}?tab=scoring",
    )
    rec.call(
        RANKING,
        "Filter by status",
        "`status=SHORTLISTED` (or ACCEPTED, REJECTED).",
        CLIENT,
        "GET",
        f"{url}?status=SHORTLISTED",
    )
    rec.call(
        RANKING,
        "Why is this person ranked here?",
        "Full score breakdown for one applicant: every component "
        "(fit, reputation, proximity, verification, proposal, responsiveness) with its value.",
        CLIENT,
        "GET",
        f"{url}{ctx.varun_application.pk}/score/",
    )
    rec.call(
        RANKING,
        "Recalculate scores",
        "Owner-only. Normally not needed; scores refresh automatically.",
        CLIENT,
        "POST",
        f"/api/projects/{ctx.showroom.pk}/rescore/",
    )
    rec.call(
        RANKING,
        "Public profile",
        "What clients see about a worker: rating, completed projects, verified badges, skills.",
        CLIENT,
        "GET",
        f"/api/profiles/{ctx.varun.pk}/",
    )


def chat(rec, ctx, application):
    opened = rec.call(
        CHAT,
        "Open the chat for an application",
        "Returns the conversation id (creates it the first "
        "time). Only the client and the applicant can chat.",
        CLIENT,
        "POST",
        f"/api/applications/{application['id']}/chat/",
    )
    conversation_id = opened["conversation_id"]
    rec.call(
        CHAT,
        "Send a message",
        "Text up to 5000 characters. Messages asking for payment outside the platform "
        "get `risk_decision: WARN` and the conversation shows a safety banner.",
        WORKER,
        "POST",
        f"/api/conversations/{conversation_id}/messages/",
        {"body": "I will bring samples on Monday at 10."},
    )
    rec.call(
        CHAT,
        "Send a file",
        "multipart/form-data with field `attachment` (pdf, jpg, png, webp; max 10 MB). `body` is optional.",
        WORKER,
        "POST",
        f"/api/conversations/{conversation_id}/messages/",
        {"body": "Design sketch attached.", "attachment": sample_pdf("sketch.pdf")},
        multipart=True,
    )
    messages = rec.call(
        CHAT,
        "Read messages",
        "Newest first, cursor pages: follow `next` for older messages.",
        CLIENT,
        "GET",
        f"/api/conversations/{conversation_id}/messages/",
    )
    with_file = next((item for item in messages.get("results", []) if item.get("has_attachment")), None)
    if with_file:
        rec.call(
            CHAT,
            "Download a file right after upload",
            "Every upload is virus-scanned first (a few seconds). "
            "Until then the download answers this 400; show 'Checking file…' and retry.",
            CLIENT,
            "GET",
            f"/api/messages/{with_file['id']}/attachment/",
        )
    rec.call(
        CHAT,
        "Mark the conversation as read",
        "Resets the unread counter.",
        CLIENT,
        "POST",
        f"/api/conversations/{conversation_id}/read/",
    )
    rec.call(
        CHAT,
        "My conversations",
        "With `unread_count` and `last_message_at`.",
        CLIENT,
        "GET",
        "/api/conversations/",
    )
    rec.call(
        CHAT,
        "Create a group chat",
        "`member_ids` are profile ids of people you have worked with.",
        CLIENT,
        "POST",
        "/api/conversations/",
        {"name": "Reception desk team", "member_ids": [ctx.varun.pk]},
    )


def notifications(rec, ctx):
    items = rec.call(
        NOTIFY,
        "My notifications",
        "Filters: `is_read=true|false`, `category` (SECURITY, BILLING, "
        "MARKETPLACE, CHAT, VERIFICATION, CASE, PRIVACY, ANNOUNCEMENT). New ones also arrive live over "
        "the WebSocket.",
        WORKER,
        "GET",
        "/api/notifications/",
    )
    first = (items.get("results") or [{}])[0].get("id") if isinstance(items, dict) else None
    rec.call(
        NOTIFY,
        "Mark some as read",
        "Send `ids`, or send `{}` to mark everything read.",
        WORKER,
        "POST",
        "/api/notifications/read/",
        {"ids": [first] if first else []},
    )
    rec.call(
        NOTIFY, "Unread only", "", WORKER, "GET", "/api/notifications/?is_read=false&category=MARKETPLACE"
    )
    rec.call(
        NOTIFY,
        "My notification settings",
        "In-app is always on. Mandatory categories (security, billing, "
        "cases, privacy) cannot be switched off.",
        WORKER,
        "GET",
        "/api/me/notification-preferences/",
    )
    rec.call(
        NOTIFY,
        "Change notification settings",
        "Send a list with one item per category you change.",
        WORKER,
        "PATCH",
        "/api/me/notification-preferences/",
        [{"category": "MARKETPLACE", "sms": False, "realtime": True}],
    )
