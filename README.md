# GarageDesk – Job Card Management for a Small Car Workshop

GarageDesk is a web application for a small car workshop in Bahrain. It replaces paper job cards with a simple system that tracks customers and their vehicles, records the work done on each vehicle, and produces a VAT invoice when a job is closed.

**Stack:** Python 3.10 · Django 3.1 (server side, Django template language) · MongoDB (database) · Djongo (Django-to-MongoDB connector) · Bootstrap 5 + HTML + CSS (front end).

## Functionalities

1. **Customer & vehicle management** – add, edit and delete customers (with an embedded address); add one or more vehicles per customer; search a vehicle by plate number; vehicle page with the full service history.
2. **Job card management** – open a job card for a vehicle (automatic number such as JC-2026-0001), record the reported problem, assign a mechanic, add/remove parts and labour lines, and move the job through the workflow Open → In Progress → Waiting for Parts → Completed (or Cancelled). Parts and labour are locked once a job is Completed or Cancelled.
3. **Invoicing & job closure** – closing a Completed job generates an embedded invoice (subtotal, 10% VAT, total, paid flag, issue date); invoices can be marked paid/unpaid and printed. The dashboard shows job counts per status, recent jobs, jobs ready to close and unpaid invoices.

## 1. Install MongoDB

GarageDesk needs a MongoDB server on `mongodb://localhost:27017` (tested with MongoDB Community Server 9.0).

**Windows**

1. Download *MongoDB Community Server* (MSI) from https://www.mongodb.com/try/download/community and run the installer.
2. Choose *Complete* and keep *Install MongoDB as a Service* ticked, so MongoDB starts automatically.
3. Optionally install *mongosh* (MongoDB Shell) from https://www.mongodb.com/try/download/shell – it is needed for the scripts in `mongo_scripts/`.
4. Check that the server is running:

```
mongosh --eval "db.version()"
```

**macOS (Homebrew)**

```
brew tap mongodb/brew
brew install mongodb-community mongosh
brew services start mongodb-community
mongosh --eval "db.version()"
```

**Linux (Ubuntu/Debian)**

Follow the official guide for your distribution at https://www.mongodb.com/docs/manual/administration/install-on-linux/ then:

```
sudo systemctl start mongod
sudo systemctl enable mongod
mongosh --eval "db.version()"
```

## 2. Get the code

```
git clone <your-github-repository-url> garagedesk
cd garagedesk
```

(or unzip the submitted project and open a terminal in the folder that contains `manage.py`).

## 3. Create the virtual environment and install the requirements

Python **3.10** is required (Djongo 1.3.6 does not support newer Python versions well).

**Windows (PowerShell)**

```
py -3.10 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks the activation script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.\venv\Scripts\activate.bat` from Command Prompt.

**macOS / Linux**

```
python3.10 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. (Optional) Configure the database connection

The settings read the connection string from the `MONGO_URI` environment variable. If it is not set, `mongodb://localhost:27017` is used, and the database is called `garagedesk_db`. See `.env.example` for all optional variables.

**Windows (PowerShell)**

```
$env:MONGO_URI = "mongodb://localhost:27017"
```

**macOS / Linux**

```
export MONGO_URI="mongodb://localhost:27017"
```

## 5. Run the migrations

Migrations create the MongoDB collections and indexes through Djongo.

```
python manage.py migrate
```

Messages such as *"This version of djongo does not support … fully"* are normal Djongo warnings and can be ignored.

## 6. Create a superuser (for the Django admin)

```
python manage.py createsuperuser
```

Enter a username, email (optional) and password when prompted.

## 7. Load the demo data

```
python manage.py seed_data
```

This deletes existing customers, vehicles and job cards and inserts realistic Bahrain data: 15 customers, 25 vehicles and 60 job cards across all statuses, with parts, labour and invoices. User accounts are kept.

## 8. Run the server

```
python manage.py runserver
```

Open http://127.0.0.1:8000/ for the application and http://127.0.0.1:8000/admin/ for the Django admin. Stop the server with Ctrl+C.

Bootstrap 5 and Bootstrap Icons are served from `static/vendor/`, so the application also works offline.

## 9. MongoDB scripts (report, Task 2)

Run these from the project folder with the MongoDB Shell:

```
mongosh garagedesk_db mongo_scripts/crud_demo.js
mongosh garagedesk_db mongo_scripts/explain_demo.js
```

- `crud_demo.js` – insertOne, insertMany, find (equality, projection, embedded fields, arrays), updateOne, updateMany, replaceOne, deleteOne and deleteMany on the real collections. It removes its own demo documents at the end.
- `explain_demo.js` – `explain("executionStats")` for two application queries, before and after creating the supporting index (plate number search, and "In Progress" jobs sorted by date).
- `mongo_scripts/output/` – the saved output of both scripts.

## Migration commands used

```
python manage.py migrate                      # built-in apps (admin, auth, contenttypes, sessions)
python manage.py makemigrations workshop      # creates workshop/migrations/0001_initial.py
python manage.py migrate workshop             # creates workshop_customer, workshop_vehicle, workshop_jobcard
python manage.py showmigrations               # check that every migration is applied
```

## Project structure

| Path | Purpose |
|---|---|
| `manage.py` | Django command-line entry point |
| `garagedesk/settings.py` | Project settings: Djongo database, MONGO_URI, static files, VAT_RATE |
| `garagedesk/urls.py` | Root URLs (admin + workshop app) |
| `workshop/models.py` | Models: Customer, Vehicle, JobCard and the embedded Address, PartLine, LabourLine, Invoice |
| `workshop/forms.py` | ModelForms and forms with validation |
| `workshop/views.py` | Views for the three functionalities and the dashboard |
| `workshop/urls.py` | Application URLs |
| `workshop/admin.py` | Django admin configuration |
| `workshop/management/commands/seed_data.py` | Demo-data command |
| `templates/base.html` | Shared layout (navbar, breadcrumbs, alerts, delete modal) |
| `workshop/templates/workshop/` | Page templates |
| `static/` | Local Bootstrap, Bootstrap Icons and custom CSS (including print styles) |
| `mongo_scripts/` | mongosh scripts for CRUD and explain() |

## Data model (MongoDB database `garagedesk_db`)

| Collection | Main fields | Relationship |
|---|---|---|
| `workshop_customer` | full_name, phone, email, address {area, block, road}, created_at | address is an **embedded** document (one-to-one) |
| `workshop_vehicle` | customer_id, plate_number (unique), make, model, year, mileage | **references** a customer (one customer → many vehicles) |
| `workshop_jobcard` | job_number, vehicle_id, mechanic, reported_problem, status, opened_at, closed_at, parts [ ], labour [ ], invoice { } | **references** a vehicle (one vehicle → many job cards); parts and labour are **embedded arrays** (one-to-many); invoice is an **embedded** document (one-to-one, null until closed) |

## Troubleshooting

- **ServerSelectionTimeoutError** – MongoDB is not running. Start the service (Windows: *Services → MongoDB Server*; macOS: `brew services start mongodb-community`; Linux: `sudo systemctl start mongod`).
- **`py -3.10` not found** – install Python 3.10 from https://www.python.org/downloads/ and tick *Add python.exe to PATH*.
- **Port 8000 already in use** – run `python manage.py runserver 8080` and open http://127.0.0.1:8080/.
