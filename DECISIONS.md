# Decisions

## 2026-11-21 — General lead-finder profile and session activity

The app presents as AI Lead Finder. The legacy profile filename and id stay unchanged to preserve references in fixtures and stored records. The profile's sender identity is placeholder-only until supplied by the owner. The permit source uses no trade-specific include or exclude criteria.

Activity tiles use a fresh `%LOCALAPPDATA%\AI Lead Finder\sessions\<timestamp>` root for each `run_app.ps1` launch. This starts a new visible work session while retaining prior data. Kill-switch checks always include the repo root and the selected data root.

The Find workflow keeps sender occupation/service and recipient company industry separate. The selected company result's industry and the user-entered sender field guide tailored writing. This context does not authorize invented facts or needs about the recipient. Funnel analytics are not shown in the app navigation.

## 2026-11-21 — NAICS-only target search

The user selects the recipient industry through a fuzzy NAICS picker. Live company results must include one of the selected NAICS codes; unknown classifications are excluded to avoid unrelated businesses. The UI shows 25 results at a time, supports paging, and bypasses the source cache on each new Search action. A repeated search advances to unseen matches when the source returns them.

The live profile enables SAM.gov only. SEC EDGAR and Phoenix/Tucson permit feeds are not part of this company-finding workflow. The results page suppresses low-level source diagnostics; it states only that live records are unavailable if the configured company source cannot return data. SAM access still requires its configured API key.

The sender occupation/service field is arbitrary free text. Example industry synonyms are search convenience only and do not limit the roles a user can enter for draft perspective.

## 2026-11-18 — Stack

Python 3.11, Streamlit, and Pydantic v2. PyYAML for profiles and the pipeline file. pytest for tests. Streamlit and the Anthropic client are listed now and unused until later milestones.

## 2026-11-18 — Domain profiles in YAML

Scoring rules, approved claims, subject lines, banned phrases, and sender identity live in `config/profiles/*.yaml`. The Python package does not name an industry or a profile id. `validate_samples` discovers profiles by listing `config/profiles/*.yaml`.

## 2026-11-18 — Deterministic scoring and exclusions

Scoring and exclusion rules are stored in this milestone and applied in code in M2. The model does not decide who is worth a draft.

Tier labels: hot is score ≥ `hot_min`, warm is `warm_min` through `hot_min - 1`, cold is below `warm_min`. `draft_threshold` is a separate gate. A score of 60 is warm and draftable. A score of 50 is warm and is not drafted.

The pipeline file is rejected unless `0 <= warm_min < hot_min <= 100` and `0 <= draft_threshold <= 100`. `consent_status_is` is a list of consent values (the sample file uses `["none"]`). `do_not_contact_is` is a bool.

## 2026-11-18 — AI selects approved claims by ID

The tailor step (M3) picks claim ids from the profile. It does not write claim text. Prospect facts appear only as `{{tokens}}` rendered by code.

## 2026-11-18 — Code-only verifier

`src/leadgen/verifier.py` stays deterministic Python. It does not import an AI or network library. The same rule covers `scoring.py` and `metrics.py`.

## 2026-11-18 — Blind evaluator

A skeptical-buyer rubric (M3) sees only the rendered email, not the score or the rationale. One capped revision runs if the verifier or the evaluator fails.

## 2026-11-18 — Simulated send

No module imports smtplib or any email/SMS-sending library. "Send" means writing a file under `outbox/`.

## 2026-11-18 — Append-only flight recorder

`runs/flight_recorder.jsonl` is append-only (M3). Writes are single-threaded.

## 2026-11-18 — Synthetic data only

Sample prospects and outcomes are fictional. Email addresses end in `@example.com`. No customer data.

## 2026-11-18 — Compliance checks are demo rules

Banned phrases, consent flags, and the opt-out line are teaching rules. They are not legal advice.

## 2026-11-18 — Scoring-rule allowlist

A `range` rule may name `last_engaged_days` or an `int` attribute. An `in` rule may name `source`, `consent_status`, `region`, or a `str` attribute. Anything else is rejected. `min` and `max` are inclusive and are stored, not applied, in M1. A range rule with neither `min` nor `max` is rejected.

## 2026-11-18 — YAML value `none` is quoted

In YAML 1.1 the bare word `none` is null. Profile values and `consent_status_is` quote it so it stays the string `none`.

