
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.sites.models import Site
from app.users.models import User
from app.normalization.url import normalize_url


class DuplicateSiteError(Exception):
    pass


def create_site(db: Session, url: str, user: User) -> Site:
    normalized_url = normalize_url(url)

    site = db.scalar(
        select(Site).where(Site.url == normalized_url)
    )

    if site is None:
        site = Site(url=normalized_url)
        db.add(site)
        db.flush()

    if any(existing_user.id == user.id for existing_user in site.users):
        raise DuplicateSiteError("You have already added this site")

    site.users.append(user)

    try:
        db.commit()
        db.refresh(site)
    except IntegrityError as error:
        db.rollback()
        raise DuplicateSiteError("This site is already added") from error

    return site


def get_sites(db: Session, user: User) -> list[Site]:
    statement = (
        select(Site)
        .join(Site.users)
        .where(User.id == user.id)
        .order_by(Site.id)
    )
    return list(db.scalars(statement).all())



def delete_site(db: Session, site_id: int, user: User) -> tuple[bool, bool]:
    site = db.scalar(
        select(Site)
        .join(Site.users)
        .where(
            Site.id == site_id,
            User.id == user.id,
        )
    )

    if site is None:
        return False, False

    site.users.remove(user)

    site_deleted = not site.users

    if site_deleted:
        db.delete(site)

    db.commit()

    return True, site_deleted
