"""Run midterm E1/E2/E3 and API smoke checks; stdlib-only client."""
import concurrent.futures
import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import random
import statistics
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

BASE = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
PASSWORD = os.getenv("EVAL_PASSWORD", "EvalPassword123!")
OUT = Path(__file__).parent / "results"
TOPICS = ["Textbooks", "Electronics", "Furniture", "Other"]


def request(path, method="GET", payload=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def upload_request(path, filename, content, content_type, token):
    boundary = "----CampusMarketplaceEvalBoundary"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(BASE + path, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Authorization": f"Bearer {token}",
    }, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def tiny_png():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"\x00\x35\x79\xa5\xff")) + chunk(b"IEND", b""))


def ensure_accounts():
    accounts = []
    for index in range(20):
        email = f"eval-buyer-{index:02d}@eval-campus-marketplace.com"
        request("/auth/register", "POST", {"email": email, "password": PASSWORD,
                "name": f"Evaluation Buyer {index:02d}", "role": "buyer"})
        status, response = request("/auth/token", "POST", {"email": email, "password": PASSWORD})
        if status != 200:
            raise RuntimeError(f"Could not log in {email}: HTTP {status} {response}")
        accounts.append((email, response["access_token"]))
    email = "eval-seller@eval-campus-marketplace.com"
    request("/auth/register", "POST", {"email": email, "password": PASSWORD,
            "name": "Evaluation Seller", "role": "seller"})
    status, response = request("/auth/token", "POST", {"email": email, "password": PASSWORD})
    if status != 200:
        raise RuntimeError(f"Could not log in evaluation seller: HTTP {status} {response}")
    return accounts, response["access_token"]