## 2026-11-18 — Editable install from src/

`requirements.txt` ends with `-e .`. `src/leadgen/__init__.py` is empty so `python -m leadgen.validate_samples` works. `*.egg-info/` is gitignored.

## 2026-11-18 — Kill switch reads .env without overriding the process

`python-dotenv` loads `.env` from the repo root, or from the `root` argument when `is_engaged` is given one. `override=False`, so a variable already set in the environment is left as-is. The switch is on when `LEADGEN_KILL_SWITCH` is `1` or a `KILL_SWITCH` file is present. The `.env` test changes directory into `tmp_path` and passes that directory as `root`, so it does not read the repo `.env`.

## 2026-11-18 — Shared repo_root()

`src/leadgen/paths.py` is one function. Profiles, loaders, the kill switch, and the sample validator use it.

## 2026-11-18 — Two Cursor rules

`governance.mdc` covers `verifier.py`, `scoring.py`, and `metrics.py`. `outbox.mdc` covers `outbox.py`. One rule file has one body. Neither file restates `AGENTS.md`.

## 2026-11-18 — Fictional senders

Copperline: Morgan Ellis, 100 Example Way, Phoenix, AZ 85000. Desert Peak: Avery Cole, 200 Example Way, Phoenix, AZ 85000. Both profiles share one opt-out sentence. The call to action is fixed text on the profile.

## 2026-11-18 — Outcome rows

Record ids and dates were not in the build prompt. They are frozen in the outcome CSV files. Stage mix, confirmed before those files were written:

- b2b_services: won 2 (18000, 24000), lost_after_meeting 1, meeting 1, replied 2, sent 2.
- home_services: won 3 (9500, 7200, 350), lost_after_meeting 1, meeting 0, replied 1, sent 3.

Blank `deal_value` cells are empty, not zero. Won totals are 42000 and 17050.

## 2026-11-19 — Exclusions before scoring

`apply_exclusions` runs first. A person is excluded when `do_not_contact` equals `do_not_contact_is`, or when `consent_status` is in `consent_status_is`. If both match, the reason is `do_not_contact`. One reason is kept. `qualify` does not build a `ScoreResult` for an excluded person.

## 2026-11-19 — Score trace

`rule_hits` lists every profile rule. `points` is that rule's weight. `matched` says whether this prospect earned it. The total is the sum of the matched weights. Range bounds are inclusive. Tier and `draft_eligible` come from `pipeline.yaml`. A score of 60 would be draftable. The tier labels stay separate from that gate.

## 2026-11-19 — Findings never block

Note checks fire on a case-insensitive phrase in the notes. `flag_when` is an inclusive extra test and requires a declared int attribute. A check that names an attribute and has no `flag_when` fires on the phrase alone. Findings go to the human. `passed` ignores them.

## 2026-11-19 — Renderer fills tokens

Code replaces `contact_first_name`, `organization`, `region`, and `sender_name`. Subject lines stay on the M1 allowlist (`organization` and `contact_first_name` only). Bullets use approved claim text in the draft's claim order. The footer is code, so the digit check does not read it.

## 2026-11-19 — Banned phrases

`phrases.py` is the one matcher. A phrase of letters and spaces matches whole words, so "freedom" does not trip "free". A phrase with any other character, such as `$` or `% off`, matches as a substring. Profile load uses the same function on claims, subjects, and the CTA.

## 2026-11-19 — Verifier

`verify` recomputes eligibility and raises `IneligibleProspect` for an excluded person or a score under the draft threshold. Blocking checks cover the AI-written hook and bridge, plus subject id, claim ids, and evidence. Each issue message names the offending text. `max_ai_words` is 90 and `max_claims` is 2. `max_ai_words` must be at least 10. `max_claims` must be at least 1.

## 2026-11-19 — Claim ids are a set

Tailor and draft `claim_ids` match when the sets are equal. Order does not matter, and a swap is not `claim_mismatch`. A repeated id in either list fails `claim_count`, as does a count outside 1 through `max_claims`. The renderer still prints claims in the draft's order.

## 2026-11-19 — Funnel

Every outcome counts as sent. Replied also includes meeting, won, and lost_after_meeting. Meeting also includes won and lost_after_meeting. Rates divide by sent. `avg_deal` is `won_value / won` rounded to two places. An empty list yields zeros and does not divide by zero.

