# EventHub

EventHub is a Django REST Framework API for browsing events and managing seat reservations. Reservation and cancellation operations update seat inventory inside database transactions to prevent concurrent requests from overselling an event.

## Requirements

- Python 3.10+
- pip
- Docker and Docker Compose (recommended for PostgreSQL)

## Run with PostgreSQL and Docker

```bash
docker compose up --build
```

Compose starts a separate PostgreSQL 18 database for EventHub, waits for its health check, runs Django migrations, and starts the API. EventHub's database is available on host port `5433`, leaving port `5432` free for other projects. Open `http://127.0.0.1:8000/api/`; Django's browsable API is enabled. PostgreSQL data is persisted in the `eventhub_pgdata` volume mounted at `/var/lib/postgresql`. Use `docker compose down` to stop the services without deleting the data. The committed `.env.example` credentials are for local development only; change them before using this setup outside a trusted local machine.

No `.env` file is needed to run locally. To override the development settings, copy `.env.example` to `.env` and edit the values. If host port `5433` is already in use, change the host side of the database port mapping in `docker-compose.yml`.

## Run locally without Docker

For quick development, Django defaults to SQLite if `DB_ENGINE` is unset:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

To run Django locally against PostgreSQL instead, start EventHub's `db` service with `docker compose up -d db`, set `DB_ENGINE=postgres`, and set the `POSTGRES_*` environment variables from `.env.example`. Use `POSTGRES_HOST=localhost` and `POSTGRES_PORT=5433` for this local process.

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/events/` | List events; optionally filter with `?status=upcoming` and/or `?venue=hall`. |
| POST | `/api/events/` | Create an event. |
| GET | `/api/events/{id}/` | Retrieve an event and its confirmed reservation count. |
| PUT/PATCH | `/api/events/{id}/` | Update an event. |
| DELETE | `/api/events/{id}/` | Delete an event and its reservations. |
| GET | `/api/reservations/` | List reservations; optionally filter with `?event_id={id}`. |
| POST | `/api/reservations/` | Reserve seats for an upcoming or ongoing event. |
| GET | `/api/reservations/{id}/` | Retrieve a reservation. |
| PUT/PATCH | `/api/reservations/{id}/` | Update reservation details. Reservation status is read-only here. |
| DELETE | `/api/reservations/{id}/` | Delete a reservation. Use cancel to restore its seats first. |
| POST | `/api/reservations/{id}/cancel/` | Cancel a confirmed reservation and return its seats to inventory. |

### Example: create an event

```json
{
  "title": "PyCon India 2025",
  "venue": "NIMHANS Convention Centre, Bangalore",
  "date": "2025-09-20",
  "total_seats": 500,
  "available_seats": 500,
  "status": "upcoming"
}
```

### Example: reserve seats

```json
{
  "event": 1,
  "attendee_name": "Priya Sharma",
  "attendee_email": "priya@example.com",
  "seats_reserved": 2
}
```

A successful reservation returns `201 Created`. If there are not enough seats, the API returns `400 Bad Request` with the available seat count. Cancellation is performed by sending a body-less `POST` to `/api/reservations/{id}/cancel/`.

## Design decision

Seat inventory changes use a conditional database update inside `transaction.atomic()`. The update only succeeds when enough seats remain and the event is still reservable, so simultaneous requests cannot both claim the same final seats. Cancellation similarly changes the reservation status only once before restoring inventory.

## Tests

```bash
python manage.py test
```

## Thunder Client in Cursor

In Cursor, import [`postman/EventHub.postman_collection.json`](postman/EventHub.postman_collection.json) into Thunder Client using its Postman collection import. Set `baseUrl` to `http://127.0.0.1:8000/api`. Run **Create event** first and copy the returned `id` into the `event` field in both reservation request bodies and the `event_id` filter request. Run **Successful reservation**, note its returned reservation `id`, then run **Overbooking failure**. Before running **Cancel reservation**, replace `{{reservationId}}` in its URL with the reservation ID from the successful response. This works even when the database already contains records.

Capture the Thunder Client response panes for the successful reservation (`201 Created`), overbooking failure (`400 Bad Request`), and cancellation (`200 OK`). Save them in `docs/screenshots/` (create the folder if needed), then add them to this README with Markdown image links before submitting.


## API screenshots

![Successful reservation — 201 Created](docs/screenshots/reservation-created.png)

![Overbooking rejected — 400 Bad Request](docs/screenshots/overbooking-failure.png)

![Reservation cancelled — 200 OK](docs/screenshots/reservation-cancelled.png)