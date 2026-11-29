import logging

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.dependencies import get_current_user_id
from app.core.security import create_access_token, hash_password, verify_password
from app.db import engine
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.listings import ListingCreate, ListingUpdate
from app.schemas.reservations import ReservationCreate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("campus_marketplace")

app = FastAPI(title="Campus Marketplace API")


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


@app.get("/listings/{listing_id}")
def get_listing(listing_id: int):
    try:
        with engine.connect() as connection:
            listing = connection.execute(
                text(
                    """
                    SELECT
                        l.id,
                        l.title,
                        l.description,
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
                text("SELECT seller_id FROM listings WHERE id = :listing_id"),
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

@app.get("/health")
def health_check():
    return {"status": "ok"}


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
