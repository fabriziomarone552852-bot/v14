"""
Parser HTML e risolutori DB batch per le pagine ComingSoon Cinema.
Estratto da `cinema_service.py` per mantenere i moduli snelli (< 250 righe).
"""
from __future__ import annotations

import html
import re
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.trackers.cinema_schemas import (
    CinemaRoomShowtime,
    CinemaSchedule,
    CinemaScheduleMovie,
    CinemaSummary,
    MovieCinemaShowtimes,
    MovieInCinemaSummary,
)
from backend.domains.trackers.models import TMDBMovie


def extract_times(raw_text: str) -> List[str]:
    """Estrae gli orari formattati (es. '17:25') da stringhe con prezzi o trattini."""
    if not raw_text:
        return []
    matches = re.findall(r"\b([0-2]?[0-9])[.:]([0-5][0-9])\b", raw_text)
    result: List[str] = []
    for h, m in matches:
        formatted = f"{int(h):02d}:{m}"
        if formatted not in result:
            result.append(formatted)
    return result


def resolve_tmdb_ids_for_titles_batch_sync(
    db: Session,
    titles: List[str],
) -> Dict[str, int]:
    """Risolve in un'unica query SQL O(1) tutti i titoli presenti nel catalogo tmdb_movies."""
    cleaned = sorted({t.strip().lower() for t in titles if t and t.strip()})
    if not cleaned:
        return {}
    try:
        rows = db.execute(
            select(func.lower(TMDBMovie.title), TMDBMovie.tmdb_id).where(
                func.lower(TMDBMovie.title).in_(cleaned)
            )
        ).all()
        out: Dict[str, int] = {}
        for norm_title, mid in rows:
            if norm_title and norm_title not in out:
                out[str(norm_title)] = int(mid)
        return out
    except Exception:
        return {}


def parse_province_html(
    content: str,
    province_slug: str,
    province_name: str,
) -> Tuple[List[CinemaSummary], List[MovieInCinemaSummary]]:
    """Estrae l'elenco dei cinema e dei film in sala dalla pagina provinciale ComingSoon."""
    cinema_pattern = re.compile(
        r'<a\s+class="cs-btn\s+secondary\s+tag"\s+href=(?:")?/cinema/([a-z0-9-]+)/([a-z0-9-]+)/(\d+)/(?:")?\s+title="([^"]+)">([^<]+)</a>',
        re.IGNORECASE,
    )
    cinemas: List[CinemaSummary] = []
    seen_cinema_ids = set()
    for prov, cin_slug, cin_id, _title_attr, cin_name in cinema_pattern.findall(content):
        if cin_id in seen_cinema_ids:
            continue
        seen_cinema_ids.add(cin_id)
        cinemas.append(
            CinemaSummary(
                id=cin_id,
                name=html.unescape(cin_name.strip()),
                slug=cin_slug,
                city=province_name,
                province_slug=prov,
                url=f"/cinema/{prov}/{cin_slug}/{cin_id}/",
            )
        )

    movie_cards = re.split(
        r'<div class="header-scheda streaming min no-bg container-fluid pb[ml]">',
        content,
    )
    movies: List[MovieInCinemaSummary] = []
    seen_idfs = set()
    for block in movie_cards[1:]:
        idf_match = re.search(r"idf=(\d+)", block)
        if not idf_match:
            continue
        idf = idf_match.group(1)
        if idf in seen_idfs:
            continue
        seen_idfs.add(idf)

        title_match = re.search(r'class="tit_?olo h1">([^<]+)</a>', block, re.IGNORECASE)
        orig_title_match = re.search(r"class='sottotitolo h3'>\s*\(\s*([^)]+)\s*\)", block)
        poster_match = re.search(r'<img src="([^"]+)" alt="([^"]+)"', block)
        genere_match = re.search(r"<b>Genere:</b>\s*<span>([^<]+)</span>", block)
        durata_match = re.search(r"<b>Durata:</b>\s*<span>([^<]+)</span>", block)
        uscita_match = re.search(r"<b>Uscita al cinema:</b>\s*<span>([^<]+)</span>", block)
        voto_match = re.search(r'data-rating="([^"]+)"', block)

        clean_title = html.unescape(title_match.group(1).strip()) if title_match else "Senza titolo"
        clean_orig = html.unescape(orig_title_match.group(1).strip()) if orig_title_match else None
        poster_url = poster_match.group(1) if poster_match else None
        if poster_url and poster_url.startswith("//"):
            poster_url = f"https:{poster_url}"

        movies.append(
            MovieInCinemaSummary(
                idf=idf,
                title=clean_title,
                original_title=clean_orig,
                poster=poster_url,
                genre=html.unescape(genere_match.group(1).strip()) if genere_match else None,
                duration=html.unescape(durata_match.group(1).strip()) if durata_match else None,
                release_date=html.unescape(uscita_match.group(1).strip()) if uscita_match else None,
                rating=voto_match.group(1) if voto_match else None,
                ticket_search_url=f"/cinema/{province_slug}/?idf={idf}",
                tmdb_id=None,
            )
        )

    return cinemas, movies


