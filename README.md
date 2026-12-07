# CollabDocs — Collaborative Document Platform API

An API-only backend for **CollabDocs**, a collaborative document platform (similar to Notion or Google Docs) built with **Django**, **Django REST Framework (DRF)**, and **PostgreSQL**. Users can create workspaces, invite collaborators with role-based permissions, write and auto-version documents, leave threaded comments, manage tags, and track system activity through automated audit logs.

---

## Features

* **Workspace & Role Management:** Create workspaces with automatic admin assignment for the creator and unique membership constraints per user (`UniqueConstraint` on `workspace` and `user`).
* **Transactional Document Versioning:** Every document creation or update automatically generates a sequential `DocumentVersion` (`versions.count() + 1`) inside a single `transaction.atomic()` block.
* **Threaded Comments:** Supports top-level comments and nested replies via a self-referential foreign key.
* **Tagging & Query Optimization:** Many-to-many tagging system paired with `select_related`, `Q` object OR-filtering, lookup filters (`__gte`, `__lte`, `__in`, `__icontains`), `values_list()`, and `annotate()`/`aggregate()` analytics endpoints.
* **Automated Audit Logging:** A `post_save` Django signal on `Document` records creation and update actions into `AuditLog` within the same atomic transaction.
* **Custom Request Logging Middleware:** Logs HTTP method, endpoint path, response status code, and execution time (in ms) for every incoming request.

---

## Tech Stack

* **Backend:** Python 3.x, Django, Django REST Framework
* **Database:** PostgreSQL
* **Environment Management:** `python-dotenv` / `django-environ`
* **API Testing:** Postman

---

## Prerequisites

* Python 3.10+
* PostgreSQL 14+
* `pip` and `venv`

---

## Setup & Installation

### 1. Clone the Repository
```bash
git clone <your-repository-url>
cd collabdocs
2. Create and Activate a Virtual Environment
Windows (PowerShell / CMD):

Bash
python -m venv venv
venv\Scripts\activate
macOS / Linux:

Bash
python3 -m venv venv
source venv/bin/activate
3. Install Dependencies
Bash
pip install -r requirements.txt
4. Configure Environment Variables
Copy the example environment file and update it with your local PostgreSQL credentials:

Bash
cp .env.example .env
Ensure your .env file includes:

Code snippet
SECRET_KEY=your-django-secret-key
DEBUG=True
DB_NAME=collabdocs_db
DB_USER=postgres
DB_PASSWORD=your_db_password
DB_HOST=localhost
DB_PORT=5432
5. Create the PostgreSQL Database
Log into PostgreSQL and create the database matching your DB_NAME:

SQL
CREATE DATABASE collabdocs_db;
Database Migrations
Apply all database migrations from scratch:

Bash
python manage.py makemigrations
python manage.py migrate
(Optional) Create a superuser for Django Admin access:

Bash
python manage.py createsuperuser
Running the Server
Start the Django development server:

Bash
python manage.py runserver
The API will be available at http://127.0.0.1:8000/. Every request will print method, path, status code, and latency (ms) in your terminal via the custom request logging middleware.

API Endpoints Overview
The project includes 17 endpoints organized across 6 resource groups:

Users: User creation, retrieval, and profile management

Workspaces: Workspace CRUD, member invitations (returns 409 Conflict on duplicate members), and workspace statistics (@action)

Documents: Document CRUD, version history retrieval (@action), document summary/analytics (@action), and multi-criteria filtering (Q objects + field lookups)

Comments: Top-level comments and nested threaded replies

Tags: Tag creation and document-tag assignments

Audit Logs: Read-only tracking of document created and updated events

Postman Collection
A complete Postman collection (*.json) covering all 17 endpoints—organized into folders (Users, Workspaces, Documents, Comments, Tags, Audit Logs) with sample POST and PUT request bodies—is committed to the root of this repository.

Open Postman and click Import.

Select the .json collection file from the repository root.

Set your base URL variable (e.g., http://127.0.0.1:8000) and run the requests.

Demo Video
Walkthrough & Demo (Loom / Google Drive): [Insert Demo Video Link Here]

The demo covers:

Complete atomic transaction execution and rollback on failure.

Custom middleware request/response logs in the console.

Aggregation endpoint (stats / summary) output.

Automated AuditLog creation triggered by post_save signal upon document update.


---

Replace the repository URL placeholder and paste your Loom/Google Drive link under **Demo Video** once recorded. Let me know if you also want `.env.example` generated to match your `settings.py` variable names!

