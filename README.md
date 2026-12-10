# Tiger-Class-Drive : Team 4
# Members
- Project Manager: Achilles Caceres (PapaEmeritusCoder)
- Communications Lead: Connor Brito (LostCalm2)
- Git Master:   Nihal Mohapatro (Blaze34536)
- Design Lead: William Bradford (wiIIyt)
- Quality Assurance Tester: Ahnaf Chowdhury (ahnaf224)

# About Our Software
Tiger-Class-Drive is a smart scheduling tool that brings several scheduling and academic history tools together so students have the best scheduling experience. It is built on the Python library FastAPI and serves its pages with Jinja. Tiger-Class-Drive currently helps you keep track of your degree progress, lets you add your past academic history from Workday, helps you compare schedules with friends, and keeps all your schedules on one page.

## Platforms Tested on
- Linux
- Windows

# Important Links
- [Kanban Board](https://github.com/orgs/CSC-3380-Fall-2026/projects/6/views/1)
- [Designs](https://www.figma.com/proto/OGJkOTlSs3gKRG8gxCXiUi/Tiger-Class-Drive?node-id=2-7&t=Zzvs7lXQcMQjwnWF-1&scaling=scale-down&content-scaling=fixed&page-id=0%3A1&starting-point-node-id=2%3A7&show-proto-sidebar=1)
- [Styles Guide](https://docs.google.com/document/d/1lb0NsES7KNL0gcBS0lKdo6mIHRc-wTw1EYfAR7Z1_LI/edit?usp=sharing) (the short version is in `STYLE-GUIDE.md`)
- [Website](https://team-4-delta.vercel.app/) (Workday integration doesn't work on the website, only when run locally)

# How to Run Dev and Test Environment

## Dependencies
- Python 3.12
- Node.js 20 or newer with npm (only needed to rebuild the page scripts or the styles)
- A Supabase project (database and sign-in)

Python packages are pinned in `requirements.txt`. The main ones:

| Package | Version | Used for |
|---|---|---|
| fastapi | 0.141.1 | web framework |
| uvicorn | 0.53.0 | web server |
| Jinja2 | 3.1.6 | page templates |
| supabase | 2.33.0 | database and sign-in |
| pydantic | 2.13.5 | data models |
| pypdf | 7.1.1 | reading transcript PDFs |
| python-dotenv | 1.2.3 | reading the `.env` file |
| python-lucide | 0.5.12 | icons |
| pytest | 9.2.0 | tests |

Extra lists, only needed for some work:

| File | Package | Version | Used for |
|---|---|---|---|
| `requirements-dev.txt` | beautifulsoup4 | 4.15.0 | tests and the catalog scraper |
| `requirements-local.txt` | playwright | 1.65.2 | Workday sync (local only) |
| `package.json` | typescript | 7.0.2 | page scripts |
| `app/tailwindcss/package.json` | tailwindcss, @tailwindcss/cli | ^4.3.3 | styles |

### Downloading Dependencies
- Python 3.12: https://www.python.org/downloads/
- Node.js: https://nodejs.org/
- Supabase (free plan is enough): https://supabase.com/
- Everything else is installed with `pip` and `npm` by the commands below. No IDE extensions are required.

## Commands
Set up once, from the project's root folder:
```sh
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux:   source .venv/bin/activate
pip install -r requirements.txt
npm install
npm run build
```

Settings: copy `.env.example` to `.env` (in the root folder or in `app/`) and fill in your Supabase project's values. NEVER commit `.env`.
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-publishable-key
```

Database: open the Supabase SQL editor and run `database/tiger_setup.sql` once. It is safe to run again after pulling changes. (disregard if you have our supabase url)

Run the site:
```sh
fastapi run
```

ONLY if command above doesn't run for any reason:
```sh
cd app
fastapi run tiger_app.py
```

Then open http://localhost:8000.

Workday sync (local only, off on Vercel, LSU Workday pages only):
```sh
pip install -r requirements-local.txt
playwright install chromium
```


## Running the QA Tests

This project uses pytest for automated testing. The tests use an in-memory stand-in for Supabase, so they need no `.env` file and no network.

After setting up the virtual environment and installing the dependencies (plus `pip install -r requirements-dev.txt`, which the tests need), run the entire test suite from the project's root folder with:

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

The command displays the results of each test, including passes and failures. All tests should pass.

Shared test fixtures are defined in `tests/conftest.py`:
- `test_catalog`: sample course data
- `test_supabase_users`: fake users for testing
- `test_client`: FastAPI test client

Note: Some tests may fail until existing application bugs are fixed.
