"""
Repository del dominio Categories.
Categorie completamente user-scoped.
"""
from typing import List, Optional

from sqlalchemy import case
from sqlalchemy.orm import Session

from backend.domains.categories.models import CategoryGenre, UserCategory


def get_user_category_by_name(
    db: Session,
    name: str,
    user_id: int,
    genre: Optional[int] = None,
) -> Optional[UserCategory]:
    """Recupera una categoria utente per nome normalizzato, opzionalmente filtrata per genre."""
    norm = " ".join(name.strip().lower().split())
    q = db.query(UserCategory).filter(
        UserCategory.user_id == user_id,
        UserCategory.category_name == norm,
    )
    if genre is not None:
        q = q.filter(UserCategory.genre == genre)
    return q.first()



def get_user_category(
    db: Session,
    user_category_id: int,
    user_id: int,
) -> Optional[UserCategory]:
    """Recupera una categoria verificando la proprietà dell'utente."""
    return (
        db.query(UserCategory)
        .filter(
            UserCategory.id == user_category_id,
            UserCategory.user_id == user_id,
        )
        .first()
    )


def list_for_user(
    db: Session,
    user_id: int,
    genre: Optional[int] = None,
) -> List[UserCategory]:
    """Elenca le categorie dell'utente ordinate per tipo e nome."""
    query = db.query(UserCategory).filter(UserCategory.user_id == user_id)

    if genre is not None:
        isolated_genres = (
            CategoryGenre.MOOD,
            CategoryGenre.TAG,
            CategoryGenre.MEDIA_TAG,
        )
        if genre in isolated_genres:
            query = query.filter(UserCategory.genre == genre)
        else:
            query = query.filter(
                UserCategory.genre.in_([genre, CategoryGenre.COMMON])
            )

    genre_sort = case(
        (UserCategory.genre == CategoryGenre.COMMON, 0),
        (UserCategory.genre == CategoryGenre.TASKS, 1),
        (UserCategory.genre == CategoryGenre.EVENTS, 2),
        (UserCategory.genre == CategoryGenre.MOOD, 3),
        (UserCategory.genre == CategoryGenre.TAG, 4),
        (UserCategory.genre == CategoryGenre.MEDIA_TAG, 5),
        else_=99,
    )

    return query.order_by(
        genre_sort,
        UserCategory.category_name.asc(),
    ).all()


def add_user_category(db: Session, user_category: UserCategory) -> UserCategory:
    """Aggiunge una nuova categoria utente."""
    db.add(user_category)
    db.commit()
    db.refresh(user_category)
    return user_category


def save_user_category(db: Session, user_category: UserCategory) -> UserCategory:
    """Salva modifiche a una categoria utente."""
    db.commit()
    db.refresh(user_category)
    return user_category


def delete_user_category(db: Session, user_category: UserCategory) -> None:
    """Elimina una categoria utente."""
    db.delete(user_category)
    db.commit()


def bulk_create_user_categories_if_missing(db: Session, user_id: int, templates: List[dict]) -> None:
    """Inserisce le categorie di default per l'utente in modo idempotente."""
    for template in templates:
        existing = get_user_category_by_name(db, template["category_name"], user_id)
        if existing:
            existing.colore = template["colore"]
            existing.genre = template["genre"]
            continue

        obj = UserCategory(
            user_id=user_id,
            category_name=template["category_name"],
            colore=template["colore"],
            genre=template["genre"],
        )
        db.add(obj)

    db.commit()