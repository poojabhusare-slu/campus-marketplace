import base64
import asyncio
import io
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from PIL import Image, UnidentifiedImageError

from app.core.dependencies import get_current_user_id, get_optional_user_id
from app.core.security import create_access_token, hash_password, verify_password
from app.db import engine
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.listings import DescribeRequest, ListingCreate, ListingUpdate
from app.schemas.messages import MessageCreate
from app.schemas.reservations import ReservationCreate
from app.services.recommendations import recommend_listings
from app.services.reservations import expire_pending_reservations

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("campus_marketplace")
MAX_IMAGE_BYTES = 5 * 1024 * 1024
AI_DESCRIPTION_TIMEOUT_SECONDS = 2.5
UPLOAD_DIR = Path(__file__).resolve().parents[1] / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
Image.MAX_IMAGE_PIXELS = 20_000_000


def decode_listing_image(content: bytes):
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 5 MB or smaller")
    try:
        image = Image.open(io.BytesIO(content))
        image_format = image.format
        if image_format not in {"JPEG", "PNG", "WEBP"}:
            raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP image")
        if image.width * image.height > 20_000_000:
            raise HTTPException(status_code=413, detail="Image dimensions are too large")
        image.load()
        return image, image_format
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid image") from exc

@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(expire_pending_reservations, "interval", minutes=1,
                      id="expire_reservations", max_instances=1, coalesce=True)
    scheduler.start()
    logger.info("Reservation expiry scheduler started")
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        logger.info("Reservation expiry scheduler stopped")