def percentile95(values):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def expired_test_token():
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        env_file = Path(__file__).resolve().parents[1] / ".env"
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                if line.startswith("JWT_SECRET_KEY="):
                    secret = line.split("=", 1)[1].strip().strip("\"'")
                    break
    if not secret:
        return "expired.invalid.token"

    def encode(value):
        return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode().rstrip("=")

    now = int(time.time())
    header = encode({"alg": "HS256", "typ": "JWT"})
    payload = encode({"sub": "1", "iat": now - 120, "exp": now - 60})
    unsigned = f"{header}.{payload}"
    signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), unsigned.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{unsigned}.{signature}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true", help="create/login the stable evaluation accounts, then exit")
    args = parser.parse_args()
    buyers, seller_token = ensure_accounts()
    if args.prepare:
        print(f"Prepared {len(buyers)} buyers and the evaluation seller. Apply seed_eval_data.sql next.")
        return
    # 5 repeated runs x 200 requests, with 50 simultaneous clients.
    search_runs = []
    for run in range(5):
        durations = []

        def search_one(index):
            start = time.perf_counter()
            status, _ = request("/listings/search?" + urllib.parse.urlencode({"q": "EVAL", "limit": 20}))
            if status != 200:
                raise RuntimeError(f"Search failed HTTP {status}")
            return (time.perf_counter() - start) * 1000

        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as pool:
            durations = list(pool.map(search_one, range(200)))
        search_runs.append({"run": run + 1, "p95_ms": round(percentile95(durations), 3),
                            "mean_ms": round(statistics.mean(durations), 3)})

    all_items = []
    for offset in range(0, 100000, 100):
        status, data = request(f"/listings?limit=100&offset={offset}")
        if status != 200:
            raise RuntimeError(f"Could not read evaluation inventory: HTTP {status}")
        all_items.extend(data["items"])
        if not data["has_more"]:
            break
    pages = [item for item in all_items if item["title"].startswith("EVAL-")]
    topic_matches, random_matches = [], []
    rng = random.Random(5360)
    for index, (email, token) in enumerate(buyers):
        status, recs = request("/recommendations", token=token)
        if status != 200:
            raise RuntimeError(f"Recommendation request failed for {email}: HTTP {status}")
        expected = TOPICS[index % len(TOPICS)]
        topic_matches.append(sum(item["category_name"] == expected for item in recs["items"][:5]))
        sample = rng.sample(pages, min(5, len(pages)))
        random_matches.append(sum(item["category_name"] == expected for item in sample))

    # Contend on 10 one-unit fixtures: 5 buyers per item, all attempted concurrently.
    race_items = [item for item in pages if item["title"].startswith("EVAL-RACE-")]
    race_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as pool:
        jobs = [(item["id"], pool.submit(request, "/reservations", "POST", {"listing_id": item["id"]},
                                          buyers[buyer_index][1]))
                for item in race_items for buyer_index in range(5)]
        race_results = [(listing_id, job.result()) for listing_id, job in jobs]
    successful = sum(status == 201 for _, (status, _) in race_results)
    conflicts = sum(status == 409 for _, (status, _) in race_results)
    successes_by_listing = {}
    for listing_id, (status, body) in race_results:
        if status == 201:
            successes_by_listing[listing_id] = successes_by_listing.get(listing_id, 0) + 1

    # Checkout happy path on an independent one-unit fixture.
    checkout_item = next((item for item in pages if item["title"] == "EVAL-CHECKOUT-FIXTURE"), None)
    checkout_result = {"reserve_status": None, "checkout_status": None}
    checks = {}
    if checkout_item:
        status, body = request("/reservations", "POST", {"listing_id": checkout_item["id"]}, buyers[0][1])
        checkout_result["reserve_status"] = status
        if status == 201:
            history_status, history = request("/reservations/me", token=buyers[0][1])
            checks["T7_buyer_history_shows_pending"] = history_status == 200 and any(
                item["reservation_id"] == body["reservation_id"] and item["status"] == "pending"
                for item in history["items"]
            )
            checkout_result["checkout_status"] = request(
                f"/checkout/{body['reservation_id']}", "POST", {}, buyers[0][1])[0]
            checks["T2_double_checkout_returns_409"] = request(
                f"/checkout/{body['reservation_id']}", "POST", {}, buyers[0][1])[0] == 409
            history_status, history = request("/reservations/me", token=buyers[0][1])
            checks["T7_buyer_history_shows_confirmed"] = history_status == 200 and any(
                item["reservation_id"] == body["reservation_id"] and item["status"] == "confirmed"
                for item in history["items"]
            )
    checks["T8_seller_cannot_read_buyer_history"] = request(
        "/reservations/me", token=seller_token)[0] == 403

    saved_candidate = next((item for item in pages
                            if item["title"].startswith("EVAL-BOOKS-") and item["quantity"] > 0), None)
    if saved_candidate:
        listing_id = saved_candidate["id"]
        save_status = request(f"/listings/{listing_id}/save", "POST", token=buyers[0][1])[0]
        saved_status, saved_data = request("/saved-listings", token=buyers[0][1])
        checks["T11_saved_listing_appears_in_saved_list"] = (
            save_status == 201 and saved_status == 200
            and any(item["id"] == listing_id for item in saved_data["items"])
        )
        remove_status = request(f"/listings/{listing_id}/save", "DELETE", token=buyers[0][1])[0]
        saved_status, saved_data = request("/saved-listings", token=buyers[0][1])
        checks["T11_saved_listing_can_be_removed"] = (
            remove_status == 204 and saved_status == 200
            and all(item["id"] != listing_id for item in saved_data["items"])
        )
    else:
        checks["T11_saved_listing_appears_in_saved_list"] = False
        checks["T11_saved_listing_can_be_removed"] = False

    categories_status, categories = request("/categories")
    owner_listing_id = None
    if categories_status == 200 and categories:
        status, body = request("/listings", "POST", {
            "category_id": categories[0]["id"], "title": "EVAL-OWNER-TEST",
            "description": "Temporary ownership and edit fixture.",
            "item_condition": "Good", "price": 4.50, "quantity": 2,
        }, seller_token)
        if status == 201:
            owner_listing_id = body["listing_id"]
    if owner_listing_id:
        duplicate_status = request("/listings", "POST", {
            "category_id": categories[0]["id"], "title": "  eval-owner-test  ",
            "description": "This normalized duplicate should be rejected.",
            "item_condition": "Good", "price": 4.50, "quantity": 1,
        }, seller_token)[0]
        checks["T14_duplicate_active_listing_returns_409"] = duplicate_status == 409
        second_owner_status, second_owner_body = request("/listings", "POST", {
            "category_id": categories[0]["id"], "title": "EVAL-OWNER-SECOND",
            "description": "Temporary listing for duplicate update coverage.",
            "item_condition": "Good", "price": 4.50, "quantity": 2,
        }, seller_token)
        checks["T14_duplicate_active_listing_update_returns_409"] = (
            second_owner_status == 201 and request(
                f"/listings/{second_owner_body['listing_id']}", "PATCH",
                {"title": " eval-owner-test "}, seller_token)[0] == 409
        )
        checks["T12_owner_can_edit_listing"] = request(
            f"/listings/{owner_listing_id}", "PATCH", {"price": 5.0}, seller_token)[0] == 200
        checks["T12_buyer_cannot_edit_seller_listing"] = request(
            f"/listings/{owner_listing_id}", "PATCH", {"price": 6.0}, buyers[0][1])[0] == 403
        checks["T12_seller_can_deactivate_listing"] = request(
            f"/listings/{owner_listing_id}", "DELETE", token=seller_token)[0] == 200
        checks["T12_deactivated_listing_is_hidden"] = request(f"/listings/{owner_listing_id}")[0] == 404
    else:
        checks.update({"T12_owner_can_edit_listing": False,
                       "T12_buyer_cannot_edit_seller_listing": False,
                       "T12_seller_can_deactivate_listing": False,
                       "T12_deactivated_listing_is_hidden": False,
                       "T14_duplicate_active_listing_returns_409": False,
                       "T14_duplicate_active_listing_update_returns_409": False})

    checks["T4_negative_price_422"] = request("/listings/search?min_price=-5")[0] == 422
    checks["T5_missing_token_401"] = request("/reservations", "POST", {"listing_id": 1})[0] == 401
    checks["T5_expired_token_401"] = request("/reservations", "POST", {"listing_id": 1}, expired_test_token())[0] == 401
    duplicate_email = f"eval-duplicate-{int(time.time())}@eval-campus-marketplace.com"
    duplicate_payload = {"email": duplicate_email, "password": PASSWORD, "name": "Eval Duplicate", "role": "buyer"}
    checks["T6_duplicate_registration_409"] = (
        request("/auth/register", "POST", duplicate_payload)[0] == 201
        and request("/auth/register", "POST", duplicate_payload)[0] == 409
    )
    ai_started = time.perf_counter()
    ai_status, ai_body = request("/listings/describe", "POST", {
        "title": "Evaluation lamp", "category": "Other", "item_condition": "Good",
    }, seller_token)
    ai_elapsed_ms = round((time.perf_counter() - ai_started) * 1000, 3)
    checks["T3_ai_response_200"] = ai_status == 200
    checks["T3_description_present"] = bool(ai_body.get("description")) if ai_status == 200 else False
    checks["T3_fallback_used"] = ai_body.get("used_fallback") if ai_status == 200 else False
    checks["T3_response_under_3_seconds"] = ai_status == 200 and ai_elapsed_ms < 3000
    checks["T3_response_ms"] = ai_elapsed_ms

    # Verify the image upload path, stored asset, and rejected invalid content.
    category_status, categories = request("/categories")
    image_listing_id = None
    if category_status == 200 and categories:
        listing_status, listing_body = request("/listings", "POST", {
            "category_id": categories[0]["id"], "title": "EVAL-IMAGE-TEST",
            "description": "Temporary image upload integration fixture.",
            "item_condition": "Good", "price": 1.25, "quantity": 1,
        }, seller_token)
        if listing_status == 201:
            image_listing_id = listing_body["listing_id"]
    checks["T9_image_test_listing_created"] = image_listing_id is not None
    if image_listing_id is not None:
        checks["T13_buyer_cannot_upload_listing_image"] = upload_request(
            f"/listings/{image_listing_id}/image", "tiny.png", tiny_png(), "image/png", buyers[0][1])[0] == 403
        checks["T13_anonymous_cannot_upload_listing_image"] = upload_request(
            f"/listings/{image_listing_id}/image", "tiny.png", tiny_png(), "image/png", "")[0] == 401
        image_status, image_body = upload_request(
            f"/listings/{image_listing_id}/image", "tiny.png", tiny_png(), "image/png", seller_token)
        checks["T9_valid_image_upload_200"] = image_status == 200
        detail_status, detail = request(f"/listings/{image_listing_id}")
        checks["T9_listing_returns_image_url"] = detail_status == 200 and bool(detail.get("image_url"))
        if image_status == 200:
            try:
                with urllib.request.urlopen(BASE + image_body["image_url"], timeout=10) as asset:
                    checks["T9_uploaded_image_served"] = asset.status == 200 and asset.headers.get_content_type() == "image/png"
            except urllib.error.URLError:
                checks["T9_uploaded_image_served"] = False
        invalid_status, _ = upload_request(
            f"/listings/{image_listing_id}/image", "invalid.png", b"not an image", "image/png", seller_token)
        checks["T10_invalid_image_rejected"] = invalid_status == 415
        request(f"/listings/{image_listing_id}", "DELETE", token=seller_token)
    else:
        checks.update({"T9_valid_image_upload_200": False, "T9_listing_returns_image_url": False,
                       "T9_uploaded_image_served": False, "T10_invalid_image_rejected": False,
                       "T13_buyer_cannot_upload_listing_image": False,
                       "T13_anonymous_cannot_upload_listing_image": False})

    result = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {"visible_listings": len(pages), "expected": 500},
        "E1_search_latency": {"runs": search_runs,
            "median_of_run_p95_ms": round(statistics.median(run["p95_ms"] for run in search_runs), 3),
            "target_p95_under_300ms": statistics.median(run["p95_ms"] for run in search_runs) < 300},
        "E2_recommendations": {"users": len(buyers), "topic_match_per_user": topic_matches,
            "random_match_per_user": random_matches,
            "mean_topic_matches_out_of_5": round(statistics.mean(topic_matches), 3),
            "mean_random_matches_out_of_5": round(statistics.mean(random_matches), 3)},
        "E3_no_oversell": {"race_listings": len(race_items), "requests": len(race_results),
            "created_reservations": successful, "conflicts": conflicts,
            "successes_by_listing": successes_by_listing,
            "at_most_one_success_per_listing": (len(successes_by_listing) == len(race_items)
                and all(count == 1 for count in successes_by_listing.values())
                and conflicts == 4 * len(race_items))},
        "checkout": checkout_result,
        "correctness_checks": checks,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"evaluation-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    print(f"Saved {target}")


if __name__ == "__main__":
    main()
