import asyncio
import io
import ipaddress
import os
import re
import socket
import time
import uuid
from urllib.parse import urljoin, urlparse
import httpx
from PIL import Image, ImageOps
from fastapi import HTTPException, status

from backend.core.concurrency import run_cpu_in_thread
from backend.core.settings import get_settings
from backend.domains.media.schemas import MediaUploadResponse

MAX_IMAGE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_FETCH_REDIRECTS = 3
MAX_IMAGE_DIMENSION = 960
MAX_AVATAR_DIMENSION = 320
ALLOWED_IMAGE_FORMATS = {"JPEG", "JPG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")


def _sanitize_folder(folder: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "", folder).strip()
    return cleaned if cleaned else "general"


def process_and_save_image(
    file_bytes: bytes,
    original_filename: str = "",
    folder: str = "general",
) -> MediaUploadResponse:
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il file immagine fornito è vuoto.",
        )

    if len(file_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"L'immagine supera la dimensione massima consentita di {MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB.",
        )

    try:
        img = Image.open(io.BytesIO(file_bytes))
        img_format = (img.format or "").upper()
        if img_format not in ALLOWED_IMAGE_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Formato immagine non supportato: {img_format or 'sconosciuto'}. Usa GIF, JPG, PNG o WebP.",
            )

        folder_name = _sanitize_folder(folder)
        settings = get_settings()
        target_dir = os.path.join(settings.upload_dir, folder_name)
        os.makedirs(target_dir, exist_ok=True)

        # 🎬 Se è una GIF (animata o statica), la salviamo as-is senza alterare fotogrammi, colori o timing
        if img_format == "GIF" or getattr(img, "is_animated", False):
            filename = f"{uuid.uuid4().hex[:12]}_{int(time.time())}.gif"
            file_path = os.path.join(target_dir, filename)
            with open(file_path, "wb") as f:
                f.write(file_bytes)

            return MediaUploadResponse(
                url=f"/uploads/{folder_name}/{filename}",
                filename=filename,
                size_bytes=len(file_bytes),
                width=img.width,
                height=img.height,
                content_type="image/gif",
            )

        # 📸 Per foto normali (JPG, PNG, WebP): correggiamo EXIF, ridimensioniamo e convertiamo in WebP
        img = ImageOps.exif_transpose(img)

        max_dim = MAX_AVATAR_DIMENSION if folder_name == "profiles" else MAX_IMAGE_DIMENSION
        webp_quality = 78 if folder_name == "profiles" else 82

        # Ridimensiona proporzionalmente (320px per avatar profilo, 960px per banner/copertine)
        if img.width > max_dim or img.height > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        # Gestione colori e trasparenza per WebP
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            if img.mode != "RGBA":
                img = img.convert("RGBA")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        filename = f"{uuid.uuid4().hex[:12]}_{int(time.time())}.webp"
        file_path = os.path.join(target_dir, filename)

        # Salvataggio ottimizzato in WebP
        img.save(file_path, "WEBP", quality=webp_quality, method=6)

        final_size = os.path.getsize(file_path)
        final_url = f"/uploads/{folder_name}/{filename}"

        return MediaUploadResponse(
            url=final_url,
            filename=filename,
            size_bytes=final_size,
            width=img.width,
            height=img.height,
            content_type="image/webp",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Errore durante l'elaborazione dell'immagine: {str(exc)}",
        ) from exc


def _is_disallowed_ip(raw_ip: str) -> bool:
    """Rifiuta IP privati, loopback, link-local, multicast, riservati o IPv4-mapped non pubblici."""
    ip = ipaddress.ip_address(raw_ip)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _validate_public_http_url_sync(raw_url: str) -> str:
    """Valida che l'URL sia HTTP(S) pubblico e non risolva verso indirizzi locali/LAN (anti-SSRF)."""
    clean_url = raw_url.strip()
    parsed = urlparse(clean_url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="L'URL fornito deve iniziare con http:// o https://",
        )
    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Credenziali incorporate nell'URL non consentite.",
        )
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname or hostname == "localhost" or any(hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Indirizzo di rete locale o interno non consentito.",
        )

    # Controllo diretto se hostname è un letterale IP
    try:
        if _is_disallowed_ip(hostname):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Indirizzo IP privato o locale non consentito.",
            )
        return clean_url
    except ValueError:
        pass

    # Risoluzione DNS e verifica di tutti gli IP restituiti
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossibile risolvere l'host dell'URL fornito.",
        ) from exc

    resolved_ips = {info[4][0] for info in infos if info and info[4]}
    if not resolved_ips or any(_is_disallowed_ip(ip_str) for ip_str in resolved_ips):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="L'URL fornito punta a un indirizzo di rete locale o non pubblico e non è consentito.",
        )
    return clean_url


async def fetch_and_save_image_from_url(
    url: str,
    folder: str = "general",
) -> MediaUploadResponse:
    current_url = await asyncio.to_thread(_validate_public_http_url_sync, url)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36 SmartAgenda/14.0"
        )
    }

    try:
        timeout = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            for _hop in range(MAX_FETCH_REDIRECTS + 1):
                async with client.stream("GET", current_url, headers=headers) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Redirect non valido durante il recupero dell'immagine.",
                            )
                        next_url = urljoin(current_url, location)
                        current_url = await asyncio.to_thread(_validate_public_http_url_sync, next_url)
                        continue

                    if response.status_code != 200:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Impossibile scaricare l'immagine dall'URL fornito (Status {response.status_code}).",
                        )

                    content_type = response.headers.get("content-type", "")
                    if content_type and not (
                        "image" in content_type or "octet-stream" in content_type
                    ):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"L'URL non punta ad un'immagine valida (Content-Type: {content_type}).",
                        )

                    content_length_hdr = response.headers.get("content-length")
                    if content_length_hdr and content_length_hdr.isdigit():
                        if int(content_length_hdr) > MAX_IMAGE_SIZE_BYTES:
                            raise HTTPException(
                                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                detail=f"L'immagine supera la dimensione massima consentita di {MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB.",
                            )

                    chunks: list[bytes] = []
                    total_bytes = 0
                    async for chunk in response.aiter_bytes(chunk_size=65536):
                        total_bytes += len(chunk)
                        if total_bytes > MAX_IMAGE_SIZE_BYTES:
                            raise HTTPException(
                                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                detail=f"L'immagine supera la dimensione massima consentita di {MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB.",
                            )
                        chunks.append(chunk)

                    image_bytes = b"".join(chunks)
                    return await run_cpu_in_thread(
                        process_and_save_image,
                        file_bytes=image_bytes,
                        original_filename=current_url.split("/")[-1].split("?")[0],
                        folder=folder,
                    )

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Troppi reindirizzamenti durante il recupero dell'immagine.",
            )
    except HTTPException:
        raise
    except httpx.RequestError as req_err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Errore di rete durante il recupero dell'immagine: {str(req_err)}",
        ) from req_err
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Errore durante l'elaborazione dell'immagine da URL: {str(exc)}",
        ) from exc