def parse_movie_showtimes_html(content: str) -> List[MovieCinemaShowtimes]:
    """Estrae sale e orari odierni di uno specifico film dalla pagina ComingSoon."""
    cinema_boxes = content.split('<div class="cs-box col-xs-12 mbm">')
    results: List[MovieCinemaShowtimes] = []

    for box in cinema_boxes[1:]:
        cin_match = re.search(
            r'<a href="(/cinema/[^/]+/([a-z0-9-]+)/(\d+)/)"[^>]*><div class="h2 titolo">([^<]+)</div></a>',
            box,
        )
        addr_match = re.search(r'<p class="descrizione p-small">([^<]+)</p>', box)
        ticket_match = re.search(r'href="(/cinema/[^/]+/[^/]+/\d+/ticket/\?idf=\d+)"', box)

        rooms: List[CinemaRoomShowtime] = []
        meta_blocks = re.findall(
            r'<div class="meta mbm">(.*?)</div>\s*(?=<div class="meta mbm">|<a class="cs-btn|$)',
            box,
            re.DOTALL,
        )
        for meta in meta_blocks:
            sala_match = re.search(r"<b>(Sala[^<]+)</b>", meta)
            posti_match = re.search(r"<b>Posti</b>\s*([^<]+)", meta)
            orari_match = re.search(r"<b>Orari e prezzi:</b>\s*([^<]+)", meta)

            raw_orari = orari_match.group(1).strip() if orari_match else ""
            rooms.append(
                CinemaRoomShowtime(
                    sala=sala_match.group(1).strip() if sala_match else "Sala standard",
                    posti=posti_match.group(1).strip() if posti_match else None,
                    orari_raw=raw_orari,
                    showtimes=extract_times(raw_orari),
                )
            )

        ticket_url = ticket_match.group(1) if ticket_match else None
        if ticket_url and not ticket_url.startswith("http"):
            ticket_url = f"https://www.comingsoon.it{ticket_url}"

        results.append(
            MovieCinemaShowtimes(
                cinema_id=cin_match.group(3) if cin_match else None,
                cinema_slug=cin_match.group(2) if cin_match else None,
                cinema_name=html.unescape(cin_match.group(4).strip()) if cin_match else "Cinema",
                cinema_url=cin_match.group(1) if cin_match else None,
                address=html.unescape(addr_match.group(1).strip()) if addr_match else None,
                ticket_url=ticket_url,
                rooms=rooms,
            )
        )

    return results


def parse_cinema_schedule_html(
    content: str,
    *,
    cinema_slug: str,
    cinema_id: str,
) -> CinemaSchedule:
    """Estrae contatti e programmazione odierna di un singolo cinema."""
    info_p = re.search(r'<h1 class="h1">([^<]+)</h1>\s*<p>(.*?)</p>', content, re.DOTALL)
    cin_name = (
        html.unescape(info_p.group(1).strip())
        if info_p
        else cinema_slug.replace("-", " ").title()
    )
    cin_body = info_p.group(2) if info_p else ""

    phone_match = re.search(r"telefono:\s*<span>([^<]+)</span>", cin_body)
    email_match = re.search(r"email:\s*<span>([^<]+)</span>", cin_body)
    addr_match = re.search(
        r"<span>([^<]+)</span>\s*-\s*<span>([^<]+)</span>,\s*<span>([^<]+)</span>",
        cin_body,
    )
    full_address = (
        f"{addr_match.group(1)} - {addr_match.group(2)} ({addr_match.group(3)})"
        if addr_match
        else None
    )

    movie_blocks = re.split(
        r'<div class="header-scheda streaming min no-bg container-fluid pb[ml]">',
        content,
    )
    schedule_movies: List[CinemaScheduleMovie] = []
    for block in movie_blocks[1:]:
        idf_match = re.search(r"idf=(\d+)", block)
        title_match = re.search(r'class="tit_?olo h1">([^<]+)</a>', block, re.IGNORECASE)
        poster_match = re.search(r'<img src="([^"]+)" alt="([^"]+)"', block)
        genere_match = re.search(r"<b>Genere:</b>\s*<span>([^<]+)</span>", block)
        durata_match = re.search(r"<b>Durata:</b>\s*<span>([^<]+)</span>", block)
        ticket_match = re.search(r'href="(/cinema/[^/]+/[^/]+/\d+/ticket/\?idf=\d+)"', block)
        sala_match = re.search(
            r'<i class="fx"></i>\s*([^<]+)\s*</span>\s*<span><i class="fx clock"></i>\s*([^<]+)</span>',
            block,
        )

        clean_title = html.unescape(title_match.group(1).strip()) if title_match else "Senza titolo"
        poster_url = poster_match.group(1) if poster_match else None
        if poster_url and poster_url.startswith("//"):
            poster_url = f"https:{poster_url}"

        raw_orari = sala_match.group(2).strip() if sala_match else None
        ticket_url = ticket_match.group(1) if ticket_match else None
        if ticket_url and not ticket_url.startswith("http"):
            ticket_url = f"https://www.comingsoon.it{ticket_url}"

        schedule_movies.append(
            CinemaScheduleMovie(
                idf=idf_match.group(1) if idf_match else None,
                title=clean_title,
                poster=poster_url,
                genre=html.unescape(genere_match.group(1).strip()) if genere_match else None,
                duration=html.unescape(durata_match.group(1).strip()) if durata_match else None,
                sala=sala_match.group(1).strip() if sala_match else None,
                orari=raw_orari,
                showtimes=extract_times(raw_orari or ""),
                ticket_url=ticket_url,
                tmdb_id=None,
            )
        )

    return CinemaSchedule(
        cinema_id=cinema_id,
        cinema_slug=cinema_slug,
        cinema_name=cin_name,
        address=html.unescape(full_address) if full_address else None,
        phone=phone_match.group(1).strip() if phone_match else None,
        email=email_match.group(1).strip() if email_match else None,
        movies=schedule_movies,
    )