## 2026-11-19 — Qualify prints only

`python -m leadgen.qualify` checks the kill switch, then prints the ranked table, exclusions, findings, and funnel. It writes no files.

## 2026-11-19 — Three vendors, keys outside the repo

The Tailor calls Google, the Drafter calls Anthropic, and the Evaluator calls OpenAI. Defaults live in code. `LEADGEN_<ROLE>_PROVIDER` and `LEADGEN_<ROLE>_MODEL` override them. No temperature and no thinking budget are set. Anthropic sends `max_tokens=4096` because that API requires a cap. Each call times out after 60 seconds.

The class default is live. Offline replay remains the test mode and the no-Wi-Fi backup. Keys load from the first existing file among `LEADGEN_ENV_FILE`, `C:\Users\msell\secrets\workuity.env`, and `C:\Users\msell\secrets\leadgenerator.env`. A missing key names the variable and does not construct a client. `LEADGEN_DEMO_TEMPT=1` adds one discount instruction to the Drafter on attempt 1 and logs `red_team` true.

## 2026-11-19 — Vendor failures stay one line

A quota, auth, missing-model, or timeout response raises `ProviderError` with the provider, model, HTTP status, and a one-line reason. Keys are scrubbed out of that reason. `leadgen.run` prints the role, provider, and reason, records an `error` event, and exits. `check_keys` prints the same reason after `call fail`. `ConfigError` remains the signal for a missing key or a bad setting.

The kill switch is checked before every model call and before approval.

Ineligible prospects are refused with a flight-recorder line and no run folder. Everyone else gets one run folder. The tailor gate checks claims and evidence by re-reading `tailor.json`. A failure there retries the tailor. A verifier or evaluator failure retries the drafter. The run has one retry. Compliance that is still failing is `BLOCKED`. Quality that is still under the bar is `PENDING_APPROVAL` with `evaluator_below_bar` true. The evaluator sees only the rendered message and `buyer_persona`. Code applies the bar. The model does not return pass or fail.

## 2026-11-19 — Approval writes a file, not an email

A named person chooses `APPROVED`, `EDITED`, or `REJECTED`. Findings must be acknowledged when any exist. The draft on disk is hashed at verification and checked again at approval. An edit is run through the same verifier. `REJECTED` writes nothing to `outbox/`. An accepted decision writes `outbox/<run_id>.txt` once, after the approval file is read back from disk. A second decision is refused.

## 2026-11-20 — Class page calls decide

`decide` holds the approval rules. `python -m leadgen.approve` prints the message `decide` returns, so the CLI lines stay the same. The Streamlit Review tab calls `decide` and shows that message on the page.

The page is layout only. `ui_data.py` shapes the ranked table, attempt comparison, logbook, and outbox list. `run_prospect` accepts an optional progress callback and still writes the same files. A model call happens only when Run is pressed. The red-team toggle sets `LEADGEN_DEMO_TEMPT` for that click only.

Runs and the outbox go to `LEADGEN_DATA_ROOT` when that variable is set, and to the repo root otherwise. Profiles, prompts, and sample files still come from the repo. Tests point the data root at a temp folder. The theme and the three processed photos live in this repo. Each photo is under 150 KB.

## 2026-11-20 — Public-record search

Search reads three public sources through one adapter shape: source name, source record id, source URL, and record date. The profile YAML names which sources to use and how fresh each one is. SAM.gov uses 400 days and its last-update date. Phoenix permits and EDGAR use 180 days.

SAM.gov is the Entity Management API, public sections only, with `SAM_API_KEY`. Responses cache under `runs/source_cache/` for 24 hours. The cache key and the file omit the API key. EDGAR matches `company_tickers.json` by exact normalized business name and does not guess. Phoenix uses the published ShapePHX permit points. That layer has no valuation, so value stays blank.

A stale record is a flag beside the main label. The label is Named contact, Business phone on record, or Mailing address only, and only when the record contains that channel. Records are de-duplicated on UEI, or on name plus address, before suppression and ranking. Suppression matches business name, domain, or UEI.

A prospect with no email still runs through the existing pipeline. The draft is verified as before. The approval screen shows the channels on the record. The outbox file adds the line "No email on record". Scoring, verifier, and approval rules are unchanged. The flight recorder adds `search`, `source_call`, and `add_to_pipeline`.

## 2026-11-20 — Three income-model profiles

