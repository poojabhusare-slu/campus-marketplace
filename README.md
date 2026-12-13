# Billiken Market

Billiken Market is a campus marketplace for Saint Louis University students to buy and sell items such as textbooks, electronics, and furniture. Sellers can manage listings and images; buyers can search, save, reserve, and check out items. The app also includes personalized recommendations, seller reservation management, and buyer-seller messaging.

**Course:** CSCI 5360 - Web Technologies, Fall 2026<br>
**Track:** Red (R3 - application development)

## Requirements

- Docker Desktop with Docker Compose v2
- Git
- Optional: Node.js 20+ and npm, if running the frontend outside Docker

Docker builds and installs the backend and frontend dependencies. A separate local Python or Node installation is not required for the standard run.

## Start a fresh local database

Clone the repository and enter its directory. Create a local environment file and set a private JWT signing key:

```sh
cp .env.example .env
openssl rand -hex 32
```

Copy the generated value into `JWT_SECRET_KEY` in `.env`. `OPENAI_API_KEY` is optional. Without it, description drafting returns fallback text. Keep `.env` private; it is ignored by Git.

Build and start the services:

```sh
docker compose up -d --build
```

For a new database volume, create the tables and default categories once:

```sh
docker compose exec -T db mysql -uroot -proot_dev_password campus_marketplace < database/schema.sql
docker compose exec -T db mysql -uroot -proot_dev_password campus_marketplace < database/seed.sql
```

If MySQL is still initializing, wait until `docker compose logs db` reports that it is ready, then run the SQL commands. Existing databases should use the ordered migrations documented in [eval/README.md](eval/README.md), rather than applying the fresh schema again.

Open the app at [http://localhost:5173](http://localhost:5173). The FastAPI documentation is at [http://localhost:8000/docs](http://localhost:8000/docs).

## What to try

1. Register one seller and one buyer using separate email addresses.
2. As the seller, create a listing, optionally draft a description, upload a JPEG/PNG/WebP image, and view or edit the listing in the seller dashboard.
3. As the buyer, search and filter listings, open a listing to record a view and see recommendations, and save or unsave it.
4. Reserve an available listing and check out the pending reservation. A reservation holds one unit for 15 minutes; expired reservations restore inventory.
5. Open the seller's reservation view and use Messages to contact the other participant about pickup.

Expected behavior includes role and ownership checks, ranked search results, personalized recommendations, listing image previews, and a conflict response when inventory is no longer available. Checkout confirms a pickup reservation; the app does not charge a payment method. AI descriptions use the configured model when available and return fallback text if the key is missing or the provider fails.

Search ranks active, in-stock listings using weighted text relevance (0.65), recency (0.20), and price preference (0.15); newer listings break ties. Recommendations compare listing text with TF-IDF vectors and cosine similarity.

## Deployment

The frontend is deployed at [campus-marketplace-nine.vercel.app](https://campus-marketplace-nine.vercel.app/). The FastAPI backend and MySQL database are hosted on Railway. Open the [Railway API documentation](https://campus-marketplace-production-5126e674.up.railway.app/docs) to browse the API.

## Evaluation snapshot

The evaluation used 500 seeded listings. E1 recorded a median of five run-level p95 search latencies of **160.508 ms** across five rounds of 200 searches at concurrency 50 (target: under 300 ms). E2 returned **5.0 of 5** topic matches on average across 20 synthetic users, compared with **1.1 of 5** for a deterministic random baseline. E3 recorded **zero oversells** in 50 concurrent requests across 10 one-unit listings. Results are in [evaluation-20261210T021833Z.json](eval/results/evaluation-20261210T021833Z.json); rerun instructions are in [eval/README.md](eval/README.md).

## Checks

Run backend unit tests in Docker:

```sh
docker compose exec backend python -m unittest discover -s /app/tests -v
```

Run frontend lint and production build from `frontend/`:

```sh
npm ci
npm run lint
npm run build
```

Reproduce the API checks and E1/E2/E3 performance and quality evaluations using the instructions in [eval/README.md](eval/README.md). Evaluation uses a dedicated 500-listing test dataset and creates test accounts; do not load those fixtures into a production database.

## Grading repository

The repository includes the Git commit history. To identify the exact commit being submitted for grading, run:

```sh
git rev-parse HEAD
```

If the GitHub repository is private, grant the course instructor's account `flavioesposito` maintainer access before grading.

## Technical report

The report source and PDF are `docs/campus_marketplace_final_report.tex` and `output/pdf/campus_marketplace_final_report.pdf`. The architecture diagram is drawn in TikZ in the LaTeX source. The evaluation graph is generated from the saved results by `figures/make_evaluation_graph.py` and saved as `figures/red_track_metrics.png`. From the repository root, regenerate both with:

```sh
python3 figures/make_evaluation_graph.py
tectonic --outdir output/pdf docs/campus_marketplace_final_report.tex
```

The evaluation instructions and machine-readable results are in `eval/`.
