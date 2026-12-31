"""
Orchestratore e registry sostituibile per i Consigliati Libri (v15.10.0 Blocco 3).

Espone una singola interfaccia (`get_recommendation_provider`) per:
- `"vita"` (predefinito): Motore di Vita (saga -> autore -> genere, zero Big Book, zero scritture DB)
- `"big_book"` (on-demand): Big Book API su click "Altri libri simili" con `no-store` e fallback Vita
- pronto per un futuro provider `"ai"` senza cambiare router né schermate.
"""
from __future__ import annotations

from typing import Dict, Optional

from sqlalchemy.orm import Session

from backend.domains.trackers.book_bigbook_recs_provider import (
    BigBookOnDemandRecommendationProvider,
)
from backend.domains.trackers.book_recs_provider_base import (
    BookRecommendationContext,
    BookRecommendationProvider,
    BookWorkRecommendationsResponse,
)
from backend.domains.trackers.book_vita_recs_provider import VitaBookRecommendationProvider

_PROVIDER_REGISTRY: Dict[str, BookRecommendationProvider] = {
    "vita": VitaBookRecommendationProvider(),
    "big_book": BigBookOnDemandRecommendationProvider(),
}


def register_recommendation_provider(provider: BookRecommendationProvider) -> None:
    """Consente di registrare nuovi provider (es. futuro AI) dietro l'interfaccia comune."""
    _PROVIDER_REGISTRY[provider.provider_id] = provider


def get_recommendation_provider(provider_id: str = "vita") -> BookRecommendationProvider:
    return _PROVIDER_REGISTRY.get(provider_id, _PROVIDER_REGISTRY["vita"])


async def get_work_recommendations_default(
    db: Optional[Session],
    *,
    user_id: int,
    work_id: int,
    limit: int = 6,
    include_external: bool = True,
    use_persistent_db: bool = True,
) -> BookWorkRecommendationsResponse:
    """Motore predefinito di Vita (ZERO chiamate Big Book, ZERO scritture tabelle Libri)."""
    provider = get_recommendation_provider("vita")
    return await provider.recommend(
        BookRecommendationContext(
            user_id=user_id,
            work_id=work_id,
            limit=limit,
            include_external=include_external,
            db=db,
            use_persistent_db=use_persistent_db,
        )
    )


async def get_preview_recommendations_default(
    db: Optional[Session],
    *,
    user_id: int,
    title: str,
    original_title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    genres: Optional[str] = None,
    openlibrary_work_id: Optional[str] = None,
    limit: int = 6,
    include_external: bool = True,
    use_persistent_db: bool = True,
) -> BookWorkRecommendationsResponse:
    """Motore predefinito di Vita per libri in anteprima (ZERO scritture DB, ZERO Big Book)."""
    provider = VitaBookRecommendationProvider()
    return await provider.recommend_for_preview(
        db=db,
        user_id=user_id,
        title=title,
        original_title=original_title,
        authors=authors or [],
        genres=genres,
        openlibrary_work_id=openlibrary_work_id,
        limit=limit,
        include_external=include_external,
        use_persistent_db=use_persistent_db,
    )


async def get_work_similar_live_bigbook(
    db: Optional[Session],
    *,
    user_id: int,
    work_id: int,
    limit: int = 12,
    include_external_fallback: bool = True,
    use_persistent_db: bool = True,
    provider_override: Optional[BookRecommendationProvider] = None,
) -> BookWorkRecommendationsResponse:
    """Chiamata on-demand Big Book (SOLO su azione utente "Altri libri simili", `no-store`, fallback Vita)."""
    provider = provider_override or get_recommendation_provider("big_book")
    return await provider.recommend(
        BookRecommendationContext(
            user_id=user_id,
            work_id=work_id,
            limit=limit,
            include_external=include_external_fallback,
            db=db,
            use_persistent_db=use_persistent_db,
        )
    )
