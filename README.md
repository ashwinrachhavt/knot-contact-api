# Knot Contact API - Testing Documentation
![Frontend Screenshot](assets/frontend1.png)
![Backend Screenshot](assets/frontend2.png)




## Overview

This document describes the complete testing setup for the Knot Contact API application, including Docker configuration, test suites, CI/CD pipeline, and validation procedures.

## Project Structure

```
knot-contact-api/
├── backend/                    # Django backend
│   ├── core/                   # Core application
│   │   ├── models.py          # Contact & ContactVersion models
│   │   ├── views.py           # API endpoints
│   │   ├── consumers.py       # WebSocket consumers
│   │   └── tests/             # Test suite
│   │       ├── test_contacts_api.py
│   │       ├── test_api_integration.py
│   │       └── test_websocket.py
│   ├── backend/               # Django settings
│   ├── requirements.txt       # Python dependencies
│   ├── pytest.ini            # Pytest configuration
│   └── Dockerfile            # Backend Docker image
├── frontend/                  # Next.js frontend
│   └── Dockerfile            # Frontend Docker image
├── docker-compose.yml        # Service orchestration
├── .github/workflows/ci.yml  # CI/CD pipeline
└── test_validation.sh        # Comprehensive validation script
```

## Features Implemented

### Backend (Django + DRF + Channels)
- ✅ CRUD operations for contacts
- ✅ Email uniqueness validation
- ✅ All fields mandatory validation
- ✅ Contact history tracking
- ✅ 20-second intentional delay on contact creation
- ✅ External update endpoint
- ✅ Real-time WebSocket updates
- ✅ CORS configuration
- ✅ Redis for WebSocket channel layer

### Frontend (Next.js)
- ✅ Dockerfile with multi-stage build
- ✅ Production-ready configuration

### Testing
- ✅ 20 comprehensive pytest tests
- ✅ Unit tests for API endpoints
- ✅ Integration tests
- ✅ WebSocket tests
- ✅ Validation tests
- ✅ History tracking tests

## Second Brain (LLM Wiki) & Newsletter Inbox

The `brain` Django app adds a Hermes-style second brain on top of the existing patterns (DRF
ViewSets, immutable version history, Channels broadcasts, React Query + WebSocket invalidation):

- **Ingest** (`POST /api/brain/ingest/`) — stores the raw text once as `raw/<slug>.md` (sources are
  read-only), returns the three main points, searches the index before creating pages, records
  claims that each name their raw source, creates reciprocal `[[wikilinks]]`, writes a log entry
  and broadcasts `brain.ingested`.
- **Ask** (`POST /api/brain/ask/`) — searches claims/pages and answers only with cited claims;
  reports a gap (and which topic to ingest) when the wiki cannot answer.
- **Lint** (`POST /api/brain/lint/`) — read-only findings for broken links, orphan pages,
  underlinked pages, one-way links, contested claims, stale pages and tags outside the schema.
- **Vault** (`GET /api/brain/pages/`, `PATCH /api/brain/pages/{id}/`,
  `GET /api/brain/pages/{id}/history/`, `GET /api/brain/graph/`, `GET /api/brain/index/`) — wiki
  pages by folder (entities / concepts / comparisons) with revisions, backlinks and graph data.
- **Obsidian export** (`GET /api/brain/export/`) — zip of plain markdown with YAML properties and
  `[[wikilinks]]`.
- **Source reader** — citations in Ask, Lint (contested claims include their citations) and each
  page claim open the raw source panel with its title, URL, capture date and the cited sentence
  highlighted, plus a one-tap backlink to the claim's page.
- **Newsletter inbox** (`/api/brain/newsletters/`) — capture newsletters from Gmail through
  Composio (`POST /api/brain/newsletters/fetch/`, REST v3.1 `tools/execute/GMAIL_FETCH_EMAILS`),
  then record each good issue into the wiki (`POST /api/brain/newsletters/{id}/record/`) or dismiss
  it. Issues can also be pasted in manually with `record: true`.
