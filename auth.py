"""Auth: replaces Discord's identity + role system with normal accounts.

Any logged-in user can view read-only pages (like anyone in a Discord
server can run informational slash commands). Mutating commands that were
role-gated in the bot (`@app_commands.checks.has_role(...)`) are gated the
same way here via `roles_required`, checked against roles an Admin has
assigned the account on the /admin/users page.
"""
from functools import wraps

from flask import abort
from flask_login import LoginManager, UserMixin, current_user
from werkzeug.security import check_password_hash, generate_password_hash

import db

login_manager = LoginManager()
login_manager.login_view = "login"


class User(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.username = row["username"]
        self.password_hash = row["password_hash"]
        self._roles = None

    @property
    def roles(self):
        if self._roles is None:
            self._roles = db.get_user_roles(self.id)
        return self._roles

    @property
    def name(self):
        """Mirrors interaction.user.name from the Discord version."""
        return self.username

    def has_role(self, role_name: str) -> bool:
        return role_name in self.roles

    def has_any_role(self, *role_names) -> bool:
        return any(r in self.roles for r in role_names)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def mp_seat(self):
        """First role matching MP-<State>-<Number>, mirroring the bot's role scan."""
        for r in self.roles:
            if r.startswith("MP-"):
                return r
        return None

    def department(self, dept_secretary_roles: dict):
        for role_name, dept in dept_secretary_roles.items():
            if role_name in self.roles:
                return dept
        return None


@login_manager.user_loader
def load_user(user_id):
    row = db.get_user_by_id(int(user_id))
    if row is None:
        return None
    return User(row)


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def roles_required(*role_names):
    """Equivalent of @app_commands.checks.has_any_role(...) from the bot."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if not current_user.has_any_role(*role_names):
                abort(403, description=f"You don't have the required role ({', '.join(role_names)}) to use this command.")
            return view(*args, **kwargs)
        return wrapped
    return decorator
