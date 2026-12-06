# Local setup
From the repository root run `docker compose up --build -d`.
Check `docker compose ps`, `curl http://localhost:8000/health`, and `curl http://localhost:8000/ready`.
Run `docker compose exec api python -m pytest -q` (requires running database).
Stop with `docker compose down` (preserves database volume).
Swagger UI: http://localhost:8000/docs.
The local API binds to loopback; the database has no published port.
