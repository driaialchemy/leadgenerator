# AI Lead Finder

Code decides who to contact. The AI writes an introduction from the facts on record. Code inspects every draft. A person signs before anything is saved or sent.

You type your own occupation or service. You pick the industry, size, and metro areas you want. The app searches a synthetic Arizona company database and writes the email from your point of view. Find can also filter people and companies, keep lists and saved searches, export a CSV, and send a selected contact into Draft.

The live copy is at https://aileadfinder-aialchemy.streamlit.app/.

## Setup and tests

Requires Python 3.11. From this folder, in PowerShell:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt; pytest -q; python -m leadgen.validate_samples
```

Check the profile and pipeline files on their own:

```powershell
python -m leadgen.validate_samples
```

## The page

Launch it from this folder:

```powershell
powershell -ExecutionPolicy Bypass -File run_app.ps1
```

The page title is AI Lead Finder. The subtitle is "Find businesses in the field you choose."

On Find, three cards sit under the title:

- 1 · Find. Search 50,000 Arizona businesses by industry, size, and city.
- 2 · Draft. AI writes your introduction. Code checks every claim.
- 3 · Approve. You read, sign, and send. Nothing leaves without you.

Five counts sit under the cards: Businesses found, Previous searches, Drafts waiting, Approved, and Sent.

Five steps sit under the counts: 1 Find, 2 Previous Searches, 3 Draft, 4 Review, and 5 Send. A step that is not ready stays put and says why. Draft says "Run a search first." Review says "Nothing to review yet." Send says "Nothing sent yet."

The sidebar holds Search, People and companies, Previous Searches, Clear everything, How it works, and Usage guide. Logbook and Settings are under More. A red notice appears in the sidebar only when the kill switch is on.

### Find

Find asks for:

- Your occupation or service field
- Target company industry
- Employee size
- Only show businesses with a known size
- Metro areas: Greater Phoenix, Greater Tucson, and Northern Arizona
- Include businesses without a named contact

The industry box suggests official titles, including a misspelling. After you pick an industry, a Related SEC SIC code box can appear. Search reads the synthetic Arizona directory. It shows 25 businesses at a time. Show more adds the next matches. A new search never repeats a business already found. Next opens Previous Searches.

Under Search, Find also has a People and companies block. Set filters, then apply them. Search above still finds businesses the original way.

In screen order, that block asks for:

- People or Companies
- Keyword
- Job title
- Seniority
- Department
- Lists
- More filters: Email status, Revenue minimum, Revenue maximum, Last verified start, and Last verified end
- Apply filters, or Clear all

Filters do not run until you press Apply filters. Active filters then show as removable chips, with a count such as "26,898 people match". Save search and Load search sit beside the chips.

The results table has a checkbox on each row, plus Name, Title, Company, City, Email status, and Fit score. Previous page and Next page move through the matches. From the selected rows you can Add to list, Export CSV, or Write intro email. Export writes a synthetic CSV under `runs/exports/` and offers Download export. Write intro email opens Draft for the selected contact.

On the shared copy, Find also says: "Shared copy: searches and drafts reset when the app restarts."

### People and companies

The sidebar page People and companies searches the same directory. It can keep named lists, save searches, and export results. Find still has its own Apply filters path.

### Previous Searches

Previous Searches lists Saved searches first. Load search opens Find with that saved filter. If none are saved, the page says "No saved searches yet." It then lists earlier results by date and time: business, city, industry, contact, channels, score, and fit. If that list is empty, the page says "No previous results." Clear previous results lets those businesses appear in a later search. Next opens Draft.

### Draft

Draft lets you pull from the current search, or from a previous search by date. Pick a business and press Run. The page numbers the work in plain language: tailor the pitch, write the email, check for problems, and score the draft. A finished draft ends on "Waiting for your approval." Next opens Review.

### Review

Review shows the email, the contact channels, and any findings. If findings are listed, tick "I've read the findings." Type your name. You can open Edit the wording and change the opening and the middle. Then Approve, Approve with my edits, or Reject. Approve writes one file under `outbox/`. Reject writes nothing there. Next opens Send.

### Send

On this computer, Send offers Practice, Gmail, and Outlook. Practice leaves the approved note in `outbox/`. It does not email anyone. Gmail and Outlook can save a draft or send the note after you confirm. Send now is refused until Your details has a real name, mailing address, and phone. Setup for both mailboxes is in `docs/EMAIL_SETUP.md`.

On the shared copy, Gmail and Outlook are off. Send says: "Copy the approved note, or open it in your own email app and send it from there." The buttons are Copy email and Open in my email app.

### Logbook

Logbook is under More. The page says: "This is the record of the latest run." If no run is selected, it says "No run selected. Run someone first." Each line is a plain sentence.

Every run also appends to `runs/flight_recorder.jsonl`. Lines are only added. A later line does not rewrite an earlier one. The same run's files live under `runs/<prospect-id>-<UTC timestamp>/`.

### Settings

Settings is under More.

Your details holds Your name, Your company, Your phone, and Your mailing address. Save my details stores them. New drafts are signed with these details.

Connections lists the AI role, the vendor, and the model. Local Settings also has Allowlist only, Gmail, Outlook, and Check keys. Check keys reports whether each key was found and whether a one-token call worked. It does not show the key. On the shared copy, Connections ends with: "Gmail and Outlook are off on the shared copy. Approved notes are copied or opened in your own email app."

Live is the default. The launcher uses live mode when `LEADGEN_LLM_MODE` is unset. Offline is for tests:

```powershell
$env:LEADGEN_LLM_MODE="offline"
powershell -ExecutionPolicy Bypass -File run_app.ps1
```

## Data

Search reads `sample_data\az_companies`. The database is synthetic. Every company and contact is fictional.

- `companies.csv`: 50,000 businesses, 55 fields
- `contacts.csv`: 150,000 contacts, 21 fields, 3 per business, joined on `company_id`
- `industries.csv`: 50 industries
- `cities.csv`: Phoenix, Tucson, Mesa, Scottsdale, Tempe, Flagstaff
- `data_dictionary.csv`: every field explained

Company fields include company id, names, NAICS code and title, industry group, year founded, legal structure, ownership, employees, size band, locations, address, phone, website, email, revenue, expenses, income, growth, jobs, recent event, website and social facts, review scores, estimated budgets, systems in use, pain points, lead status, do-not-contact, last verified, a record note, and time zone.

Contact fields include contact id, company id, name, title, role, decision role, email, phones, preferred contact, years at the company, email opt-in, last contacted, headline, seniority, department, email status, time zone, and last verified. Email status is synthetic. It is not a live check of a real mailbox. Allowed values are Verified, Unverified, Bounced, and No email.

Lists, saved searches, and CSV exports stay as JSON and CSV under `runs/`. There is no database.

Size bands are 1–49, 50–99, and 100–250. Leave Employee size empty for any size.

Regions on Find are Greater Phoenix, Greater Tucson, and Northern Arizona. Greater Phoenix uses Phoenix, Mesa, Chandler, Scottsdale, Glendale, Gilbert, Tempe, Peoria, and Surprise. Greater Tucson uses Tucson, Oro Valley, Marana, and Sahuarita. Northern Arizona uses Flagstaff. The directory files themselves list Phoenix, Tucson, Mesa, Scottsdale, Tempe, and Flagstaff.

Phones use the 555-01xx fiction range. Emails and websites end in `.example`. About 4% of companies are marked do-not-contact. Search holds those records back.

## Live mode

Live mode calls the vendors listed under Settings > Connections. If `LEADGEN_LLM_MODE` is unset, the mode is live.

Keys live outside this repo and outside OneDrive. The program loads the first file that exists: `LEADGEN_ENV_FILE`, then `C:\Users\msell\secrets\workuity.env`, then `C:\Users\msell\secrets\leadgenerator.env`. It then uses variables already in the process. Do not copy that file into the repo. `.env.example` lists the variable names only.

Check the keys without printing them:

```powershell
python -m leadgen.check_keys
```

Each line says whether the key was found and whether a one-token call succeeded.

A missing key raises `ConfigError` naming the variable, before any client is constructed. The kill switch is checked first.

## AI roles

Settings > Connections shows these roles. The vendor and model come from the app config:

- Tailor the pitch: Google, gemini-4-argon
- Write the email: Anthropic, claude-fable-5-2
- Quality score: OpenAI, gpt-6.2-astra
- Read the request: Google, gemini-4-argon
- Why this fits: Google, gemini-4-argon

Find has no written request box. Connections still lists Read the request.

## Live copy

- URL: https://aileadfinder-aialchemy.streamlit.app/
- Redeploy: push to `main`. Cloud rebuilds. If the old look shows, Manage app, three-dot menu, Reboot.
- Secrets: only in the Streamlit Secrets box, never in the repo. Names: `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `LEADGEN_LLM_MODE = "live"`. Type straight quotes.
- Shared-copy differences shown on screen: Gmail and Outlook are off; an approved note gets Copy email and Open in my email app; searches and drafts reset when the app restarts; Check keys is hidden.
- The link is open (no password) by decision. See `DECISIONS.md`.

