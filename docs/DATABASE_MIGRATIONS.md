# Initial database migration setup

The migrations directory is intentionally not pre-populated. Once dependencies are installed and DATABASE_URL is configured, initialize Flask-Migrate once:

```bash
flask --app wsgi:app db init
flask --app wsgi:app db migrate -m "create users and auth tokens"
flask --app wsgi:app db upgrade
```

The first command creates the Alembic environment in `migrations/`; the second generates the initial revision from the SQLAlchemy models; the third applies it to the configured database. Commit the generated `migrations/` files. For later model changes, run `db migrate` and `db upgrade` without repeating `db init`.

Never edit a migration that has already been applied to a shared database. Create a new revision instead.
