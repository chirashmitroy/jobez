# Sample data: what is inside and what it proves

There are two ready-made databases in `samples/`, built by the seed commands from the real services (nothing is faked in the database: applications, reviews, payments and cases went through the same code users hit).

| Database | Load with | Size | Shows |
|---|---|---|---|
| **showcase** | `scripts/load_sample_db.sh showcase` | 1 MB | The ranking showcase (37 applications with planned outcomes), the edge-case lab (15 rules checked), scam → claim → payout, dispute, refused claims, billing and privacy journeys, staff roles |
| **scale_20k** | `scripts/load_sample_db.sh scale_20k` | 3.4 MB | One project with 20,000 applicants, to show the ranked list stays fast |
| **scale_1lakh** | `scripts/load_sample_db.sh scale_1lakh` | 15 MB | One project with 1,00,000 (1 lakh) applicants: speed, sensible ordering and hard rules at scale |

You can also build them yourself (deterministic, same results):

```bash
python manage.py seed_demo --reset --with-cases   # showcase marketplace + journeys
python manage.py seed_edge_cases                  # adds the edge-case lab and prints PASS/FAIL per rule
python manage.py seed_scale --applicants 20000    # use an empty database for this one
```

Files such as invoice PDFs and the evidence pack ZIP are stored on disk, not in the database. They exist after seeding; after restoring a dump, regenerate them by seeding instead if you need them.

---

## Signing in

**Members** (through the API, local development only):

```
POST /api/auth/dev-login/   {"email": "omkar@demo.fmc.local"}
```

