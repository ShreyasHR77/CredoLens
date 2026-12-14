# Database migrations

The repository includes an Alembic environment and an initial revision that creates the `users` and `auth_tokens` tables.

After installing dependencies and configuring `DATABASE_URL`, apply the initial schema:

```bash
flask --app wsgi:app db upgrade
```

For future model changes, create and apply a new revision:

```bash
flask --app wsgi:app db migrate -m "describe the schema change"
flask --app wsgi:app db upgrade
```

Review every generated migration before applying it. Commit migration revisions with the corresponding model changes. Never edit a migration that has already been applied to a shared database; create a new revision instead.
