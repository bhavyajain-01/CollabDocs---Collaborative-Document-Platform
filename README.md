# CollabDocs — Collaborative Document Management API

Django REST Framework backend for workspaces, collaborative documents, versions, threaded comments, tags and audit logs. The API is intended to be exercised with Postman; there is no frontend.

## Implemented features
- UUID-based profile, workspace, membership, document, version, comment, tag and audit-log models.
- Workspace member roles: `admin`, `editor`, `viewer`.
- Email-based registration linked to Django's authentication account.
- Basic authentication for protected API calls.
- Workspace creation adds its owner as an admin in the same transaction.
- Document create/update generates a version in a transaction.
- `post_save` signal creates document audit entries.
- Threaded comments, document tags, search/filtering, statistics and request logging middleware.

> Important: this repository is a development submission starter. Before production deployment, complete and independently verify workspace-level authorization on every endpoint, configure a production database and secret, and run the full test suite.

## Requirements
- Python 3.10+ (use the version supported by your course environment)
- pip

## Windows setup (PowerShell)
```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\venv\Scripts\python.exe manage.py makemigrations collabdocs
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

If the repository already contains migration files, run `migrate` rather than creating duplicate migrations. The supplied project uses SQLite by default so it can be run locally without PostgreSQL. To use PostgreSQL, set `DB_ENGINE=postgres` and complete the DB variables in `.env`. Never commit `.env`, real credentials, or a populated local database.

## API base URL
`http://127.0.0.1:8000/api/`

## Authentication flow
1. `POST /api/auth/register/` with `first_name`, `last_name`, `email`, `phone`, `password`.
2. `POST /api/auth/login/` with email and password to validate credentials.
3. For protected requests, select **Basic Auth** in Postman. Username is the registered email; password is the password used at registration.
4. `GET /api/auth/me/` returns the authenticated account's CollabDocs profile.

## Main endpoints
- Users: `/api/users/`
- Workspaces: `/api/workspaces/`, `/api/workspaces/{id}/members/`, `/api/workspaces/{id}/summary/`
- Documents: `/api/documents/`, `/api/documents/{id}/versions/`, `/api/documents/{id}/stats/`, `/api/documents/{id}/tags/`
- Comments: `/api/comments/`
- Tags: `/api/tags/`
- Audit logs: `/api/audit-logs/`
- Auth: `/api/auth/register/`, `/api/auth/login/`, `/api/auth/me/`

## Example requests
Registration:
```json
{
  "first_name": "Asha",
  "last_name": "Kumar",
  "email": "asha@example.com",
  "phone": "+919876543210",
  "password": "ChangeThis123!"
}
```
Workspace creation (authenticated):
```json
{ "name": "Engineering", "owner": "<profile-uuid>" }
```
Document creation (authenticated):
```json
{
  "title": "Project Notes",
  "content": "Initial content",
  "workspace": "<workspace-uuid>",
  "created_by": "<profile-uuid>",
  "status": "draft"
}
```

## Tests and migration checks
```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe manage.py showmigrations
```

The Postman collection in the repository root provides starter requests. Update the UUID variables after creating your own records. Confirm each request against your local database before submission.

## Workspace authorization

The API now applies workspace-role checks to workspace, document, comment and tag object access:
- **Viewer**: read access only.
- **Editor**: read and content-write access (documents/comments/tags associated with accessible workspaces).
- **Admin**: editor access plus workspace membership management and workspace settings.
- Django staff/superuser accounts bypass workspace role checks for administration.

Non-staff API accounts must be registered through `/api/auth/register/` so their Django login is linked to a CollabDocs profile. Use the registered email as the HTTP Basic Auth username.

## Important verification note

The source was syntax-compiled and the Postman JSON was parsed successfully during packaging. The automated Django test suite could not be executed in this packaging environment because the Python dependencies could not be downloaded. Run `python manage.py check` and `python manage.py test` locally before treating this as a verified release. Review and run the 17 Postman requests with your own environment variables. Do not deploy with `DEBUG=True` or the example secret key.