`ai_automation_services`, `admin_assist_services`, and `newsletter_sponsorships` are YAML, sample CSVs, and offline replays. The pipeline, scoring, verifier, and approval code are unchanged. Each profile bans earnings language, including `$` and `%`, and flags a note that asks for a guaranteed result or an ROI. Approved claims describe the service. The admin claims say a person reviews the work.

Search for the first two is SAM.gov by NAICS `541511` and `561110`. The letter profile searches SAM.gov for Phoenix, AZ, with no NAICS. Freshness is 400 days.

`menu_order` defaults to 0. The new profiles set 1, so the picker still opens on the original profile. The Python names no profile id.

## 2026-11-20 — Class page a person can use

The screen is layout. Search, scoring, the verifier, and approval are unchanged. A widget key owns its value. The page sets that value in the button click, or before the widget is created, and it does not pass both a default and a key. An example writes the request into the box and runs the search. Update results calls `execute` with the edited fields and does not translate the sentence again.

The sidebar is the business and Practice data or Live. A red notice appears only when the kill switch is on. Check keys and the red-team toggle are on Settings. Check keys still does not show a key. The stored status file still says `PENDING_APPROVAL`. The page says "Waiting for your approval".

The theme is light. It lives in `.streamlit/config.toml` and `ui_theme.py`. Text on each surface meets a 4.5 contrast ratio. The page does not render an image, and the repo does not ship one. The earlier light-on-white inputs came from a light text color painted on the whole page, which the white inputs inherited.

## 2026-11-20 — Guided wizard

The class page is five steps: Find, Shortlist, Draft, Review, and Send. A step that is not ready stays put and says why. The current step has one primary button. Logbook, Funnel, and Settings stay in the main area and open from More, so Check keys and the red-team toggle are not sidebar widgets.

The counts are businesses found, the ranked shortlist, drafts still waiting, approved decisions, and outbox files. A run that already has `approval.json` is not counted as waiting. The stored status file is still `PENDING_APPROVAL`.

White text failed the 4.5 ratio on the bright teal, green, amber, and coral, so those fills are a darker shade of the same hue. The waiting chip keeps the bright amber and uses dark text. The current step, the primary button, and the disabled primary button set their own text color, so the page color does not cover them. Icons are inline SVG. The page still does not ship a picture.

## 2026-11-20 — Mailbox draft and send

Practice is still the outbox file written when a person approves. Gmail and Outlook are a later step, and only for a note that already has an approval record. The Gmail scope is `gmail.compose`. Graph uses delegated `Mail.Send` and `Mail.ReadWrite`. `Mail.ReadWrite` can read mail, because that is what Graph requires to create a draft. The client never lists or reads messages.

Save as draft is the default. Send now requires a second confirmation. Demo safety defaults on, for the session only, and blocks a send to anyone except the allowlist or the signed-in account's own address. A draft is still allowed. Each run can be sent once. The session cap defaults to 5. The kill switch blocks both. A prospect with no email is refused. Nothing is marked sent unless the provider returns a message id. The flight recorder stores the destination, account, recipient, message id, approver, and result, and does not store the body or a token. Client files and tokens stay in `C:\Users\msell\secrets`.

## 2026-11-21 — Industry match and county size totals

Find matches typed text to an official 2022 NAICS title with `difflib` and `config/naics_synonyms.yaml`. The person keeps chips. The request URL receives the code only. A NAICS code is allowed when it is in that official list, so a search can leave the profile's short list. `999999` and any other code that is not on the list are still dropped. Phoenix runs only when `config/permit_map.yaml` maps a chosen code to a permit type that profile already allows. Otherwise that source is skipped.

Size bands are the Census classes 1–49, 50–249, 250–499, and 500–999. A record with no headcount stays in the list unless "Only show businesses with a known size" is on. Nothing is estimated. SAM.gov's employee count is not public, EDGAR submissions have no headcount, and the Phoenix fields used here have none. Live mode says so and points to the Market size card.

The card reads County Business Patterns for 2023, the latest year the Census Bureau has published, for the county on the profile. The default is Maricopa County, Arizona. It shows establishment counts by industry and size band. Those are county totals, not businesses. `CENSUS_API_KEY` is optional and is not stored in the 24-hour cache. If the call fails, one plain sentence is shown and the business search still returns.

## 2026-11-21 — Acme Plumbing is the product

