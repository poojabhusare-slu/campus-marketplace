import logging

from sqlalchemy import text

from app.db import engine

logger = logging.getLogger("campus_marketplace.recommendations")


def recommend_listings(user_id: int, limit: int = 5) -> list[dict]:
    """Rank available inventory by TF-IDF similarity to a user's viewed items."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    with engine.connect() as connection:
        history = connection.execute(
            text("""SELECT l.title, l.description FROM user_views v
                   JOIN listings l ON l.id = v.listing_id
                   WHERE v.user_id = :user_id ORDER BY v.viewed_at DESC"""),
            {"user_id": user_id},
        ).mappings().all()
        candidates = connection.execute(
            text("""SELECT l.id, l.title, l.description, l.image_url, l.item_condition, l.price,
                          l.quantity, l.category_id, c.name AS category_name,
                          l.seller_id, u.name AS seller_name, l.created_at
                   FROM listings l JOIN categories c ON c.id = l.category_id
                   JOIN users u ON u.id = l.seller_id
                   WHERE l.status = 'active' AND l.quantity > 0
                     AND l.seller_id <> :user_id
                     AND NOT EXISTS (SELECT 1 FROM user_views v
                                     WHERE v.user_id = :user_id AND v.listing_id = l.id)
                   ORDER BY l.created_at DESC, l.id DESC LIMIT 1000"""),
            {"user_id": user_id},
        ).mappings().all()

    if not candidates:
        return []
    result = [dict(row) for row in candidates]
    if not history:
        for row in result[:limit]:
            row.update(recommendation_score=0.0, recommendation_reason="recent")
        return result[:limit]

    viewed_text = [f"{row['title']} {row['description']}" for row in history]
    candidate_text = [f"{row['title']} {row['description']}" for row in result]
    try:
        vectorizer = TfidfVectorizer(stop_words="english")
        matrix = vectorizer.fit_transform(viewed_text + candidate_text)
        similarities = cosine_similarity(matrix[len(viewed_text):], matrix[:len(viewed_text)]).mean(axis=1)
    except ValueError:
        similarities = [0.0] * len(result)
    ranked = sorted(zip(result, similarities.tolist()), key=lambda pair: (-pair[1], -pair[0]["id"]))
    recommendations = []
    for row, score in ranked[:limit]:
        row.update(recommendation_score=round(float(score), 6), recommendation_reason="similar_to_viewed")
        recommendations.append(row)
    logger.info("Generated recommendations: user_id=%s count=%s", user_id, len(recommendations))
    return recommendations
