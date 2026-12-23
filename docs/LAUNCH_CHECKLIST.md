# Launch Checklist

For going from "deployed" to "announced". Work top to bottom; do not launch with an unchecked item in
sections 1–3. Deployment steps themselves are in [`DEPLOYMENT.md`](DEPLOYMENT.md). Items marked
**(you)** need a decision or an account from you; everything else is a check.

---

## 1. Go / no-go — production is really production

- [ ] **Live keys everywhere**: Clerk production instance, Stripe live mode (price ids, secret key and webhook secret all re-created in live mode), OpenAI key with a monthly spend limit
- [ ] `AUTH_ENABLED=true`; the Railway startup log shows **no** `config |` warnings
- [ ] `GET /runs` without a token → **401**; with another user's token on someone's run → **404**
- [ ] `FRONTEND_URL`, `CORS_ORIGINS`, `CLERK_AUTHORIZED_PARTIES` and Clerk's allowed origins all name the final public domain (not a preview URL, not localhost)
- [ ] Database is on `DB_SSLMODE=require`; `setup_db.py --check` says `READY`; the example corpus is seeded
- [ ] The full smoke test in `DEPLOYMENT.md` §9 passed **with live keys**, including one real payment (refund it afterwards) and one real cancellation
- [ ] The Stripe webhook shows recent deliveries with status 200
- [ ] No secrets in the repository or in the frontend bundle (`git grep -n "sk_live\|whsec_\|sk-"` matches only the placeholders and test values — `sk-placeholder`, `sk-yourkey`, the test secrets in `backend/tests`; only `pk_…` keys appear in the built JavaScript; `.env` files are not tracked)

## 2. Cost and abuse protection

- [ ] Monthly spend limit set on the OpenAI key, with an alert at 50 % and 80 %
- [ ] Cost of one typical run measured (usage before/after) and written down: ________ per run
- [ ] Worst-case launch-day estimate: sign-ups × 3 free runs × cost per run = ________ — and that number is acceptable
- [ ] **(you)** Decide whether the free limit should stay at 3 for launch, or be lowered/raised (`FREE_RUNS_PER_MONTH`)
- [ ] Clerk sign-up protection is on (bot protection / email verification) so free runs cannot be farmed with throw-away accounts
- [ ] Anyone can reach `/docs` (the API's interactive docs) — decide whether that is fine; the data routes are protected

## 3. Be able to see and fix problems

- [ ] Someone reads the Railway logs daily for the first week; the person knows how to redeploy a previous build
- [ ] **(you)** An error-monitoring or uptime service is chosen (none is set up yet) — at minimum an uptime ping on `GET /`
- [ ] A support address exists and is shown in the app or on the landing page
- [ ] Database backups: either accepted as "none" for now, or a scheduled `pg_dump` / paid backup plan is in place
- [ ] Rollback rehearsed once: redeploy the previous Railway build, confirm the site still works

## 4. Legal and trust basics (a product that takes payment and processes user text)

- [ ] **(you)** Terms of service and privacy policy pages, linked from the app. The privacy policy must say that requirement text is sent to OpenAI for processing, and what is stored
- [ ] Stripe account has its business details, statement descriptor and support contact filled in
- [ ] Refund / cancellation policy stated (cancellation is self-service in the customer portal)
- [ ] **(you)** Decide how long run data is kept and whether users can delete their runs (there is no delete button yet)

## 5. Product Hunt listing

Product Hunt is where the launch is announced; it does not host anything (see `DEPLOYMENT_OPTIONS.md`).
Its form fields and rules change, so check the current requirements when preparing the listing.

- [ ] **(you)** A Product Hunt account, ideally with some history, and a launch date chosen
- [ ] Name and one-line tagline (what it does for whom: "Turn a feature request into user stories, tasks, acceptance criteria and test cases")
- [ ] Short description: the problem, the four-stage pipeline, human review, exports (Excel, Markdown, Jira CSV, JSON), free tier
- [ ] 4–6 screenshots from the real app: the pipeline view, a test case card, the review screen, the export dialog, the usage banner
- [ ] A short demo video or GIF (a feature request in, a full traceable set out — under a minute)
- [ ] The link goes to the live app; a first-time visitor reaches sign-up in one click
- [ ] First comment from the maker drafted (the story behind it, what to try first, what is not built yet)
- [ ] Pricing is visible and matches what Stripe charges ($29 Individual, $99 Team, 3 free runs per month)
- [ ] A sample feature request is pre-filled or suggested on **New Run**, so a visitor's first run works without thinking

## 6. Launch day and after

- [ ] Smoke test again on launch morning
- [ ] You are around to watch logs, the OpenAI usage dashboard and Stripe for the first hours
- [ ] Reply to comments quickly; note every confusing moment and bug reported
- [ ] After a week: how many sign-ups, how many completed a run, how many hit the limit, how many paid, what it cost — and decide whether real users want more (then consider Impact Analysis, Phase 9)

---

### Not done yet, so do not promise it in the listing

- Shared team workspaces (the Team plan is only "unlimited runs" for one account)
- Impact analysis (affected services and tests) — deliberately deferred until real users ask for it
- Deleting runs, and anything that needs a real Jira import test: the Jira CSV follows the importer's documented columns but has not been imported into a real Jira