- **Curation rules** (`/api/brain/newsletter-rules/`) — per-sender and keyword rules with a
  `record` or `dismiss` action, applied automatically to newsletter candidates right after a
  Composio fetch (sender rules take precedence over keyword rules; the oldest match wins).
- **Scheduled daily sync** — `python manage.py sync_newsletters` (also run once a day by the
  `scheduler` service in `docker-compose.yml`) and the authenticated
  `POST /api/brain/newsletters/sync/` endpoint (send `X-Sync-Token` or `Authorization: Bearer`
  matching `NEWSLETTER_SYNC_TOKEN`) fetch newsletters, apply the rules, record matching issues,
  and write a dated digest page (`concepts/newsletter-digest-YYYY-MM-DD.md`) linking each newly
  recorded `raw/` newsletter with its key points. `GET /api/brain/newsletters/sync/` returns the
  last run time and digest link shown at the top of the Newsletter inbox panel.
- **Realtime** — `ws://<backend>/ws/brain/` broadcasts `brain.*` events to invalidate the UI.

### Composio setup

1. Create a Composio project API key at <https://platform.composio.dev>.
2. Put `COMPOSIO_API_KEY` (and optionally `COMPOSIO_USER_ID`) in the backend environment — see
   `.env.example`; `docker-compose.yml` passes both through.
3. Connect the Gmail account in Composio's Connected Accounts.
4. Use the **Newsletter inbox** tab (or `POST /api/brain/newsletters/fetch/`) to pull newsletters
   and record the good ones. Without a key the endpoint returns 503 with setup instructions and the
   manual paste form still works.

### Brain tests

```bash
cd backend
pytest brain/tests -v
```

### Linting and pre-commit

Ruff is configured in `pyproject.toml` (rules `E4`, `E7`, `E9`, `F`; migrations excluded).
CI runs `ruff check .` in the `lint-backend` job before the backend tests.

```bash
pip install ruff pre-commit
pre-commit install          # run the hooks on every commit
pre-commit run --all-files  # run them once across the repo now
ruff check .                # lint only
```

The pre-commit config runs Ruff (with `--fix`), Ruff format, and basic hygiene hooks
(trailing whitespace, end-of-file fixer, YAML/JSON checks, merge-conflict and large-file checks).

## Docker Setup

### Services

1. **Backend** (Django + Daphne)
   - Port: 8000
   - Automatic migrations on startup
   - Health checks configured
   - Volume mounted for development

2. **Frontend** (Next.js)
   - Port: 3000
   - Production build
   - Environment variables configured

3. **Redis**
   - Port: 6379
   - Used for WebSocket channel layer
   - Health checks configured

### Commands

```bash
# Build all services
docker-compose build

# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f

# Stop and remove volumes
docker-compose down -v
```

## Running Tests

### 1. Using Docker (Recommended)

```bash
# Run all tests except slow ones
docker-compose exec backend pytest -v -m "not slow"

# Run only unit tests
docker-compose exec backend pytest -v -m "unit"

# Run specific test file
docker-compose exec backend pytest -v core/tests/test_api_integration.py

# Run with coverage
docker-compose exec backend pytest --cov=core --cov-report=term -m "not slow"
```

### 2. Comprehensive Validation Script

```bash
# Make the script executable (first time only)
chmod +x test_validation.sh

# Run the validation script
./test_validation.sh
```

This script validates:
- Service health (Backend, Redis)
- Database migrations
- Complete CRUD operations
- Contact history tracking
- External updates
- Input validation
- Full pytest suite

## Test Suite Details

### Unit Tests (12 tests)
Located in `backend/core/tests/test_api_integration.py`:

**CRUD Operations:**
- `test_list_contacts` - List all contacts
- `test_create_contact` - Create new contact (mocks 20s delay)
- `test_retrieve_contact` - Get single contact
- `test_update_contact` - Update contact
- `test_partial_update_contact` - Partial update (PATCH)
- `test_delete_contact` - Delete contact

**Validation:**
- `test_email_uniqueness` - Duplicate email rejection
- `test_required_fields` - All fields mandatory
- `test_invalid_email_format` - Email format validation

**History Tracking:**
- `test_contact_history` - Version history retrieval

