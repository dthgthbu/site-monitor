from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.sites.models import Site
from app.normalization.url import normalize_url


class DuplicateSiteError(Exception):
    pass


def create_site(db: Session, url: str) -> Site:
    normalized_url = normalize_url(url)

    existing_site = db.scalar(
        select(Site).where(Site.url == normalized_url)
    )

    if existing_site:
        raise DuplicateSiteError("This site already exists")

    site = Site(url=normalized_url)

    db.add(site)

    try:
        db.commit()
        db.refresh(site)
    except IntegrityError as error:
        db.rollback()
        raise DuplicateSiteError("This site already exists") from error

    return site


def get_sites(db: Session) -> list[Site]:
    statement = select(Site).order_by(Site.id)

    return list(db.scalars(statement).all())


def delete_site(db: Session, site_id: int) -> bool:
    site = db.get(Site, site_id)

    if site is None:
        return False

    db.delete(site)
    db.commit()

    return True