## Architecture

```
on-screen fields → synthetic Arizona directory (code) → score and rank (code) → Previous Searches → Tailor (AI) → Draft (AI) → Verifier (code) → Quality score (AI) → one capped revise → Human approval → outbox/ or, on this computer, Gmail/Outlook draft or send, or, on the shared copy, Copy email / Open in my email app; every step → runs/flight_recorder.jsonl
```

Code picks the businesses. The AI writes the introduction. Code checks the draft. A person signs before anything leaves.

## Governance

**Owner:** Dr. Mike Seller

**What can it do?**
It reads the synthetic Arizona company database and the profile YAML. It scores matching businesses. Find can search businesses the original way, or apply people and company filters, keep named lists, save searches, and export a CSV of synthetic rows. For a business or contact you pick, it drafts an introduction from the facts on that record and from your occupation. Code checks that draft. A second model scores it. A person approves it. Approval writes a file under `outbox/`. On this computer, after that approval, the signed-in user can save the note as a draft in Gmail or Outlook, or send it from that account. On the shared copy, the person copies the note or opens it in their own email app. Practice does not email anyone. The repo has no SMTP library. Email status on a contact is a synthetic field. The app does not check a live mailbox.

**What can it reach?**
Local files in this project: `config/`, `sample_data/az_companies/`, `runs/`, and `outbox/`. Keys are read from `C:\Users\msell\secrets\` when that file exists, and are not stored here. Search reads the synthetic directory on disk. It does not call a live company registry. Lists, saved searches, and exports write `runs/lead_lists.json`, `runs/saved_searches.json`, and `runs/exports/`. There is no database and no new secret for search. Live mode calls Google, Anthropic, and OpenAI for the draft. On this computer, when you connect a mailbox, it can also reach your Gmail or Outlook account to create a draft and to send. The Outlook permission `Mail.ReadWrite` technically allows reading mail, because Graph requires it to create a draft. The code never lists or reads messages. It does not reach a CRM or a real customer database. Directory emails end in `.example`. Directory phones use 555-01xx.

**What evidence remains?**
Each step appends one line to `runs/flight_recorder.jsonl`. Apply filters, list changes, saved searches, and exports also append a plain sentence there. A mailbox draft or send adds a line with the destination, account, recipient, provider message id, approver, and result. The body and the tokens are not in that line. A run also keeps its tailor result, draft, rendered message, verification, evaluation, and status under `runs/<prospect-id>-<UTC timestamp>/`. A confirmed mailbox action adds `mail.json` there. `outbox/` holds the approved copy. Named lists, saved searches, and CSV exports stay under `runs/`. The synthetic database and tests stay in the repo. On the shared copy, searches and drafts reset when the app restarts.

**Kill switch:** set `LEADGEN_KILL_SWITCH=1` in `.env`, or create a file named `KILL_SWITCH` in the repo root. The pipeline refuses to run. Only the value `1` turns the env switch on. If `LEADGEN_KILL_SWITCH` is already set in the process environment, the value in `.env` does not replace it.

The compliance checks are rules in this tool. They are not legal advice.