**External Updates:**
- `test_external_update` - External update endpoint
- `test_external_update_nonexistent_contact` - 404 handling

### Integration Tests (1 test - marked as slow)
- `test_contact_creation_delay` - Validates actual 20-second delay

### WebSocket Tests (5 tests)
Located in `backend/core/tests/test_websocket.py`:
- `test_websocket_connect` - WebSocket connection
- `test_websocket_receives_contact_created_event` - Create event broadcast
- `test_websocket_receives_contact_updated_event` - Update event broadcast
- `test_websocket_receives_contact_deleted_event` - Delete event broadcast
- `test_websocket_multiple_connections` - Multi-client broadcasting

### Existing Tests (2 tests)
Located in `backend/core/tests/test_contacts_api.py`:
- Basic contact creation with version
- Email uniqueness validation

## API Testing with curl

### List Contacts
```bash
curl -s http://localhost:8000/api/contacts/ | python3 -m json.tool
```

### Create Contact (20-second delay)
```bash
curl -X POST http://localhost:8000/api/contacts/ \
  -H 'Content-Type: application/json' \
  -d '{
    "first_name": "John",
    "last_name": "Doe",
    "email": "john@example.com",
    "phone": "+1-555-0001"
  }' | python3 -m json.tool
```

### Update Contact
```bash
curl -X PUT http://localhost:8000/api/contacts/1/ \
  -H 'Content-Type: application/json' \
  -d '{
    "first_name": "John",
    "last_name": "Smith",
    "email": "john@example.com",
    "phone": "+1-555-0002"
  }' | python3 -m json.tool
```

### Get Contact History
```bash
curl -s http://localhost:8000/api/contacts/1/history/ | python3 -m json.tool
```

### External Update
```bash
curl -X POST http://localhost:8000/api/external-update/ \
  -H 'Content-Type: application/json' \
  -d '{
    "id": 1,
    "first_name": "John",
    "last_name": "External",
    "email": "john@example.com",
    "phone": "+1-555-0003"
  }' | python3 -m json.tool
```

### Delete Contact
```bash
curl -X DELETE http://localhost:8000/api/contacts/1/
```

## CI/CD Pipeline

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs on push and pull requests:

### Jobs

1. **test-backend**: Runs pytest tests in isolated environment
   - Sets up Python 3.12
   - Installs dependencies with caching
   - Runs migrations
   - Executes unit and integration tests

2. **test-integration**: Tests Docker deployment
   - Builds Docker images
   - Starts all services
   - Validates API endpoints
   - Ensures services communicate correctly

### Triggering CI

```bash
# Push to trigger CI
git add .
git commit -m "Your changes"
git push origin feature-contacts
```

## Troubleshooting

### Services won't start
```bash
# Check logs
docker-compose logs backend

# Rebuild from scratch
docker-compose down -v
docker-compose build --no-cache
docker-compose up -d
```

### Tests failing
```bash
# Check backend logs
docker-compose logs backend

# Run tests with more verbose output
docker-compose exec backend pytest -vv --tb=long

# Check if migrations are applied
docker-compose exec backend python manage.py showmigrations
```

### Port conflicts
```bash
# If ports 3000, 6379, or 8000 are in use
# Modify docker-compose.yml ports section
ports:
  - "8001:8000"  # Use different host port
```

## Performance Notes

- Contact creation intentionally takes 20 seconds (as per specification)
- In tests, `time.sleep` is mocked for speed
- Redis provides fast WebSocket message distribution
- SQLite used for development (consider PostgreSQL for production)

## Next Steps for Production

1. Replace SQLite with PostgreSQL
2. Add environment variable management
3. Set up proper secrets management
4. Configure production CORS settings
5. Add rate limiting
6. Set up monitoring and logging
7. Add authentication/authorization
8. Configure SSL/TLS certificates

## Contact

For questions or issues, please refer to the project repository.

## Knot Contact API

### Frontend and Backend Screenshots

#### 🖥️ Frontend
![Frontend Screenshot](assets/frontend.png)

#### ⚙️ Backend
![Backend Screenshot](assets/backend.png)
