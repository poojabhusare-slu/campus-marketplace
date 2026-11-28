import logging

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.dependencies import get_current_user_id
from app.core.security import create_access_token, hash_password, verify_password
from app.db import engine
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse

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