app = FastAPI(title="Campus Marketplace API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://campus-marketplace-nine.vercel.app",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.post("/auth/register", status_code=201)
def register_user(user: RegisterRequest):
    email = str(user.email).lower()
    try:
        with engine.begin() as connection:
            result = connection.execute(
                text(
                    """
                    INSERT INTO users (email, password_hash, name, role)
                    VALUES (:email, :password_hash, :name, :role)
                    """
                ),
                {
                    "email": email,
                    "password_hash": hash_password(user.password),
                    "name": user.name,
                    "role": user.role,
                },
            )
            user_id = result.lastrowid
    except IntegrityError as exc:
        logger.warning("Registration rejected: duplicate email=%s", email)
        raise HTTPException(
            status_code=409,
            detail="Email already registered",
        ) from exc
    except SQLAlchemyError as exc:
        logger.exception("Registration failed because of a database error email=%s", email)
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info("User registered: user_id=%s email=%s role=%s", user_id, email, user.role)
    return {"user_id": user_id}


@app.post("/auth/token", response_model=TokenResponse)
def login(credentials: LoginRequest):
    email = str(credentials.email).lower()
    try:
        with engine.connect() as connection:
            user = connection.execute(
                text(
                    "SELECT id, password_hash FROM users WHERE email = :email"
                ),
                {"email": email},
            ).mappings().one_or_none()
    except SQLAlchemyError as exc:
        logger.exception("Login failed because of a database error email=%s", email)
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    if user is None or not verify_password(credentials.password, user["password_hash"]):
        logger.warning("Login rejected: invalid credentials email=%s", email)
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(int(user["id"]))
    logger.info("User logged in: user_id=%s email=%s", user["id"], email)
    return TokenResponse(access_token=access_token)


@app.get("/auth/me")
def read_current_user(user_id: int = Depends(get_current_user_id)):
    try:
        with engine.connect() as connection:
            user = connection.execute(
                text("SELECT id, email, name, role FROM users WHERE id = :user_id"),
                {"user_id": user_id},
            ).mappings().one_or_none()
    except SQLAlchemyError as exc:
        logger.exception(
            "Could not load authenticated profile: user_id=%s",
            user_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    if user is None:
        logger.warning(
            "Authenticated profile not found: user_id=%s",
            user_id,
        )
        raise HTTPException(status_code=401, detail="User account no longer exists")

    logger.info(
        "Authenticated profile accessed: user_id=%s email=%s",
        user_id,
        user["email"],
    )
    return dict(user)


@app.get("/seller/listings")
def list_seller_listings(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    seller_id: int = Depends(get_current_user_id),
):
    seller_email = None
    try:
        with engine.connect() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()
            if seller is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")
            seller_email = seller["email"]
            if seller["role"] != "seller":
                raise HTTPException(status_code=403, detail="Seller account required")

            rows = connection.execute(
                text("""SELECT l.id, l.title, l.description, l.image_url,
                              l.item_condition, l.price, l.quantity, l.category_id,
                              c.name AS category_name, l.status, l.created_at
                       FROM listings l
                       JOIN categories c ON c.id = l.category_id
                       WHERE l.seller_id = :seller_id
                       ORDER BY l.created_at DESC, l.id DESC
                       LIMIT :fetch_limit OFFSET :offset"""),
                {"seller_id": seller_id, "fetch_limit": limit + 1, "offset": offset},
            ).mappings().all()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception(
            "Seller listings lookup failed: seller_id=%s email=%s",
            seller_id,
            seller_email,
        )
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    has_more = len(rows) > limit
    items = [dict(row) for row in rows[:limit]]
    logger.info(
        "Seller listings retrieved: seller_id=%s email=%s count=%s offset=%s has_more=%s",
        seller_id,
        seller_email,
        len(items),
        offset,
        has_more,
    )
    return {"items": items, "limit": limit, "offset": offset, "has_more": has_more}


@app.get("/listings")
def list_listings(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT
                        l.id,
                        l.title,
                        l.description,
                        l.image_url,
                        l.item_condition,
                        l.price,
                        l.quantity,
                        l.category_id,
                        c.name AS category_name,
                        l.seller_id,
                        u.name AS seller_name,
                        l.created_at
                    FROM listings AS l
                    JOIN categories AS c ON c.id = l.category_id
                    JOIN users AS u ON u.id = l.seller_id
                    WHERE l.status = 'active' AND l.quantity > 0
                    ORDER BY l.created_at DESC, l.id DESC
                    LIMIT :fetch_limit OFFSET :offset
                    """
                ),
                {"fetch_limit": limit + 1, "offset": offset},
            ).mappings().all()
    except SQLAlchemyError as exc:
        logger.exception(
            "Could not retrieve listings: limit=%s offset=%s",
            limit,
            offset,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    has_more = len(rows) > limit
    items = [dict(row) for row in rows[:limit]]
    logger.info(
        "Listings retrieved: count=%s limit=%s offset=%s has_more=%s",
        len(items),
        limit,
        offset,
        has_more,
    )
    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
    }


@app.get("/listings/search")
def search_listings(
    q: str = Query(default="", max_length=200),
    category_id: int | None = Query(default=None, gt=0),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    user_id: int | None = Depends(get_optional_user_id),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price must not exceed max_price")
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode()) if cursor else 0
        if offset < 0:
            raise ValueError("negative cursor")
    except (ValueError, UnicodeDecodeError, base64.binascii.Error) as exc:
        raise HTTPException(status_code=422, detail="Invalid cursor") from exc

    text_filter = """AND MATCH(l.title, l.description) AGAINST (:query IN NATURAL LANGUAGE MODE) > 0""" if q.strip() else ""
    params = {"query": q.strip(), "category_id": category_id, "min_price": min_price,
              "max_price": max_price, "user_id": user_id, "fetch_limit": limit + 1, "offset": offset}
    try:
        with engine.connect() as connection:
            rows = connection.execute(text(f"""
                SELECT l.id, l.title, l.description, l.image_url, l.item_condition, l.price, l.quantity,
                       l.category_id, c.name AS category_name, l.seller_id,
                       u.name AS seller_name, l.created_at,
                       MATCH(l.title, l.description) AGAINST (:query IN NATURAL LANGUAGE MODE) AS relevance,
                       COALESCE((SELECT AVG(v.price_at_view) FROM user_views v
                                 WHERE v.user_id = :user_id), 0) AS preferred_price
                FROM listings l JOIN categories c ON c.id = l.category_id
                JOIN users u ON u.id = l.seller_id
                WHERE l.status = 'active' AND l.quantity > 0
                  AND (:category_id IS NULL OR l.category_id = :category_id)
                  AND (:min_price IS NULL OR l.price >= :min_price)
                  AND (:max_price IS NULL OR l.price <= :max_price)
                  {text_filter}
                ORDER BY
                  (0.65 * COALESCE(MATCH(l.title, l.description) AGAINST (:query IN NATURAL LANGUAGE MODE), 0)
                   + 0.20 / (1 + GREATEST(0, TIMESTAMPDIFF(DAY, l.created_at, UTC_TIMESTAMP())) / 30)
                   + 0.15 * CASE WHEN :user_id IS NOT NULL AND COALESCE((SELECT AVG(v.price_at_view)
                       FROM user_views v WHERE v.user_id = :user_id), 0) > 0
                       THEN 1 / (1 + ABS(LOG((l.price + 0.01) /
                           ((SELECT AVG(v.price_at_view) FROM user_views v WHERE v.user_id = :user_id) + 0.01))))
                       ELSE 0 END) DESC,
                  l.created_at DESC, l.id DESC
                LIMIT :fetch_limit OFFSET :offset
            """), params).mappings().all()
    except SQLAlchemyError as exc:
        logger.exception("Listing search failed: user_id=%s", user_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    has_more = len(rows) > limit
    items = [dict(row) for row in rows[:limit]]
    for row in items:
        row.pop("preferred_price", None)
    next_cursor = base64.urlsafe_b64encode(str(offset + limit).encode()).decode() if has_more else None
    return {"items": items, "next_cursor": next_cursor}


@app.post("/listings/describe")
async def describe_listing(
    request: DescribeRequest,
    seller_id: int = Depends(get_current_user_id),
):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    logger.info(
        "AI description request received: user_id=%s model=%s api_key_configured=%s",
        seller_id,
        model,
        bool(api_key),
    )
    try:
        with engine.connect() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :id"),
                {"id": seller_id},
            ).mappings().one_or_none()
    except SQLAlchemyError as exc:
        logger.exception("Description user lookup failed: user_id=%s", seller_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    if seller is None:
        raise HTTPException(status_code=401, detail="User account no longer exists")
    if seller["role"] != "seller":
        raise HTTPException(status_code=403, detail="Seller account required")

    fallback = (
        f"{request.title} is a {request.item_condition.lower()} "
        f"{request.category} item in good usable condition. "
        "Please message the seller to arrange a convenient campus pickup."
    )
    # api_key = os.getenv("OPENAI_API_KEY", "").strip()
    # model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    if not api_key:
        logger.info(
            "AI model skipped; returning fallback: user_id=%s email=%s reason=missing_api_key",
            seller_id,
            seller["email"],
        )
        return {"description": fallback, "used_fallback": True}

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=api_key, timeout=AI_DESCRIPTION_TIMEOUT_SECONDS, max_retries=0
        )
        response = await asyncio.wait_for(
            client.responses.create(
                model=model,
                input=(
                    "Write a factual, concise campus marketplace listing description, "
                    "under 70 words. Do not invent specifications or condition details. "
                    f"Title: {request.title}; category: {request.category}; "
                    f"condition: {request.item_condition}. Return only the description."
                ),
            ),
            timeout=AI_DESCRIPTION_TIMEOUT_SECONDS,
        )
        description = response.output_text.strip()
        if not description:
            raise ValueError("Empty model response")
        logger.info(
            "AI model used successfully: user_id=%s email=%s model=%s",
            seller_id,
            seller["email"],
            model,
        )
        return {"description": description, "used_fallback": False}
    except Exception as exc:
        logger.warning(
            "AI model not used; returning fallback: user_id=%s email=%s model=%s reason=%s",
            seller_id,
            seller["email"],
            model,
            type(exc).__name__,
        )
        return {"description": fallback, "used_fallback": True}


@app.get("/listings/{listing_id}")
def get_listing(listing_id: int, user_id: int | None = Depends(get_optional_user_id)):
    try:
        with engine.connect() as connection:
            listing = connection.execute(
                text(
                    """
                    SELECT
                        l.id,
                        l.title,
                        l.description,
                        l.image_url,
                        l.item_condition,
                        l.price,
                        l.quantity,
                        l.category_id,
                        c.name AS category_name,
                        l.seller_id,
                        u.name AS seller_name,
                        u.email AS seller_email,
                        l.created_at,
                        l.updated_at
                    FROM listings AS l
                    JOIN categories AS c ON c.id = l.category_id
                    JOIN users AS u ON u.id = l.seller_id
                    WHERE l.id = :listing_id
                      AND l.status = 'active'
                      AND l.quantity > 0
                    """
                ),
                {"listing_id": listing_id},
            ).mappings().one_or_none()
    except SQLAlchemyError as exc:
        logger.exception(
            "Could not retrieve listing details: listing_id=%s",
            listing_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    if listing is None:
        logger.warning(
            "Listing details not found or unavailable: listing_id=%s",
            listing_id,
        )
        raise HTTPException(status_code=404, detail="Listing not found")

    result = dict(listing)
    seller_email = result.pop("seller_email")
    if user_id is not None:
        try:
            with engine.begin() as connection:
                connection.execute(text("""INSERT INTO user_views (user_id, listing_id, price_at_view)
                    VALUES (:user_id, :listing_id, :price)
                    ON DUPLICATE KEY UPDATE price_at_view = VALUES(price_at_view), viewed_at = UTC_TIMESTAMP()"""),
                    {"user_id": user_id, "listing_id": listing_id, "price": result["price"]})
        except SQLAlchemyError as exc:
            logger.exception("Could not record listing view: user_id=%s listing_id=%s", user_id, listing_id)
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
    logger.info(
        "Listing details retrieved: listing_id=%s seller_email=%s",
        listing_id,
        seller_email,
    )
    return result


@app.post("/listings", status_code=201)
def create_listing(
    listing: ListingCreate,
    seller_id: int = Depends(get_current_user_id),
):
    seller_email = None
    try:
        with engine.begin() as connection:
            seller = connection.execute(
                text("SELECT id, email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()

            if seller is None:
                logger.warning("Listing creation denied: missing user_id=%s", seller_id)
                raise HTTPException(status_code=401, detail="User account no longer exists")

            seller_email = seller["email"]
            if seller["role"] != "seller":
                logger.warning(
                    "Listing creation denied: user_id=%s email=%s is not a seller",
                    seller_id,
                    seller["email"],
                )
                raise HTTPException(status_code=403, detail="Seller account required")

            category_exists = connection.execute(
                text("SELECT id FROM categories WHERE id = :category_id"),
                {"category_id": listing.category_id},
            ).scalar_one_or_none()

            if category_exists is None:
                logger.warning(
                    "Listing creation rejected: category not found seller_id=%s email=%s category_id=%s",
                    seller_id,
                    seller_email,
                    listing.category_id,
                )
                raise HTTPException(status_code=404, detail="Category not found")

            duplicate_id = connection.execute(
                text("""SELECT id FROM listings
                       WHERE seller_id = :seller_id AND category_id = :category_id
                         AND status = 'active'
                         AND LOWER(TRIM(title)) = LOWER(TRIM(:title))
                       LIMIT 1"""),
                {"seller_id": seller_id, "category_id": listing.category_id,
                 "title": listing.title},
            ).scalar_one_or_none()
            if duplicate_id is not None:
                logger.warning(
                    "Duplicate active listing rejected: seller_id=%s email=%s existing_listing_id=%s title=%s",
                    seller_id, seller_email, duplicate_id, listing.title,
                )
                raise HTTPException(status_code=409, detail="You already have an active listing with this title in this category")

            result = connection.execute(
                text(
                    """
                    INSERT INTO listings (
                        seller_id, category_id, title, description,
                        item_condition, price, quantity
                    )
                    VALUES (
                        :seller_id, :category_id, :title, :description,
                        :item_condition, :price, :quantity
                    )
                    """
                ),
                {
                    "seller_id": seller_id,
                    "category_id": listing.category_id,
                    "title": listing.title,
                    "description": listing.description,
                    "item_condition": listing.item_condition,
                    "price": listing.price,
                    "quantity": listing.quantity,
                },
            )
            listing_id = result.lastrowid

    except SQLAlchemyError as exc:
        logger.exception(
            "Listing creation failed: user_id=%s email=%s category_id=%s",
            seller_id,
            seller_email,
            listing.category_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info(
        "Listing created: listing_id=%s seller_id=%s email=%s category_id=%s title=%s quantity=%s",
        listing_id,
        seller_id,
        seller_email,
        listing.category_id,
        listing.title,
        listing.quantity,
    )
    return {"listing_id": listing_id}

@app.patch("/listings/{listing_id}")
def update_listing(
    listing_id: int,
    changes: ListingUpdate,
    seller_id: int = Depends(get_current_user_id),
):
    values = changes.model_dump(exclude_unset=True)
    seller_email = None
    logger.info(
        "Listing update requested: listing_id=%s user_id=%s fields=%s",
        listing_id,
        seller_id,
        sorted(values.keys()),
    )

    try:
        with engine.begin() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()

            if seller is None:
                logger.warning(
                    "Listing update denied: missing user_id=%s listing_id=%s",
                    seller_id,
                    listing_id,
                )
                raise HTTPException(status_code=401, detail="User account no longer exists")

            seller_email = seller["email"]
            if seller["role"] != "seller":
                logger.warning(
                    "Listing update denied: user_id=%s email=%s is not a seller",
                    seller_id,
                    seller_email,
                )
                raise HTTPException(status_code=403, detail="Seller account required")

            existing = connection.execute(
                text("SELECT seller_id, category_id, title FROM listings WHERE id = :listing_id"),
                {"listing_id": listing_id},
            ).mappings().one_or_none()

            if existing is None or existing["seller_id"] != seller_id:
                logger.warning(
                    "Listing update denied: listing_id=%s user_id=%s email=%s",
                    listing_id,
                    seller_id,
                    seller_email,
                )
                raise HTTPException(status_code=404, detail="Listing not found")

            if "category_id" in values:
                category_id = connection.execute(
                    text("SELECT id FROM categories WHERE id = :category_id"),
                    {"category_id": values["category_id"]},
                ).scalar_one_or_none()

                if category_id is None:
                    logger.warning(
                        "Listing update rejected: missing category_id=%s listing_id=%s email=%s",
                        values["category_id"],
                        listing_id,
                        seller_email,
                    )
                    raise HTTPException(status_code=404, detail="Category not found")

            if "title" in values or "category_id" in values:
                next_title = values.get("title", existing["title"])
                next_category = values.get("category_id", existing["category_id"])
                duplicate_id = connection.execute(
                    text("""SELECT id FROM listings
                           WHERE seller_id = :seller_id AND id <> :listing_id
                             AND category_id = :category_id
                             AND status = 'active'
                             AND LOWER(TRIM(title)) = LOWER(TRIM(:title))
                           LIMIT 1"""),
                    {"seller_id": seller_id, "listing_id": listing_id,
                     "category_id": next_category, "title": next_title},
                ).scalar_one_or_none()
                if duplicate_id is not None:
                    raise HTTPException(status_code=409,
                                        detail="You already have an active listing with this title in this category")

            assignments = ", ".join(
                f"{field} = :{field}" for field in values
            )
            assignments += ", version = version + 1"

            connection.execute(
                text(
                    f"""
                    UPDATE listings
                    SET {assignments}
                    WHERE id = :listing_id AND seller_id = :seller_id
                    """
                ),
                {
                    **values,
                    "listing_id": listing_id,
                    "seller_id": seller_id,
                },
            )

    except SQLAlchemyError as exc:
        logger.exception(
            "Listing update failed: listing_id=%s user_id=%s email=%s",
            listing_id,
            seller_id,
            seller_email,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info(
        "Listing updated: listing_id=%s seller_id=%s email=%s fields=%s",
        listing_id,
        seller_id,
        seller_email,
        sorted(values.keys()),
    )
    return {"listing_id": listing_id, "updated_fields": sorted(values.keys())}


@app.delete("/listings/{listing_id}")
def delete_listing(
    listing_id: int,
    seller_id: int = Depends(get_current_user_id),
):
    seller_email = None
    logger.info(
        "Listing deactivation requested: listing_id=%s user_id=%s",
        listing_id,
        seller_id,
    )

    try:
        with engine.begin() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()

            if seller is None:
                logger.warning(
                    "Listing deactivation denied: missing user_id=%s listing_id=%s",
                    seller_id,
                    listing_id,
                )
                raise HTTPException(status_code=401, detail="User account no longer exists")

            seller_email = seller["email"]
            if seller["role"] != "seller":
                logger.warning(
                    "Listing deactivation denied: user_id=%s email=%s is not a seller",
                    seller_id,
                    seller_email,
                )
                raise HTTPException(status_code=403, detail="Seller account required")

            existing = connection.execute(
                text("SELECT seller_id, status FROM listings WHERE id = :listing_id"),
                {"listing_id": listing_id},
            ).mappings().one_or_none()

            if existing is None or existing["seller_id"] != seller_id:
                logger.warning(
                    "Listing deactivation denied: listing_id=%s user_id=%s email=%s",
                    listing_id,
                    seller_id,
                    seller_email,
                )
                raise HTTPException(status_code=404, detail="Listing not found")

            if existing["status"] == "inactive":
                logger.info(
                    "Listing already inactive: listing_id=%s seller_id=%s email=%s",
                    listing_id,
                    seller_id,
                    seller_email,
                )
                return {"listing_id": listing_id, "status": "inactive"}

            connection.execute(
                text(
                    """
                    UPDATE listings
                    SET status = 'inactive', version = version + 1
                    WHERE id = :listing_id AND seller_id = :seller_id
                    """
                ),
                {"listing_id": listing_id, "seller_id": seller_id},
            )
    except SQLAlchemyError as exc:
        logger.exception(
            "Listing deactivation failed: listing_id=%s user_id=%s email=%s",
            listing_id,
            seller_id,
            seller_email,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info(
        "Listing deactivated: listing_id=%s seller_id=%s email=%s",
        listing_id,
        seller_id,
        seller_email,
    )
    return {"listing_id": listing_id, "status": "inactive"}


@app.post("/listings/{listing_id}/image")
async def upload_listing_image(
    listing_id: int,
    file: UploadFile = File(...),
    seller_id: int = Depends(get_current_user_id),
):
    content = await file.read(MAX_IMAGE_BYTES + 1)
    await file.close()
    image, image_format = decode_listing_image(content)

    extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[image_format]
    filename = f"{uuid.uuid4().hex}.{extension}"
    file_path = UPLOAD_DIR / filename
    if image_format == "JPEG" and image.mode not in {"RGB", "L"}:
        image = image.convert("RGB")
    image.thumbnail((2048, 2048))
    save_options = {"quality": 86, "method": 6} if image_format == "WEBP" else {"optimize": True}
    try:
        image.save(file_path, format=image_format, **save_options)
        with engine.begin() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()
            if seller is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")
            if seller["role"] != "seller":
                raise HTTPException(status_code=403, detail="Seller account required")
            listing = connection.execute(
                text("SELECT seller_id, image_url FROM listings WHERE id = :listing_id"),
                {"listing_id": listing_id},
            ).mappings().one_or_none()
            if listing is None or listing["seller_id"] != seller_id:
                raise HTTPException(status_code=404, detail="Listing not found")
            connection.execute(
                text("""UPDATE listings SET image_url = :image_url, version = version + 1
                       WHERE id = :listing_id AND seller_id = :seller_id"""),
                {"image_url": f"/uploads/{filename}", "listing_id": listing_id, "seller_id": seller_id},
            )
            old_image_url = listing["image_url"]
    except HTTPException:
        file_path.unlink(missing_ok=True)
        raise
    except SQLAlchemyError as exc:
        file_path.unlink(missing_ok=True)
        logger.exception("Listing image upload failed: listing_id=%s seller_id=%s", listing_id, seller_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    if old_image_url and old_image_url.startswith("/uploads/"):
        (UPLOAD_DIR / Path(old_image_url).name).unlink(missing_ok=True)
    logger.info("Listing image uploaded: listing_id=%s seller_id=%s email=%s format=%s bytes=%s",
                listing_id, seller_id, seller["email"], image_format, len(content))
    return {"listing_id": listing_id, "image_url": f"/uploads/{filename}"}

@app.post("/reservations", status_code=201)
def create_reservation(
    request: ReservationCreate,
    buyer_id: int = Depends(get_current_user_id),
):
    buyer_email = None

    try:
        with engine.begin() as connection:
            buyer = connection.execute(
                text("SELECT email, role FROM users WHERE id = :buyer_id"),
                {"buyer_id": buyer_id},
            ).mappings().one_or_none()

            if buyer is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")

            buyer_email = buyer["email"]
            if buyer["role"] != "buyer":
                logger.warning(
                    "Reservation denied: user_id=%s email=%s is not a buyer",
                    buyer_id,
                    buyer_email,
                )
                raise HTTPException(status_code=403, detail="Buyer account required")

            listing = connection.execute(
                text(
                    """
                    SELECT id, seller_id, quantity, version, status
                    FROM listings
                    WHERE id = :listing_id
                    """
                ),
                {"listing_id": request.listing_id},
            ).mappings().one_or_none()

            if listing is None:
                logger.warning(
                    "Reservation rejected: listing not found listing_id=%s buyer_email=%s",
                    request.listing_id,
                    buyer_email,
                )
                raise HTTPException(status_code=404, detail="Listing not found")

            if listing["seller_id"] == buyer_id:
                raise HTTPException(status_code=403, detail="You cannot reserve your own listing")

            if listing["status"] != "active" or listing["quantity"] < 1:
                logger.warning(
                    "Reservation conflict: unavailable listing_id=%s buyer_email=%s",
                    request.listing_id,
                    buyer_email,
                )
                raise HTTPException(status_code=409, detail="Listing is no longer available")

            update_result = connection.execute(
                text(
                    """
                    UPDATE listings
                    SET status = CASE WHEN quantity = 1 THEN 'sold' ELSE status END,
                        quantity = quantity - 1,
                        version = version + 1
                    WHERE id = :listing_id
                      AND version = :version
                      AND quantity > 0
                      AND status = 'active'
                    """
                ),
                {
                    "listing_id": request.listing_id,
                    "version": listing["version"],
                },
            )

            if update_result.rowcount != 1:
                logger.warning(
                    "Reservation conflict: inventory changed listing_id=%s buyer_email=%s",
                    request.listing_id,
                    buyer_email,
                )
                raise HTTPException(status_code=409, detail="Listing is no longer available")

            result = connection.execute(
                text(
                    """
                    INSERT INTO reservations (buyer_id, listing_id, expires_at)
                    VALUES (
                        :buyer_id,
                        :listing_id,
                        DATE_ADD(UTC_TIMESTAMP(), INTERVAL 15 MINUTE)
                    )
                    """
                ),
                {
                    "buyer_id": buyer_id,
                    "listing_id": request.listing_id,
                },
            )
            reservation_id = result.lastrowid

            expires_at = connection.execute(
                text("SELECT expires_at FROM reservations WHERE id = :reservation_id"),
                {"reservation_id": reservation_id},
            ).scalar_one()

    except IntegrityError as exc:
        logger.warning(
            "Reservation rejected: buyer already reserved listing_id=%s buyer_email=%s",
            request.listing_id,
            buyer_email,
        )
        raise HTTPException(
            status_code=409,
            detail="You already have a reservation for this listing",
        ) from exc
    except SQLAlchemyError as exc:
        logger.exception(
            "Reservation failed: listing_id=%s buyer_id=%s email=%s",
            request.listing_id,
            buyer_id,
            buyer_email,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info(
        "Reservation created: reservation_id=%s listing_id=%s buyer_id=%s email=%s",
        reservation_id,
        request.listing_id,
        buyer_id,
        buyer_email,
    )
    return {
        "reservation_id": reservation_id,
        "status": "pending",
        "expires_at": expires_at,
    }


@app.get("/reservations/me")
def list_my_reservations(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    buyer_id: int = Depends(get_current_user_id),
):
    try:
        with engine.connect() as connection:
            buyer = connection.execute(
                text("SELECT email, role FROM users WHERE id = :buyer_id"),
                {"buyer_id": buyer_id},
            ).mappings().one_or_none()
        if buyer is None:
            raise HTTPException(status_code=401, detail="User account no longer exists")
        if buyer["role"] != "buyer":
            raise HTTPException(status_code=403, detail="Buyer account required")

        # Make overdue holds visible as expired and release their inventory before returning history.
        expire_pending_reservations()
        with engine.connect() as connection:
            rows = connection.execute(
                text("""SELECT r.id AS reservation_id, r.status, r.expires_at, r.created_at,
                              l.id AS listing_id, l.title, l.image_url, l.price, l.item_condition,
                              l.category_id, c.name AS category_name, u.name AS seller_name
                       FROM reservations r
                       JOIN listings l ON l.id = r.listing_id
                       JOIN categories c ON c.id = l.category_id
                       JOIN users u ON u.id = l.seller_id
                       WHERE r.buyer_id = :buyer_id
                       ORDER BY CASE r.status WHEN 'pending' THEN 0 WHEN 'confirmed' THEN 1
                                WHEN 'expired' THEN 2 ELSE 3 END,
                                r.created_at DESC, r.id DESC
                       LIMIT :limit OFFSET :offset"""),
                {"buyer_id": buyer_id, "limit": limit, "offset": offset},
            ).mappings().all()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Reservation history lookup failed: buyer_id=%s email=%s",
                         buyer_id, buyer["email"] if "buyer" in locals() and buyer else None)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    logger.info("Reservation history retrieved: buyer_id=%s email=%s count=%s",
                buyer_id, buyer["email"], len(rows))
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


@app.get("/seller/reservations")
def list_seller_reservations(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    seller_id: int = Depends(get_current_user_id),
):
    seller_email = None
    try:
        with engine.connect() as connection:
            seller = connection.execute(
                text("SELECT email, role FROM users WHERE id = :seller_id"),
                {"seller_id": seller_id},
            ).mappings().one_or_none()
        if seller is None:
            raise HTTPException(status_code=401, detail="User account no longer exists")
        seller_email = seller["email"]
        if seller["role"] != "seller":
            raise HTTPException(status_code=403, detail="Seller account required")

        expire_pending_reservations()
        with engine.connect() as connection:
            rows = connection.execute(
                text("""SELECT r.id AS reservation_id, r.status, r.expires_at, r.created_at,
                              l.id AS listing_id, l.title, l.image_url, l.price,
                              l.item_condition, l.category_id, c.name AS category_name,
                              u.id AS buyer_id, u.name AS buyer_name, u.email AS buyer_email
                       FROM reservations r
                       JOIN listings l ON l.id = r.listing_id
                       JOIN categories c ON c.id = l.category_id
                       JOIN users u ON u.id = r.buyer_id
                       WHERE l.seller_id = :seller_id
                       ORDER BY CASE r.status WHEN 'pending' THEN 0 WHEN 'confirmed' THEN 1
                                WHEN 'expired' THEN 2 ELSE 3 END,
                                r.created_at DESC, r.id DESC
                       LIMIT :limit OFFSET :offset"""),
                {"seller_id": seller_id, "limit": limit + 1, "offset": offset},
            ).mappings().all()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Seller reservation lookup failed: seller_id=%s email=%s",
                         seller_id, seller_email)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    has_more = len(rows) > limit
    items = [dict(row) for row in rows[:limit]]
    logger.info("Seller reservation history retrieved: seller_id=%s email=%s count=%s has_more=%s",
                seller_id, seller_email, len(items), has_more)
    return {"items": items, "limit": limit, "offset": offset, "has_more": has_more}


@app.post("/checkout/{reservation_id}")
def checkout_reservation(
    reservation_id: int,
    buyer_id: int = Depends(get_current_user_id),
):
    buyer_email = None

    try:
        with engine.begin() as connection:
            buyer = connection.execute(
                text("SELECT email, role FROM users WHERE id = :buyer_id"),
                {"buyer_id": buyer_id},
            ).mappings().one_or_none()

            if buyer is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")

            buyer_email = buyer["email"]
            if buyer["role"] != "buyer":
                logger.warning(
                    "Checkout denied: user_id=%s email=%s is not a buyer",
                    buyer_id,
                    buyer_email,
                )
                raise HTTPException(status_code=403, detail="Buyer account required")

            reservation = connection.execute(
                text(
                    """
                    SELECT id, buyer_id, listing_id, status,
                           (expires_at <= UTC_TIMESTAMP()) AS is_expired
                    FROM reservations
                    WHERE id = :reservation_id
                    """
                ),
                {"reservation_id": reservation_id},
            ).mappings().one_or_none()

            if reservation is None:
                raise HTTPException(status_code=404, detail="Reservation not found")

            if reservation["buyer_id"] != buyer_id:
                logger.warning(
                    "Checkout denied: reservation_id=%s buyer_id=%s email=%s is not owner",
                    reservation_id,
                    buyer_id,
                    buyer_email,
                )
                raise HTTPException(status_code=403, detail="Reservation belongs to another buyer")

            if reservation["status"] != "pending":
                logger.warning(
                    "Checkout conflict: reservation_id=%s status=%s email=%s",
                    reservation_id,
                    reservation["status"],
                    buyer_email,
                )
                raise HTTPException(status_code=409, detail="Reservation is no longer pending")

            if reservation["is_expired"]:
                logger.warning(
                    "Checkout conflict: reservation_id=%s expired email=%s",
                    reservation_id,
                    buyer_email,
                )
                raise HTTPException(status_code=409, detail="Reservation has expired")

            result = connection.execute(
                text(
                    """
                    UPDATE reservations
                    SET status = 'confirmed'
                    WHERE id = :reservation_id
                      AND buyer_id = :buyer_id
                      AND status = 'pending'
                      AND expires_at > UTC_TIMESTAMP()
                    """
                ),
                {
                    "reservation_id": reservation_id,
                    "buyer_id": buyer_id,
                },
            )

            if result.rowcount != 1:
                raise HTTPException(
                    status_code=409,
                    detail="Reservation expired or was already processed",
                )

    except SQLAlchemyError as exc:
        logger.exception(
            "Checkout failed: reservation_id=%s buyer_id=%s email=%s",
            reservation_id,
            buyer_id,
            buyer_email,
        )
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    logger.info(
        "Reservation checked out: reservation_id=%s buyer_id=%s email=%s",
        reservation_id,
        buyer_id,
        buyer_email,
    )
    return {"reservation_id": reservation_id, "status": "confirmed"}

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/categories")
def list_categories():
    try:
        with engine.connect() as connection:
            categories = connection.execute(
                text("SELECT id, name FROM categories ORDER BY name ASC")
            ).mappings().all()
    except SQLAlchemyError as exc:
        logger.exception("Could not retrieve categories")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    return [dict(category) for category in categories]


@app.get("/recommendations")
def get_recommendations(user_id: int = Depends(get_current_user_id)):
    try:
        with engine.connect() as connection:
            user = connection.execute(text("SELECT email FROM users WHERE id = :id"),
                                      {"id": user_id}).mappings().one_or_none()
        if user is None:
            raise HTTPException(status_code=401, detail="User account no longer exists")
        items = recommend_listings(user_id)
    except SQLAlchemyError as exc:
        logger.exception("Recommendation lookup failed: user_id=%s", user_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"items": items, "count": len(items)}


@app.get("/saved-listings")
def get_saved_listings(user_id: int = Depends(get_current_user_id)):
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("""SELECT l.id, l.title, l.description, l.image_url, l.price,
                    l.item_condition, l.quantity, l.category_id, c.name AS category_name,
                    l.seller_id, u.name AS seller_name, s.saved_at
                FROM user_saves s JOIN listings l ON l.id = s.listing_id
                JOIN categories c ON c.id = l.category_id JOIN users u ON u.id = l.seller_id
                WHERE s.user_id = :user_id AND l.status = 'active' AND l.quantity > 0
                ORDER BY s.saved_at DESC"""), {"user_id": user_id}).mappings().all()
    except SQLAlchemyError as exc:
        logger.exception("Saved listings lookup failed: user_id=%s", user_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"items": [dict(row) for row in rows]}


@app.get("/messages/threads")
def list_message_threads(user_id: int = Depends(get_current_user_id)):
    user_email = None
    try:
        with engine.connect() as connection:
            user = connection.execute(
                text("SELECT email, role FROM users WHERE id = :user_id"),
                {"user_id": user_id},
            ).mappings().one_or_none()
            if user is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")
            user_email = user["email"]
            if user["role"] not in {"buyer", "seller"}:
                raise HTTPException(status_code=403, detail="Marketplace account required")

            rows = connection.execute(
                text("""SELECT t.listing_id, l.title AS listing_title,
                              l.image_url AS listing_image_url, c.name AS category_name,
                              t.peer_user_id,
                              peer.name AS peer_name, latest.body AS last_message,
                              latest.sent_at AS last_sent_at, t.unread_count
                       FROM (
                           SELECT listing_id,
                                  CASE WHEN sender_id = :user_id
                                       THEN recipient_id ELSE sender_id END AS peer_user_id,
                                  MAX(id) AS latest_message_id,
                                  SUM(CASE WHEN recipient_id = :user_id AND read_at IS NULL
                                           THEN 1 ELSE 0 END) AS unread_count
                           FROM messages
                           WHERE sender_id = :user_id OR recipient_id = :user_id
                           GROUP BY listing_id, peer_user_id
                       ) t
                       JOIN messages latest ON latest.id = t.latest_message_id
                       JOIN listings l ON l.id = t.listing_id
                       JOIN categories c ON c.id = l.category_id
                       JOIN users peer ON peer.id = t.peer_user_id
                       ORDER BY latest.sent_at DESC, latest.id DESC"""),
                {"user_id": user_id},
            ).mappings().all()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Message thread lookup failed: user_id=%s email=%s", user_id, user_email)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    logger.info("Message threads retrieved: user_id=%s email=%s count=%s",
                user_id, user_email, len(rows))
    return {"items": [dict(row) for row in rows]}


@app.get("/messages/threads/{listing_id}/{peer_user_id}")
def get_message_thread(
    listing_id: int,
    peer_user_id: int,
    user_id: int = Depends(get_current_user_id),
):
    try:
        with engine.begin() as connection:
            thread_exists = connection.execute(
                text("""SELECT id FROM messages
                       WHERE listing_id = :listing_id
                         AND ((sender_id = :user_id AND recipient_id = :peer_user_id)
                           OR (sender_id = :peer_user_id AND recipient_id = :user_id))
                       ORDER BY id LIMIT 1"""),
                {"listing_id": listing_id, "user_id": user_id, "peer_user_id": peer_user_id},
            ).scalar_one_or_none()
            if thread_exists is None:
                raise HTTPException(status_code=404, detail="Message thread not found")

            connection.execute(
                text("""UPDATE messages SET read_at = UTC_TIMESTAMP()
                       WHERE listing_id = :listing_id AND sender_id = :peer_user_id
                         AND recipient_id = :user_id AND read_at IS NULL"""),
                {"listing_id": listing_id, "user_id": user_id, "peer_user_id": peer_user_id},
            )
            rows = connection.execute(
                text("""SELECT m.id AS message_id, m.listing_id, m.sender_id,
                              m.recipient_id, m.body, m.sent_at, m.read_at,
                              sender.name AS sender_name
                       FROM messages m JOIN users sender ON sender.id = m.sender_id
                       WHERE m.listing_id = :listing_id
                         AND ((m.sender_id = :user_id AND m.recipient_id = :peer_user_id)
                           OR (m.sender_id = :peer_user_id AND m.recipient_id = :user_id))
                       ORDER BY m.id ASC"""),
                {"listing_id": listing_id, "user_id": user_id, "peer_user_id": peer_user_id},
            ).mappings().all()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Message history lookup failed: user_id=%s listing_id=%s",
                         user_id, listing_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    return {"items": [dict(row) for row in rows]}


@app.post("/messages", status_code=201)
def create_message(
    request: MessageCreate,
    sender_id: int = Depends(get_current_user_id),
):
    sender_email = None
    try:
        with engine.begin() as connection:
            sender = connection.execute(
                text("SELECT email, role FROM users WHERE id = :user_id"),
                {"user_id": sender_id},
            ).mappings().one_or_none()
            if sender is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")
            sender_email = sender["email"]

            listing = connection.execute(
                text("SELECT seller_id, status FROM listings WHERE id = :listing_id"),
                {"listing_id": request.listing_id},
            ).mappings().one_or_none()
            if listing is None:
                raise HTTPException(status_code=404, detail="Listing not found")

            recipient = connection.execute(
                text("SELECT id, role FROM users WHERE id = :recipient_id"),
                {"recipient_id": request.recipient_id},
            ).mappings().one_or_none()
            if recipient is None:
                raise HTTPException(status_code=404, detail="Recipient not found")
            if request.recipient_id == sender_id:
                raise HTTPException(status_code=400, detail="You cannot message yourself")

            if sender["role"] == "buyer":
                if request.recipient_id != listing["seller_id"] or recipient["role"] != "seller":
                    raise HTTPException(status_code=403, detail="Messages must be sent to the listing seller")
                if listing["status"] == "inactive":
                    thread_exists = connection.execute(
                        text("""SELECT id FROM messages WHERE listing_id = :listing_id
                               AND ((sender_id = :sender_id AND recipient_id = :recipient_id)
                                 OR (sender_id = :recipient_id AND recipient_id = :sender_id)) LIMIT 1"""),
                        {"listing_id": request.listing_id, "sender_id": sender_id,
                         "recipient_id": request.recipient_id},
                    ).scalar_one_or_none()
                    if thread_exists is None:
                        raise HTTPException(status_code=404, detail="Listing is no longer available")
            elif sender["role"] == "seller":
                if listing["seller_id"] != sender_id or recipient["role"] != "buyer":
                    raise HTTPException(status_code=403, detail="Seller messages must be about your own listings")
                relationship = connection.execute(
                    text("""SELECT EXISTS(
                               SELECT 1 FROM messages WHERE listing_id = :listing_id
                                 AND ((sender_id = :sender_id AND recipient_id = :recipient_id)
                                   OR (sender_id = :recipient_id AND recipient_id = :sender_id))
                           ) OR EXISTS(
                               SELECT 1 FROM reservations WHERE listing_id = :listing_id
                                 AND buyer_id = :recipient_id
                           ) AS allowed"""),
                    {"listing_id": request.listing_id, "sender_id": sender_id,
                     "recipient_id": request.recipient_id},
                ).scalar_one()
                if not relationship:
                    raise HTTPException(status_code=403, detail="You can message buyers who contacted you or reserved this item")
            else:
                raise HTTPException(status_code=403, detail="Marketplace account required")

            result = connection.execute(
                text("""INSERT INTO messages (listing_id, sender_id, recipient_id, body)
                       VALUES (:listing_id, :sender_id, :recipient_id, :body)"""),
                {"listing_id": request.listing_id, "sender_id": sender_id,
                 "recipient_id": request.recipient_id, "body": request.body},
            )
            row = connection.execute(
                text("""SELECT id AS message_id, listing_id, sender_id, recipient_id,
                              body, sent_at, read_at
                       FROM messages WHERE id = :message_id"""),
                {"message_id": result.lastrowid},
            ).mappings().one()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Message send failed: sender_id=%s email=%s listing_id=%s",
                         sender_id, sender_email, request.listing_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    logger.info("Message sent: message_id=%s sender_id=%s email=%s recipient_id=%s listing_id=%s",
                row["message_id"], sender_id, sender_email, request.recipient_id, request.listing_id)
    return dict(row)


@app.post("/listings/{listing_id}/save", status_code=201)
def save_listing(listing_id: int, user_id: int = Depends(get_current_user_id)):
    try:
        with engine.begin() as connection:
            user = connection.execute(text("SELECT email FROM users WHERE id = :id"),
                                      {"id": user_id}).mappings().one_or_none()
            if user is None:
                raise HTTPException(status_code=401, detail="User account no longer exists")
            listing = connection.execute(text("""SELECT id FROM listings WHERE id = :id
                    AND status = 'active' AND quantity > 0"""), {"id": listing_id}).scalar_one_or_none()
            if listing is None:
                raise HTTPException(status_code=404, detail="Listing not found")
            connection.execute(text("""INSERT INTO user_saves (user_id, listing_id)
                    VALUES (:user_id, :listing_id) ON DUPLICATE KEY UPDATE saved_at = UTC_TIMESTAMP()"""),
                    {"user_id": user_id, "listing_id": listing_id})
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Could not save listing: user_id=%s listing_id=%s", user_id, listing_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    logger.info("Listing saved: user_id=%s email=%s listing_id=%s", user_id, user["email"], listing_id)
    return {"listing_id": listing_id, "saved": True}


@app.delete("/listings/{listing_id}/save", status_code=204)
def unsave_listing(listing_id: int, user_id: int = Depends(get_current_user_id)):
    try:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM user_saves WHERE user_id = :user_id AND listing_id = :listing_id"),
                              {"user_id": user_id, "listing_id": listing_id})
    except SQLAlchemyError as exc:
        logger.exception("Could not remove saved listing: user_id=%s listing_id=%s", user_id, listing_id)
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.get("/health/db")
def database_health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "database connected"}
    except SQLAlchemyError as exc:
        logger.exception("Database health check failed")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc
