from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.sites.schemas import SiteCreate, SiteRead
from app.sites.service import (
    DuplicateSiteError,
    create_site,
    delete_site,
    get_sites,
)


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
):
    try:
        return create_site(db, data.url)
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


@router.get("", response_model=list[SiteRead])
def list_sites(db: Session = Depends(get_db)):
    return get_sites(db)


@router.delete(
    "/{site_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_site(
    site_id: int,
    db: Session = Depends(get_db),
):
    if not delete_site(db, site_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Site not found",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