The screen is one business, Acme Plumbing. The other profile files are test fixtures under `tests/fixtures/profiles/` so the older engine tests still load. The page does not list them.

Search starts from the metro areas, industry chips, and size. The translator runs only when the request box has text. If it fails after one retry, a plain message is shown and the field search still runs. A translator failure cannot empty the source list. Model JSON may include a fence, prose, or unknown keys. Unknown keys are dropped. NAICS codes are still checked against the CSV, and the other values are still checked against the fixed lists.

SAM.gov is queried once for Arizona. The metro cities are filtered in code. `sam_page_budget` is 5. A rate-limit or daily-limit response stops SAM, keeps the rows already fetched, and the status line is "SAM.gov daily limit reached; results resume tomorrow". Phoenix and Tucson page with their larger ArcGIS sizes, up to the 200-record cap. Tucson is the commercial building layer `PDSD_CommercialBldg`. There is no separate Pima County permit feed. Census cards cover Maricopa and Pima.

The shortlist is only businesses added from Find, saved in `runs/shortlist.json`. Scoring is 30 for the service area, 25 for a named contact, 25 for a recent permit, and 20 for an industry on the profile's fit list.

The sender name, postal address, and phone are placeholders in the YAML. While any of those three remains, Gmail and Outlook Send now is refused with "Add Acme's real sender name, address, and phone in the settings file before sending". Drafts and Practice still work. The only approved price is "$150 per hour plus parts". A discount or a different price is blocked. A model reply that cannot be read shows one plain message, retries once, and the raw error stays in the flight recorder. The logbook uses plain sentences.

## 2026-11-21 — Acme branding is screen only

The look is Acme's own: a top bar, a hero with an original wordmark and water drop, and a calm blue, sky, and slate palette. No real company's logo, mascot, or wording is used, and a test scans the repo for known names. The header words are in the profile YAML under `brand:` so the page code has no price or slogan in it.

The bar is a darker cyan, `#0E7490`, because white text on the bright `#06B6D4` fails contrast. The bright cyan is a thin line under the bar. Approved green `#16A34A` and amber `#F59E0B` carry dark text for the same reason. Red is used only for blocked. Hero text is checked against the lightest case: a white photo under the 62 percent overlay.

The hero photo is the owner's own file, git-ignored. Code shrinks it to a web copy under 150 KB and caches it. With no photo the hero is a gradient with a drop, and there is no error. Pillow does the resize. Only `ui_theme.py` and `.streamlit/config.toml` hold colors, and a test checks that.

## 2026-11-21 — Permit rows become businesses (M11.1)

A permit row is not a business. Both city layers were read field by field before any rule was written.

Phoenix layer `ShapePHXPermitsPoints_DL`, layer 0, 16,703 rows. Fields: OBJECTID, PERMIT_NUMBER, PERMIT_TYPE, PROJECT, STATUS, PERMIT_ISSUE_DATE, CONTACT, SCOPE, X, Y, PLANREVIEW, ADDRESS, PERMIT_TYPE_DESC, PERMIT_NAME, GLOBALID, OWNER_NAME, LASTMODIFIEDDATE, APN, RECORD_ID. PERMIT_TYPE is a semicolon path such as `Construction and Trades Commercial;Commercial;Commercial/Industrial;Tenant Improvement`. In the live sample OWNER_NAME and ADDRESS are almost always empty. CONTACT holds a contractor company, and sometimes a person. PERMIT_NAME is a site name or a work description. SCOPE is the work description. PROJECT is a case number.

Tucson layer `PDSD_CommercialBldg`, MapServer layer 81, 5,025 rows. Fields: OBJECTID, ID, MODULE, NUMBER, ADDRESS, UNITORSUITE, CITY, POSTALCODE, PARCEL, STATUS, TYPE, PREFIX, WORKCLASS, CensusCode, StructureType, APPLYDATE, ISSUEDATE, EXPIREDATE, COMPLETEDATE, VALUE, SQUAREFEET, PROJECTNAME, LAT, LON, WARD, DESCRIPTION, CSS_URL, ENGOV_URL, PRO_URL, SOURCE, DATASOURCE, ACTIVE. There is no owner, applicant, or contractor field. PROJECTNAME is filled on 787 rows and is sometimes a business or site, sometimes a description. TYPE is nearly always "Commercial Building", so WORKCLASS is the permit type. The Tucson query asks only for rows with a PROJECTNAME.

