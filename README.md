The project is a campus marketplace where SLU students can buy and sell items such as textbooks,
electronics, and furniture. Sellers can create listings, and buyers can search for items and get
personalized recommendations. The two main course topics covered are server-
side Web APIs with databases (FastAPI, MySQL, JWT) and keeping inventory correct when two buyers
try to reserve the same item at the same time.

AI listing descriptions use optional `OPENAI_API_KEY` and `OPENAI_MODEL` settings passed to the backend.
If the key is missing or the provider rejects a request, the endpoint returns a template description
and logs that the model was skipped or unavailable. Keep the key in the ignored root `.env` file.

## API examples and checks

Use [docs/campus-marketplace-api.http](docs/campus-marketplace-api.http) with the VS Code REST Client
extension to execute example requests against the local API. Update its sample credentials, tokens,
and listing IDs to match your local database.

Run backend unit tests inside the Compose container:

```sh
docker compose exec backend python -m unittest discover -s /app/tests -v
```

Run frontend checks from `frontend/`:

```sh
npm run lint
npm run build
```

The seeded performance and API integration evaluations are documented in [eval/README.md](eval/README.md).

GitHub Actions runs the backend unit tests on pushes and pull requests to `main` or `master`.
Local backend tests and API/performance evaluations are documented in [eval/README.md](eval/README.md).
