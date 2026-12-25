import asyncio
import getpass
import os

import typer
from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Role, User
from app.db.session import AsyncSessionLocal

cli = typer.Typer()


async def _create_admin(email: str, password: str) -> None:
    async with AsyncSessionLocal() as db:
        existing = await db.scalar(select(User).where(User.email == email))
        if existing is not None:
            typer.echo(f"A user with email {email} already exists.")
            raise typer.Exit(code=1)

        user = User(email=email, hashed_password=hash_password(password), role=Role.ADMIN)
        db.add(user)
        await db.commit()
        typer.echo(f"Admin user {email} created.")


@cli.command()
def create_admin(
    email: str = typer.Option(..., prompt=True),
    password: str = typer.Option(
        None,
        help="Non-interactive use (e.g. scripted setup, containers without a TTY). "
        "Falls back to $ADMIN_PASSWORD, then an interactive getpass prompt.",
    ),
) -> None:
    """Create the first admin user. Run once, outside of any request path."""
    if password is None:
        password = os.environ.get("ADMIN_PASSWORD")
    if password is None:
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            typer.echo("Passwords did not match.")
            raise typer.Exit(code=1)
    if len(password) < 12:
        typer.echo("Password must be at least 12 characters.")
        raise typer.Exit(code=1)

    asyncio.run(_create_admin(email, password))


if __name__ == "__main__":
    cli()
