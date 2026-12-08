"""
Service del dominio Categories.
Gestisce categorie completamente user-scoped.
"""
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.domains.categories import repository as repo
from backend.domains.categories import schemas
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.users.models import User


from backend.core.csv_seed_loader import load_seed_user_categories


def seed_default_user_categories_for_user(db: Session, user_id: int) -> None:
    """
    Inserisce le categorie di default per il nuovo utente leggendole da user_categories.csv.
    La funzione è idempotente: se richiamata più volte non duplica le categorie.
    """
    templates = load_seed_user_categories()
    repo.bulk_create_user_categories_if_missing(db, user_id, templates)


def _to_response(user_category: UserCategory) -> schemas.CategoryResponse:
    return schemas.CategoryResponse(
        id=user_category.id,
        category_name=user_category.category_name,
        colore=user_category.colore,
        user_id=user_category.user_id,
        genre=user_category.genre,
    )


def create_category(
    db: Session,
    current_user: User,
    data: schemas.CategoryCreate,
) -> schemas.CategoryResponse:
    # TAG (5), MOOD (4) e MEDIA_TAG (6) sono indipendenti: controllano duplicati solo dentro il loro genre.
    # TASKS (1), EVENTS (2), COMMON (3) condividono lo stesso namespace.
    isolated_genres = (CategoryGenre.TAG, CategoryGenre.MOOD, CategoryGenre.MEDIA_TAG)
    if data.genre in isolated_genres:
        # Cerca duplicati solo nello stesso genre
        existing = repo.get_user_category_by_name(db, data.category_name, current_user.id, genre=data.genre)
    else:
        # Per genre 1/2/3: cerca se il nome esiste già tra 1, 2 o 3
        existing = repo.get_user_category_by_name(db, data.category_name, current_user.id)
        # Ignora match con genre isolati (4, 5, 6)
        if existing and existing.genre in isolated_genres:
            existing = None
    if existing:
        # Se la categoria esiste già come TASKS e viene richiesta per EVENTS o COMMON,
        # oppure esiste come EVENTS e viene richiesta per TASKS o COMMON:
        # promuoviamo automaticamente la categoria a COMMON (3)!
        is_task_to_event = existing.genre == CategoryGenre.TASKS and data.genre in (CategoryGenre.EVENTS, CategoryGenre.COMMON)
        is_event_to_task = existing.genre == CategoryGenre.EVENTS and data.genre in (CategoryGenre.TASKS, CategoryGenre.COMMON)
        if is_task_to_event or is_event_to_task:
            existing.genre = CategoryGenre.COMMON
            # Preserva il colore originale impostato alla prima creazione; imposta il nuovo solo se assente
            if not existing.colore and data.colore:
                existing.colore = data.colore
            saved = repo.save_user_category(db, existing)
            return _to_response(saved)

        raise HTTPException(status_code=400, detail="Hai già questa categoria salvata.")

    user_category = UserCategory(
        user_id=current_user.id,
        category_name=data.category_name,
        colore=data.colore,
        genre=data.genre,
    )
    saved_user_category = repo.add_user_category(db, user_category)
    return _to_response(saved_user_category)


def list_categories(
    db: Session,
    current_user: User,
    genre: Optional[int] = None,
) -> List[schemas.CategoryResponse]:
    user_categories = repo.list_for_user(db, current_user.id, genre)
    return [_to_response(user_category) for user_category in user_categories]


def get_category(
    db: Session,
    current_user: User,
    category_id: int,
) -> schemas.CategoryResponse:
    user_category = repo.get_user_category(db, category_id, current_user.id)
    if not user_category:
        raise HTTPException(status_code=404, detail="Categoria non trovata")

    return _to_response(user_category)


def update_category(
    db: Session,
    current_user: User,
    category_id: int,
    data: schemas.CategoryUpdate,
) -> schemas.CategoryResponse:
    user_category = repo.get_user_category(db, category_id, current_user.id)
    if not user_category:
        raise HTTPException(status_code=404, detail="Categoria non trovata")

    update_data = data.model_dump(exclude_unset=True)

    if "category_name" in update_data and update_data["category_name"] != user_category.category_name:
        isolated_genres = (CategoryGenre.TAG, CategoryGenre.MOOD, CategoryGenre.MEDIA_TAG)
        target_genre = update_data.get("genre", user_category.genre)
        if target_genre in isolated_genres:
            existing = repo.get_user_category_by_name(
                db, update_data["category_name"], current_user.id, genre=target_genre
            )
        else:
            existing = repo.get_user_category_by_name(db, update_data["category_name"], current_user.id)
            if existing and existing.genre in isolated_genres:
                existing = None
        if existing and existing.id != user_category.id:
            raise HTTPException(
                status_code=400,
                detail="Hai già una categoria con questo nome.",
            )
        user_category.category_name = update_data["category_name"]

    if "colore" in update_data:
        user_category.colore = update_data["colore"]

    if "genre" in update_data:
        user_category.genre = update_data["genre"]

    saved_user_category = repo.save_user_category(db, user_category)
    return _to_response(saved_user_category)


def delete_category(
    db: Session,
    current_user: User,
    category_id: int,
) -> None:
    user_category = repo.get_user_category(db, category_id, current_user.id)
    if not user_category:
        raise HTTPException(status_code=404, detail="Categoria non trovata")

    repo.delete_user_category(db, user_category)