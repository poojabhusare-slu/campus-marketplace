# Backend evaluation

This reproduces the midterm's T checks and E1/E2/E3 measurements against the Compose API and MySQL.
It uses only Python's standard library and writes timestamped JSON reports to `eval/results/`.

## One-time database migration

After the existing Compose database is running, apply the new tables and FULLTEXT index once:

```sh
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < database/migrations/001_search_views_saves.sql
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < database/migrations/002_listing_image_url.sql
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < database/migrations/003_create_messages.sql
```

Apply each migration once, in order, to an existing database. For a fresh database, use
`database/schema.sql` instead; it includes these tables, indexes, and columns.

## Prepare a repeatable 500-listing dataset

Start the application with an invalid test key to exercise the LLM-failure fallback:

```sh
OPENAI_API_KEY=invalid-test-key docker compose up -d --build
python3 eval/run_evaluations.py --prepare
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < database/seed.sql
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < eval/seed_eval_data.sql
```

`--prepare` creates the stable `eval-buyer-00` through `eval-buyer-19` accounts and
`eval-seller` at `@eval-campus-marketplace.com` with password `EvalPassword123!`; the script tolerates accounts already present.
The SQL seed replaces only listings owned by the dedicated evaluation seller. Do not use these
fixtures in production.

## Run

Run the backend unit tests in the backend container:

```sh
docker compose exec backend python -m unittest discover -s /app/tests -v
```

The suite covers request schema validation, missing/expired JWT handling, image type and size checks,
TF-IDF ranking/cold-start behavior, and reservation expiry/restock transaction behavior.
AI description tests cover a missing key, a simulated provider rejection, and a successful response;
the API evaluation also measures response time and records whether the fallback was used.

```sh
python3 eval/run_evaluations.py
```

The run records five rounds of 200 searches at concurrency 50, E2's per-user topic matches versus
a deterministic random baseline, E3's 5-buyer contention on each of 10 one-unit listings, checkout,
and API checks for validation, auth, duplicate registration
and duplicate active listings, seller ownership, saved listings, reservation history, checkout conflicts,
and valid/invalid and unauthorized image uploads. E1 reports the median
of the five per-round p95 values; the target is below 300 ms. E2 reports the measured score even if
it misses the 1.5-of-5 target. Rerun the SQL fixture before each E3 run because successful
reservations consume the seeded units.

After saving the report, remove the dedicated evaluation data with:

```sh
docker compose exec -T db mysql -ucampus_user -pcampus_dev_password campus_marketplace < eval/cleanup_eval_data.sql
```
