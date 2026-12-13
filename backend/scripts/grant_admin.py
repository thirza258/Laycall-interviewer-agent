"""Grant or revoke the platform administrator flag for an existing user.

Usage:
    python -m scripts.grant_admin user@example.com
    python -m scripts.grant_admin user@example.com --revoke
"""
import argparse
import asyncio
import sys

from sqlalchemy import select

from app.db.models.identity import User
from app.db.session import AsyncSessionLocal


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args()

    async with AsyncSessionLocal() as db:
        user = (await db.execute(
            select(User).where(User.email == args.email.strip().casefold())
        )).scalar_one_or_none()
        if user is None:
            print(f"No user with email {args.email}", file=sys.stderr)
            return 1
        user.is_admin = not args.revoke
        await db.commit()
        print(f"{user.email}: is_admin={user.is_admin}")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