**Staff console** (http://localhost:8000/staff-console/): when you run `seed_demo --with-cases`, the command prints every staff email with a fresh random password and a 2FA setup link (paste the `otpauth://` link into an authenticator app, or turn it into a QR code). After restoring a dump instead, set a password and 2FA yourself:

```bash
python manage.py changepassword staff-superadmin@demo.fmc.local
python manage.py add_staff_totp staff-superadmin@demo.fmc.local     # prints the 2FA setup link
```

Staff emails: `staff-superadmin@`, `staff-moderator@`, `staff-verifier@`, `staff-finance@`, `staff-investigator@`, `staff-claims-approver@`, `staff-claims-approver-2@`, `staff-privacy-officer@`, `staff-support@`, and the cyber cell officer `cyber-officer@` (all `@demo.fmc.local`).

---

## 1. The ranking showcase

**Project A: "Showroom interior fit-out"** (owner `omkar@demo.fmc.local`). On-site in Satellite, Ahmedabad; budget ₹2,50,000; Carpentry required (3 years), Interior Design and AutoCAD nice to have; maximum distance 25 km (FLEXIBLE); rising talent on.

Every person below was built to test one idea. The "Result" column is the real output of `python manage.py demo_ranking showroom-interior-fit-out`.

| Person | How they were set up | What the algorithm should do | Result |
|---|---|---|---|
| **Varun** | 8 years, 40 completed jobs, mostly 5★ from trusted clients, KYC, skills proven on the platform, 4 km away, quotes 95% of budget | Rank 1 | **#1**, 85.1 |
| **Neha** | 12 jobs, 4.5★ average, 1.5 km away, phone only | Top 3 | **#2**, 84.6 (closest of all) |
| **Riya** | Brand new, 0 jobs, Carpentry and AutoCAD tested, degree via DigiLocker, KYC, 3 km | On page 1 as "rising talent" | **#20**, labelled *rising* |
| **Chetan** | Same record as Neha, but quotes 30% of budget | Below Neha, flagged | **#11** (proposal score 0.44, "Quote far below budget") |
| **Bhavin** | Same record as Varun, but 5 active jobs and 4 wins this week | Below Varun, "Currently busy" | **#25** (busy dampener −10) |
| **Ravi** | Six 5★ reviews, all from brand-new accounts flagged as a review ring | Rating close to 4.0, not 5.0; below Neha | **#32** |
| **Farhan** | New, only self-claimed skills, 6 km | Eligible, low, not rising | **#33**, 42.6 |
| **Rohan** | 20 jobs rated about 2★, 3 abandoned in the last 60 days, an old restriction | Below Farhan | **#34** (penalty −37.9) |
| **Wasim** | Excellent record, 18 km away, his own travel radius is only 10 km | Eligible under FLEXIBLE, not under STRICT | **#28**; with `--strict`: *not eligible, "Outside their own work area"* |
| **Faisal** | Excellent record, lives in Vadodara (100+ km) | Not eligible | *"Beyond the project's maximum distance"* |
| **Rekha** | Works remotely only | Not eligible for an on-site job | *"Works remotely only"* |
| **Manoj** | No Carpentry | Not eligible | *"Missing a mandatory skill"* |
| **Sameer** | Account 1 day old; cover note asks for a "registration fee" and gives a WhatsApp number | Application refused, scam logged | Refused with risk score 84 (BLOCK); no application created |
| 25 "fillers" | 3–15 jobs, 4.3–4.7★, 3–15 km | Between Riya and Varun | #3–#31 |

Page 1 (`demo_ranking showroom-interior-fit-out`):

```
rank  name       final  fit   rep   prox  verif prop  resp  +bonus -pen  -busy  flags
1     Varun      85.1   1.00  0.96  0.45  0.50  1.00  0.60  1.2    0.0   0.0
2     Neha       84.6   1.00  0.85  0.74  0.20  1.00  0.60  2.2    0.0   0.0
3     Anvi       81.6   1.00  0.84  0.52  0.20  1.00  0.60  2.8    0.0   0.0
...
11    Chetan     79.2   1.00  0.86  0.74  0.20  0.44  0.60  2.2    0.0   0.0
...
19    Harsh      75.9   1.00  0.86  0.14  0.20  1.00  0.60  2.4    0.0   0.0
20    Riya       70.9   0.46  0.77  0.55  0.63  1.00  0.60  8.0    0.0   0.0    rising
NOT ELIGIBLE
-     Faisal     --     Beyond the project's maximum distance
-     Rekha      --     Works remotely only
-     Manoj      --     Missing a mandatory skill
```

Page 2 (`--page 2`) shows the people the algorithm pushes down for a reason:

```
25    Bhavin     75.1   1.00  0.97  0.45  0.50  1.00  0.60  1.2    0.0   10.0     <- busy
28    Wasim      74.6   1.00  0.89  0.03  0.20  1.00  0.60  2.0    0.0   0.0      <- far
32    Ravi       71.6   0.80  0.80  0.37  0.20  1.00  0.60  3.0    0.0   0.0      <- review ring dampened
33    Farhan     42.6   0.11  0.77  0.30  0.20  1.00  0.60  0.0    0.0   0.0      <- unproven skills
34    Rohan      10.6   0.38  0.59  0.37  0.20  1.00  0.60  0.0    37.9  0.0      <- recent abandoned jobs
```

**Rising talent on and off.** With `--no-rising`, Riya drops off page 1 and Thomas (#21) takes her slot. Rising talent exists so that good newcomers are not buried forever under people with long histories.

**Why is Varun first?** `demo_ranking showroom-interior-fit-out --explain varun@demo.fmc.local`:

```
skills: Carpentry PLATFORM 8y, Interior Design PLATFORM 6y, AutoCAD PLATFORM 5y
distance_km: 4.0
bayesian rating: 4.81 (prior 5 reviews at 4.0)
completed 40, abandoned 0, on time 40/40
components: fit 1.000, reputation 0.963, proximity 0.450, verification 0.500, proposal 1.000, responsiveness 0.600
final 85.08   reasons: 3/3 required skills · 3 verified skills · 4.0 km away · 4.8★ from 40 projects
```

**Why is Riya on page 1 with no history?** `--explain riya@demo.fmc.local`: fit 0.46 (2 of 3 skills, tested and confirmed), verification 0.63 (degree and KYC), exploration bonus +8.0, reasons "New to the platform", "Degree verified".

**Project B: "Inventory dashboard web app"** (remote, Python and Django required), `demo_ranking inventory-dashboard-web-app`:

```
1     Rekha      88.3   ...  strong Python/Django record (lives in Surat; distance does not matter for remote work)
2     Arjun      67.7   ...  rising: no history but tested Python and Django
3     Kunal      50.3   ...  10 past jobs rated 2★
```

Proximity is 0 for everyone here: on a remote project distance is ignored and the weight moves to skills and reputation.

---

## 2. The edge-case lab

`python manage.py seed_edge_cases` adds small projects named "Lab: …", each built to prove one rule, and checks the result itself. Current output: **All 15 edge-case checks passed.**

| Lab project | Situation | Expected | Got |
|---|---|---|---|
| Strict distance | Worker 12 km away whose own radius is 5 km | Not eligible: "Outside their own work area" | ✔ |
| Strict distance | Worker 8 km away inside their own 10 km radius | Eligible | ✔ 77.3 |
| Flexible distance | Same 12 km worker | Eligible (only the project's 25 km limit applies) | ✔ 75.8 |
| Flexible distance | Same 8 km worker | Eligible | ✔ 77.3 |
| Hybrid ignores distance | Worker 60 km away | Eligible, low proximity | ✔ 44.5 |
| Remote project | Worker who only works on-site | Not eligible: "Works on-site only" | ✔ |
| Status changes after applying | Worker restricted after applying | Not eligible: "Account is restricted" | ✔ |
| Status changes after applying | Worker deleted their only work area | Not eligible: "No work area set" | ✔ |
| Ties and review counts | Two workers with identical records | Identical scores | ✔ 78.99 and 78.99 |
| Ties and review counts | One 5★ review vs 30 reviews averaging 4.7 | Long record has the better reputation | ✔ 0.80 vs 0.92 |
| Penalty age and quotes | Abandoned a job 10 days ago vs 700 days ago | Recent penalty is larger (penalties fade) | ✔ 9.62 vs 0.68 |
| Penalty age and quotes | Quote at 160% of budget vs a fair quote | High quote scores lower | ✔ 0.51 vs 1.00 |
| Rising talent switched off | Promising newcomer | Not labelled rising | ✔ |
| Nobody applied | No applicants | Empty list, no errors | ✔ |
| Nobody qualifies | Mandatory skill nobody has | Everyone in "Not eligible" with the reason | ✔ "Missing a mandatory skill" |

---

## 3. Trust, cases, billing and privacy journeys (`--with-cases`)

| Journey | What happens | Where to look |
|---|---|---|
| **Scam and protection claim** | Kavita (Insured+) hires "Sameer 2", pays a ₹40,000 advance on UPI after he asks in chat (that message is flagged WARN), reports a scam with a cyber crime acknowledgement number 20 hours later and files a claim. A second account on the same phone ("Sameer 3") is linked. The investigator confirms fraud: both Sameers are banned. The claim scores the maximum 100% (40 base + 15 payment verified + 10 chat on platform + 10 fraud confirmed + 10 established member + 5 reported within 72 hours + 5 cyber crime complaint + 5 written terms), two different approvers approve it (above ₹25,000), and ₹40,000 is paid out. The case is referred to the cyber cell with a signed evidence pack. | Sign in as `kavita@demo.fmc.local`: `GET /api/cases/`; console as investigator or the cyber officer; `python manage.py demo_case <claim number>` |
| **Dispute** | Neha delivers shelving for Dinesh, who does not pay. Neha opens a dispute; Dinesh misses the response deadline, then answers late; the decision goes in Neha's favour and Dinesh gets a lost-dispute penalty in ranking. | `neha@` and `dinesh@demo.fmc.local` |
| **Refused claims** | Pooja files a claim 45 days after the incident (refused: "Claims must be filed within 30 days of the incident.") and one against Imran, who shares her device (refused, a scam case is opened against both and a "shared device" flag is raised). | Console moderation queue, `pooja@`, `imran@` |
| **Billing** | Meera upgrades Standard → Insured+ (credit note for the unused part), Tara takes a cooling-off refund, Dev is charged twice and the duplicate is refunded automatically, Isha uses coupon `DEMO20`. Every payment has a GST invoice. | `meera@`, `tara@`, `dev@`, `isha@demo.fmc.local`; console → Billing |
| **Privacy** | Varun downloads all his data, Farhan asks to delete his account (inside the 30-day grace period), Imran asks to delete his account but has an open case, so the deletion waits ON_HOLD. | Console → Privacy |
| **Staff** | One account per role, plus a second claims approver for the four-eyes rule. | Section "Signing in" above |

---

## 4. The scale databases

Both hold one project, "Load test: citywide electrical contract" (on-site in Ahmedabad, Electrical Wiring required, Plumbing nice to have), with synthetic applicants spread around the city. Their statistics (ratings, completed jobs, response times) are random, not built from real job history, so these databases prove **speed and robustness**; the showcase and the edge-case lab above prove the ranking **logic**.

### scale_1lakh: 1,00,000 applicants

Built with `python manage.py seed_scale --applicants 100000` (about 1 minute: 100,000 profiles, work areas, skills and scores, about 1,650 rows a second).

**Speed of the ranked list** (what the client's "Applicants" screen calls), median of 5 runs on a laptop:

| Page | Time |
|---|---|
| 1 (what clients see first) | 9 ms |
| 2 | 8 ms |
| 10 | 10 ms |
| 100 | 24 ms |
| 500 | 91 ms |

PostgreSQL itself answers page 1 in **0.07 ms**: `EXPLAIN ANALYZE` shows an index scan on `rank_main` reading exactly the 20 rows it returns, out of 100,000. The response time therefore stays flat however many people apply.

**Hard rules still hold at scale:**

| | Count |
|---|---|
| Applicants | 100,000 |
| Eligible | 74,728 |
| Not eligible: "Beyond the project's maximum distance" | 25,272 |
| Shown as rising talent | 14,434 |

**Score spread among eligible applicants:** lowest 8.6, quarter 38.5, middle 44.2, three-quarters 53.5, top 1% above 66.1, best 74.5. The scores are spread out rather than bunched, so the order is meaningful.

**Page 1** (the same query the API uses):

```
1   Load 95998   74.5  rising  1/2 required skills, 1 verified skills, 0.5 km away, New to the platform, Rising talent
2   Load 94168   74.3  rising  ... 0.6 km away, New to the platform, Rising talent
3   Load 48327   74.2  rising  ... 0.6 km away
4   Load 48701   74.1  rising  ... 0.7 km away
5   Load 93656   70.5          1/2 required skills, 1 verified skills, 0.9 km away, 4.5★ from 12 projects
6   Load 72780   70.3          ... 0.6 km away, 4.1★ from 3 projects
...
13  Load 70383   69.6          ... 1.1 km away, 4.6★ from 20 projects
20  Load 83321   69.2          ... 1.0 km away, 4.3★ from 12 projects
```

Out of 1 lakh people, page 1 holds the closest, best-rated, verified workers, plus the four best newcomers in the reserved rising-talent slots (the `rising_share` setting), so new people are never buried.

`demo_ranking` is meant for the small showcase: it also lists every ineligible applicant, so on this database it takes minutes. Use the API (`GET /api/projects/{id}/applicants/`) or the Django shell to look at it.

### scale_20k: 20,000 applicants

Same project with 20,000 applicants: page 1 in 17 ms, page 10 in 12 ms, page 500 in 75 ms.

### Even bigger

The spec target is page 1 under 50 ms with 10,00,000 (10 lakh) applicants. Run `python manage.py seed_scale --applicants 1000000` on an empty database to try it (about 10 minutes; the dump would be about 150 MB, too big to keep in git).
