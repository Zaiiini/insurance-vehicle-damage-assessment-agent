"""Admin commands.

    python manage.py create-user --email adjuster@insurer.com --name "Sara Khan" --role adjuster
    python manage.py list-users
    python manage.py set-password --email adjuster@insurer.com
    python manage.py assign-claims --email owner@example.com    # give legacy claims (no owner) to a claimant

The password is asked for interactively (or pass --password for scripts).
"""
import argparse
import getpass
import sys

from sqlalchemy import select

import auth
from db.models import ROLE_CLAIMANT, ROLES, Claim, User
from db.session import SessionLocal, init_db


def _password(args) -> str:
    if args.password:
        return args.password
    pw = getpass.getpass("Password: ")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    return pw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--role", choices=ROLES, default=ROLE_CLAIMANT)
    c.add_argument("--password")
    sub.add_parser("list-users")
    s = sub.add_parser("set-password")
    s.add_argument("--email", required=True)
    s.add_argument("--password")
    a = sub.add_parser("assign-claims")
    a.add_argument("--email", required=True)
    args = ap.parse_args()

    init_db()
    db = SessionLocal()
    try:
        if args.cmd == "create-user":
            try:
                u = auth.create_user(db, args.email, args.name, _password(args), args.role)
            except ValueError as e:
                sys.exit(str(e))
            db.commit()
            print(f"Created {u.role} {u.email}")
        elif args.cmd == "list-users":
            for u in db.scalars(select(User).order_by(User.role, User.email)):
                print(f"{u.role:9} {u.email:40} {u.name}{'' if u.is_active else '  (disabled)'}")
        elif args.cmd == "set-password":
            u = db.scalars(select(User).where(User.email == auth.normalize_email(args.email))).first()
            if u is None:
                sys.exit("No such user")
            pw = _password(args)
            if len(pw) < auth.MIN_PASSWORD:
                sys.exit(f"Password must be at least {auth.MIN_PASSWORD} characters")
            u.password_hash = auth.hash_password(pw)
            db.commit()
            print("Password updated")
        elif args.cmd == "assign-claims":
            u = db.scalars(select(User).where(User.email == auth.normalize_email(args.email))).first()
            if u is None or u.role != ROLE_CLAIMANT:
                sys.exit("No claimant with that email")
            claims = db.scalars(select(Claim).where(Claim.owner_id.is_(None))).all()
            for cl in claims:
                cl.owner_id = u.id
            db.commit()
            print(f"Assigned {len(claims)} claim(s) to {u.email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
