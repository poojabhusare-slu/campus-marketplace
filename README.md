The project is a campus marketplace where SLU students can buy and sell items such as textbooks,
electronics, and furniture. Sellers can create listings, and buyers can search for items and get
personalized recommendations. The two main course topics covered are server-
side Web APIs with databases (FastAPI, MySQL, JWT) and keeping inventory correct when two buyers
try to reserve the same item at the same time.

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

Run the browser journey tests against the local app after starting its API and database:

```sh
docker compose up -d --build
cd frontend
npm run test:e2e
```

The Playwright test starts Vite if it is not already running, creates clearly marked temporary
seller and buyer accounts, tests photo upload, price filtering, recommendations, reservation, and
checkout, then deactivates its temporary listings. Open the HTML report with `npx playwright show-report`.
After repeated local runs, remove the generated test accounts and reservation history with:

```sh
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < eval/cleanup_e2e_data.sql
```