Business. The order is in the YAML (`search.permits.business_order`): owner, then a site name that reads as a name, then the contractor company. This puts the customer ahead of the contractor. The spec listed the contractor company first; flip the YAML list to change it. A site name is rejected when it starts with a digit, is an address or an intersection, is more than seven words, or contains a work word such as install, replace, modify, paving, or tie in. Rejected rows with no other name are dropped and counted.

Contact. A permit CONTACT is a named contact only when it is two or three plain words with no company word (Inc, Fire, Construction, and so on). Every row used to say "Named contact" because the old parser copied the contractor company into the contact field.

Relevance. The permit type decides first, then the work description. Sign, fence, gate, fire alarm, sprinkler, kitchen hood, electrical, demolition, and paving are left out. Tenant improvement, plumbing, water heater, backflow, grease, kitchen, and restroom work is strong. A customer type such as a hotel or a care home upgrades a building permit but never rescues a sign or a fire alarm. The left-out count and the dropped count are in each source's status line.

De-duplication. Rows with the same business name (ignoring Inc and LLC) and city become one row with a permit count and the latest permit date.

Scoring, 100 points, all in the YAML: service area 20, named contact 15, latest permit recency 25 (90 days 25, 180 days 18, one year 10, older 3), permit type tied to plumbing 25 (strong 25, some 12), permit count 10 (three or more 10, two 6, one 2), industry on the fit list 5. The new `grade` rule type gives partial points; its `points` is the most it can give. Sort is score, then latest permit date.

The translator failed on live output because the model sent `null` for empty text values and a bare string where a list belongs. `SearchFilter` now accepts both. Two captured replies are in `tests/fixtures/translator/`.

The summary line is plain words. The size breakdown shows only when a size was chosen and some record carries a size. City permits carry none.
# 2026-11-21 — NAICS and SIC selection

- Industry suggestions use the full 2022 U.S. Census NAICS structure instead of a short hand-maintained sample catalog, so users can search across industries. Near matches are shown for explicit user choice, while weak unrelated matches are suppressed.
- A selected NAICS may show a related legacy SEC SIC classification when a crosswalk entry exists. SIC is descriptive legacy metadata; live company search remains NAICS-driven.

# 2026-11-21 — Visible search criteria

- After a suggestion is chosen, preserve the typed phrase but collapse the suggestion list and display the selected NAICS code as the active search criterion. This keeps the search request visible and avoids confusing the user with persistent suggestion buttons.
- Remove Census change-indicator markers from displayed NAICS titles. Show the related SIC selector only when there is an explicit crosswalk entry, and explain when the selected NAICS lacks one.
- Blend Streamlit's otherwise empty header strip into the page surface so it does not appear as an unexplained black bar.


# 2026-11-22 — Live copy on Streamlit Community Cloud

- The link is open, with no password. One person gets it by email, and Mike accepts the API cost for one user. If it leaks, rotate the three provider keys or delete the app.
- On Cloud nothing is sent from the server. Gmail and Outlook connect, draft, and send are hidden. An approved note offers "Copy email" and "Open in my email app" (a `mailto:` link), so the person sends from their own mailbox.
- "Check keys" is hidden on Cloud so a visitor cannot spend API calls with it.
- Settings load order: environment variable, then Streamlit secrets, then the local key file, then `.env`. A missing key file or missing secrets is not an error. Live model mode is the default on Cloud.
- Cloud is detected by the repo path starting with `/mount/src/`. `LEADGEN_CLOUD=1` or `0` overrides it, which is how tests and the fresh-clone check fake it.
- Data on Cloud is a shared copy: `runs/` and `outbox/` are created at startup and reset when the app restarts.
- The permit tests now use a frozen copy of the old profile (`tests/fixtures/profiles/acme_permits.yaml`) because the live profile no longer carries permit rules.

# 2026-12-19 — Synthetic fields for later Apollo-style search

