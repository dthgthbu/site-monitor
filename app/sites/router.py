
import json

from fastapi import APIRouter, Depends, HTTPException, Response, status
from redis import Redis
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.redis import get_redis
from app.sites.schemas import SiteCreate, SiteRead, SiteStatusRead
from app.sites.service import (
    DuplicateSiteError,
    create_site,
    delete_site,
    get_sites,
)
from app.users.dependencies import get_current_user
from app.users.models import User


router = APIRouter(
    prefix="/api/sites",
    tags=["Sites"],
)


@router.post(
    "",
    response_model=SiteRead,
    status_code=status.HTTP_201_CREATED,
)
def add_site(
    data: SiteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return create_site(db, data.url, current_user)
    except DuplicateSiteError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error


@router.get("", response_model=list[SiteStatusRead])
def list_sites(
    db: Session = Depends(get_db),
    redis_client: Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    sites = get_sites(db, current_user)
    result = []

    for site in sites:
        cached_result = redis_client.get(f"site:{site.id}:status")
        monitoring_data = {}

        if cached_result:
            try:
                monitoring_data = json.loads(cached_result)
            except (json.JSONDecodeError, TypeError):
                monitoring_data = {}

        result.append(
            SiteStatusRead(
                id=site.id,
                url=site.url,
                created_at=site.created_at,
                status=monitoring_data.get("status", "unknown"),
                status_code=monitoring_data.get("status_code"),
                response_time_ms=monitoring_data.get("response_time_ms"),
                checked_at=monitoring_data.get("checked_at"),
                error=monitoring_data.get("error"),
            )
        )

    return result



@router.delete(
    "/{site_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_site(
    site_id: int,
    db: Session = Depends(get_db),
    redis_client: Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
):
    found, site_deleted = delete_site(db, site_id, current_user)

    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Site not found",
        )

    if site_deleted:
        redis_client.delete(f"site:{site_id}:status")

    return Response(status_code=status.HTTP_204_NO_CONTENT)