- This step only prepares `sample_data/az_companies`. It does not change Find or add More Filters.
- Existing company and contact ids, names, emails, and other values stay as they were. The enricher only appends columns.
- Each company gets `time_zone`, derived in code from `state` and `city`. The six current cities map to `America/Phoenix`.
- Each contact gets `seniority`, `department`, `email_status`, `time_zone`, and `last_verified`. Seniority and department come from the existing title, with a fallback from `contact_role`. Title maps live in `config/az_directory_fields.yaml`.
- Email status is synthetic. It is not a live check of a real mailbox. Allowed values: Verified, Unverified, Bounced, No email. A blank email is always No email. Emails are never invented or filled in. Among contacts that already have an email, the shares are Verified 0.78, Unverified 0.19, Bounced 0.03. Those shares live in config.
- `IT` is an allowed department. Current titles do not include an IT role, so no row uses it yet.
- Seed `20261219`. Re-running `sample_data/az_companies/add_search_fields.py` with that seed writes the same file.
- `leadgen.az_schema.check_directory` rejects a missing or unknown value in the new fields.

# 2026-12-19 — Code-only stacked People and Companies search

- Search, later UI, saved searches, and the logbook share one Pydantic object, `LeadFilter`. Unknown values raise a plain message such as `Unknown seniority: Boss.`
- Filters stack with AND. Several values inside one filter combine with OR. Empty filters return every eligible row. Do-not-contact companies stay held back.
- People rows are contacts joined to their company. Companies rows are one row per company. A company matches a people-only filter when at least one of its contacts matches.
- Industry uses `industry.suggest`, so a misspelling such as `resturant` resolves to a NAICS code. A company matches when its code starts with that code.
- `saved_lists` is a stub until saved lists exist. An empty list does nothing. Any value is rejected with `Saved lists are not available yet.`
- The engine loads the Arizona CSVs once per repo root and keeps them in memory. Ranking reuses `directory.score`. People use that contact. Companies use the Final-say contact. Results sort by score, then name, and page at 25, 50, or 100.
- Each successful search appends one flight-recorder line: a plain sentence plus the filter object in `detail`.
- The current Find page and intro-email flow stay unchanged. This step does not call a model.

# 2026-12-19 — Lists, saved searches, and CSV export

- The current Find page stays as it is. A separate People and companies workspace uses the M17 search engine and `LeadFilter`.
- Named lists live in `runs/lead_lists.json`. Saved searches live in `runs/saved_searches.json`. Each list stores people or companies by id. Names are unique without regard to case.
- JSON and CSV writes under `runs\` go to a temp file, then replace the target, so a crash does not leave a half-written list.
- `saved_lists` now limits search to the chosen lists. Several list names combine with OR. Other filters still AND with that limit. An unknown list name raises `Unknown list: ….`.
- A saved search stores the current filter object. Loading it runs the same search. Deleting a list or a saved search asks for confirmation on screen.
- Export writes selected rows or the full result set to `runs/exports/` and offers the same file as a download. The cap is 5,000 rows. The file name and first line say the data is synthetic. The header row uses plain English.
- List changes, saved searches, and exports append plain sentences to the flight recorder.

# 2026-12-19 — Find stacked search, lists, and Draft hand-off

- Find keeps the original Search button, business results, and Search-to-Draft hand-off. Apply filters is a second path on the same step and uses `LeadFilter` plus the People and Companies engine.
- Apply filters maps the existing industry chips, employee size, and metro areas into that filter, then adds keyword, job title, seniority, department, lists, email status, revenue, and last verified.
- Last verified uses `verified_after` and `verified_before`. People view reads the contact date. Companies view reads the company date.
- Filters run only when Apply filters is clicked. Active filters show as removable chips with a match count. Clear all resets the new Find filters.
- Add to list, Export CSV, and saved searches reuse the JSON/CSV files under `runs/`. Write intro email sends the selected contacts into Draft with the contact id as the prospect id. Review, approval, the verifier, the send cap, the allowlist, and the kill switch stay as they are.
- The People and companies sidebar page stays. Company and contact data stay in `sample_data/az_companies`. No database was added.

# 2026-12-19 — README describes the live Find search

- `README.md` now describes the Find search controls in screen order: People/Companies, keyword, the new filters, More filters, Apply filters, chips, results, lists, saved searches, export, and Write intro email.
- The data section lists the new company and contact fields, including synthetic email status. The three exposure answers, owner Dr. Mike Seller, and the kill switch stay current for lists, saved searches, and CSV export under `runs/`.
- `tests/test_readme_matches_app.py` requires those filter names and screen sections in the README.
- Publish to `main` waits for the owner to reply `approved push`. Pushing `main` redeploys the live copy.
