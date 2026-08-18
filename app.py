"""
National Management Bot — web edition.

Same game as the original Discord bot, same rules, same commands — just
served as a website with Neon Postgres instead of Discord + a local JSON
file. See README.md for local dev + Render deployment instructions.

Architecture notes (deliberately mirrors the original bot):
- game_state lives in one big in-memory dict (`STATE`), exactly like the
  bot kept it in `bot.game_state`. It's loaded from Postgres on boot and
  written back on every mutating action plus an autosave loop, so a
  restart never loses more than a few seconds of progress.
- Because state is in-process memory, run this with a SINGLE web worker
  (see Procfile / render.yaml: `gunicorn -w 1`). Postgres is the durable
  copy; the in-memory dict is what every request actually reads/writes,
  same as the original single-process bot.
- Discord roles -> account roles. An Admin assigns role strings to user
  accounts on /admin/users (the exact same role names the bot checked:
  "Admin", "Finance Minister", "Secretary of Defense", "OC Leader", "MP",
  "MP-<State>-<Number>", "President", "Prime Minister", department
  secretary roles like "Defense Secretary", etc).
"""
import atexit
import csv
import io
import os
import threading
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from apscheduler.schedulers.background import BackgroundScheduler
from flask import (
    Flask, render_template, request, redirect, url_for, flash, abort,
    send_file, jsonify
)
from flask_login import (
    login_user, logout_user, login_required, current_user
)

import db
import game_data as gd
import game_logic as gl
import action_catalog as ac
from auth import login_manager, User, hash_password, roles_required

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
login_manager.init_app(app)

STATE = None
STATE_LOCK = threading.RLock()

# Lightweight online-presence tracking (not persisted — purely for gating
# Septarch duels behind "both operators online"). Updated on every
# authenticated request via the before_request hook below.
ONLINE = {}
ONLINE_LOCK = threading.Lock()


def touch_online(username):
    with ONLINE_LOCK:
        ONLINE[username] = datetime.now()


def is_online(username):
    if not username:
        return False
    with ONLINE_LOCK:
        last = ONLINE.get(username)
    if last is None:
        return False
    return (datetime.now() - last).total_seconds() <= gd.ONLINE_THRESHOLD_MINUTES * 60


def boot_state():
    global STATE
    db.init_db()
    default_state = gd.build_default_state()
    loaded = db.load_state()
    if loaded is not None:
        STATE = db.merge_loaded_state(default_state, loaded)
        print("Loaded saved game state from Postgres.")
    else:
        STATE = default_state
        print("No saved game state found; starting a fresh nation.")
    STATE.setdefault("announcements", [])


def save_now():
    with STATE_LOCK:
        db.save_state(STATE)


boot_state()

scheduler = BackgroundScheduler(daemon=True)
scheduler.add_job(save_now, "interval", minutes=5, id="autosave")
scheduler.add_job(lambda: (gl.run_all_daily_ticks(STATE), save_now()), "interval", hours=24, id="daily_ticks")
scheduler.start()
atexit.register(lambda: scheduler.shutdown(wait=False))
atexit.register(save_now)


@app.before_request
def _mark_online():
    if current_user.is_authenticated:
        touch_online(current_user.username)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def render_result(result, redirect_to):
    category = "success" if result.get("ok") else "danger"
    if result.get("message"):
        flash(result["message"], category)
    save_now()
    return redirect(redirect_to)


def back(default_endpoint):
    return request.referrer or url_for(default_endpoint)


# ---------------------------------------------------------------------------
# auth
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Username and password are required.", "danger")
            return redirect(url_for("register"))
        if db.get_user_by_username(username):
            flash("That username is already taken.", "danger")
            return redirect(url_for("register"))

        # First account ever created becomes Admin automatically, so someone
        # can always bootstrap the role system on a fresh deployment.
        roles = ["Admin"] if db.count_users() == 0 else []
        user_id = db.create_user(username, hash_password(password), roles=roles)
        login_user(User(db.get_user_by_id(user_id)))
        flash("Welcome! Account created." + (" You're the first user, so you're Admin." if roles else ""), "success")
        return redirect(url_for("dashboard"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        row = db.get_user_by_username(username)
        if row is None or not User(row).check_password(password):
            flash("Invalid username or password.", "danger")
            return redirect(url_for("login"))
        login_user(User(row))
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def dashboard():
    with STATE_LOCK:
        return render_template(
            "dashboard.html",
            state=STATE,
            protector=gl.protector_view(STATE),
            threats=gl.threats_view(STATE),
            announcements=STATE.get("announcements", [])[:10],
            fmt_money=gl.fmt_money,
        )


@app.route("/help")
@login_required
def help_page():
    return render_template("help.html")


# ---------------------------------------------------------------------------
# Government
# ---------------------------------------------------------------------------

@app.route("/government")
@login_required
def government():
    with STATE_LOCK:
        return render_template("government.html", state=STATE, gov=STATE["government"])


@app.route("/government/check_eligibility", methods=["POST"])
@login_required
@roles_required("Admin")
def check_eligibility():
    username = request.form.get("username", "").strip()
    row = db.get_user_by_username(username)
    if row is None:
        flash(f"No account named '{username}'.", "danger")
        return redirect(back("government"))
    target_roles = db.get_user_roles(row["id"])
    result = gl.check_eligibility(target_roles)
    result["message"] = f"{username}: {result['message']}"
    return render_result(result, back("government"))


# ---------------------------------------------------------------------------
# Septarchs / Wardens
# ---------------------------------------------------------------------------

@app.route("/septarchs")
@login_required
def septarchs_page():
    with STATE_LOCK:
        territory = request.args.get("territory")
        lookup = gl.septarch_info(STATE, territory) if territory else None
        power_lookup = gl.magical_power(STATE, territory) if territory else None
        owners = STATE["septarch_owners"]
        online_map = {name: is_online(owner) for name, owner in owners.items() if owner}
        return render_template(
            "septarchs.html",
            state=STATE,
            territories=gd.ALL_WARDEN_TERRITORIES,
            threats=gl.threats_view(STATE),
            protector=gl.protector_view(STATE),
            lookup=lookup,
            power_lookup=power_lookup,
            selected=territory,
            owners=owners,
            online_map=online_map,
            my_territory=next((n for n, o in owners.items() if o == current_user.username), None),
        )


@app.route("/septarchs/assign_owner", methods=["POST"])
@login_required
@roles_required("Admin")
def do_assign_owner():
    with STATE_LOCK:
        result = gl.assign_septarch_owner(STATE, request.form.get("territory"), request.form.get("username", "").strip())
        return render_result(result, back("septarchs_page"))


@app.route("/septarchs/battle", methods=["POST"])
@login_required
def do_battle():
    with STATE_LOCK:
        result = gl.battle(STATE, current_user.name, request.form.get("territory"), request.form.get("threat"))
        return render_result(result, back("septarchs_page"))


@app.route("/septarchs/rest", methods=["POST"])
@login_required
def do_rest():
    with STATE_LOCK:
        result = gl.rest(STATE, request.form.get("territory"), request.form.get("hours", 8))
        return render_result(result, back("septarchs_page"))


@app.route("/septarchs/challenge", methods=["POST"])
@login_required
def do_challenge():
    with STATE_LOCK:
        territory = request.form.get("territory")
        name, _ = gl._resolve_territory(territory)
        challenger_owner = STATE["septarch_owners"].get(name) if name else None
        challenger_online = is_online(challenger_owner) if challenger_owner else True
        defender = STATE["current_protector"]
        defender_owner = STATE["septarch_owners"].get(defender) if defender else None
        defender_online = is_online(defender_owner) if defender_owner else True
        result = gl.challenge(STATE, territory, challenger_online=challenger_online, defender_online=defender_online)
        return render_result(result, back("septarchs_page"))


@app.route("/septarchs/mp_budget", methods=["POST"])
@login_required
@roles_required("OC Leader")
def do_mp_budget():
    with STATE_LOCK:
        result = gl.mp_budget(STATE, request.form.get("mp_name"), request.form.get("amount", 0), request.form.get("action"))
        return render_result(result, back("septarchs_page"))


@app.route("/septarchs/constituency", methods=["POST"])
@login_required
@roles_required("MP")
def do_constituency():
    with STATE_LOCK:
        result = gl.constituency(STATE, current_user.name, current_user.mp_seat(), request.form.get("action"))
        return render_result(result, back("septarchs_page"))


# ---------------------------------------------------------------------------
# Economy
# ---------------------------------------------------------------------------

@app.route("/economy")
@login_required
def economy_page():
    with STATE_LOCK:
        dept_lookup_name = request.args.get("department")
        dept_lookup = gl.dept_balance(STATE, dept_lookup_name) if dept_lookup_name else None
        report_type = request.args.get("report_type", "economy")
        report_data = gl.report(STATE, report_type)
        leaderboard_type = request.args.get("board", "departments")
        board = gl.leaderboard(STATE, leaderboard_type)
        return render_template(
            "economy.html",
            state=STATE,
            economy=STATE["economy"],
            departments=STATE["departments"],
            loans=gl.loans_list(STATE),
            proposals=sorted(STATE["voting_sessions"].values(), key=lambda p: p["id"], reverse=True),
            audit_log=list(reversed(STATE["audit_log"][-10:])),
            scandals=list(reversed(STATE["scandals"][-10:])),
            usage=gl.usage_stats(STATE),
            dept_lookup=dept_lookup,
            dept_lookup_name=dept_lookup_name,
            report_type=report_type,
            report_data=report_data,
            leaderboard_type=leaderboard_type,
            board=board,
            fmt_money=gl.fmt_money,
        )


@app.route("/economy/allocate_budget", methods=["POST"])
@login_required
@roles_required("Finance Minister")
def do_allocate_budget():
    with STATE_LOCK:
        result = gl.allocate_budget(STATE, request.form.get("department"), request.form.get("amount", 0))
        return render_result(result, back("economy_page"))


@app.route("/economy/request_loan", methods=["POST"])
@login_required
@roles_required("Department Secretary", *gd.DEPT_SECRETARY_ROLES.keys())
def do_request_loan():
    with STATE_LOCK:
        dept = current_user.department(gd.DEPT_SECRETARY_ROLES)
        result = gl.request_loan(STATE, current_user.name, dept, request.form.get("amount", 0), request.form.get("reason", ""))
        return render_result(result, back("economy_page"))


@app.route("/economy/approve_loan", methods=["POST"])
@login_required
@roles_required("Finance Minister")
def do_approve_loan():
    with STATE_LOCK:
        result = gl.approve_loan(STATE, current_user.name, request.form.get("loan_id"), request.form.get("interest_rate", 0))
        return render_result(result, back("economy_page"))


@app.route("/economy/repay_loan", methods=["POST"])
@login_required
def do_repay_loan():
    with STATE_LOCK:
        result = gl.repay_loan(STATE, request.form.get("loan_id"), request.form.get("amount", 0))
        return render_result(result, back("economy_page"))


@app.route("/economy/propose_budget", methods=["POST"])
@login_required
@roles_required("Finance Minister", "Prime Minister", "President")
def do_propose_budget():
    with STATE_LOCK:
        result = gl.propose_budget(STATE, current_user.name, request.form.get("department"),
                                    request.form.get("amount", 0), request.form.get("description", ""))
        return render_result(result, back("economy_page"))


@app.route("/economy/vote_budget", methods=["POST"])
@login_required
@roles_required("MP")
def do_vote_budget():
    with STATE_LOCK:
        result = gl.vote_budget(STATE, current_user.id, None, request.form.get("proposal_id"), request.form.get("vote"))
        return render_result(result, back("economy_page"))


@app.route("/economy/audit", methods=["POST"])
@login_required
@roles_required("Admin", "Finance Minister", "President")
def do_audit():
    with STATE_LOCK:
        result = gl.audit(STATE, current_user.name, request.form.get("department"))
        return render_result(result, back("economy_page"))


@app.route("/economy/scandal", methods=["POST"])
@login_required
@roles_required("Admin")
def do_scandal():
    with STATE_LOCK:
        result = gl.scandal(STATE)
        return render_result(result, back("economy_page"))


@app.route("/economy/trigger_crisis", methods=["POST"])
@login_required
@roles_required("Admin")
def do_trigger_crisis():
    with STATE_LOCK:
        result = gl.trigger_crisis(STATE, current_user.name, request.form.get("type"))
        return render_result(result, back("economy_page"))


@app.route("/economy/award", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister")
def do_award():
    with STATE_LOCK:
        result = gl.award(STATE, current_user.name, request.form.get("recipient_type"),
                           request.form.get("recipient_name"), request.form.get("title"))
        return render_result(result, back("economy_page"))


@app.route("/graph/<graph_type>")
@login_required
def graph(graph_type):
    with STATE_LOCK:
        if graph_type == "departments":
            labels = list(STATE["departments"].keys())
            values = [round(STATE["departments"][d]["budget"] / 1e9, 2) for d in labels]
            ylabel = "Budget (Billions USD)"
        elif graph_type == "threats":
            labels = [t.replace("_", " ").title() for t in STATE["threat_levels"].keys()]
            values = list(STATE["threat_levels"].values())
            ylabel = "Threat Level"
        else:
            labels = ["Army", "Navy", "Air Force"]
            values = [STATE["military"][b]["readiness"] for b in labels]
            ylabel = "Readiness %"
        return render_template("graph.html", graph_type=graph_type, labels=labels, values=values, ylabel=ylabel)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

@app.route("/projects")
@login_required
def projects_page():
    with STATE_LOCK:
        department = request.args.get("department")
        return render_template(
            "projects.html",
            state=STATE,
            projects=gl.project_log(STATE, department),
            departments=STATE["departments"],
            statuses=gd.PROJECT_STATUSES,
            department=department,
            fmt_money=gl.fmt_money,
        )


@app.route("/projects/create", methods=["POST"])
@login_required
@roles_required("Department Secretary", "Finance Minister", *gd.DEPT_SECRETARY_ROLES.keys())
def do_create_project():
    with STATE_LOCK:
        user_dept = current_user.department(gd.DEPT_SECRETARY_ROLES)
        result = gl.create_project(STATE, current_user.name, user_dept, request.form.get("name"),
                                    request.form.get("type"), request.form.get("budget", 0), request.form.get("deadline", 0))
        return render_result(result, back("projects_page"))


@app.route("/projects/update", methods=["POST"])
@login_required
@roles_required("Department Secretary", "Finance Minister", *gd.DEPT_SECRETARY_ROLES.keys())
def do_update_project():
    with STATE_LOCK:
        result = gl.project_update(STATE, current_user.name, request.form.get("project_id"),
                                    request.form.get("status"), request.form.get("notes", ""))
        return render_result(result, back("projects_page"))


@app.route("/projects/delay", methods=["POST"])
@login_required
@roles_required("Department Secretary", "Finance Minister", *gd.DEPT_SECRETARY_ROLES.keys())
def do_delay_project():
    with STATE_LOCK:
        result = gl.delay_project(STATE, current_user.name, request.form.get("project_id"),
                                   request.form.get("extra_cost", 0), request.form.get("reason", ""))
        return render_result(result, back("projects_page"))


@app.route("/projects/rate", methods=["POST"])
@login_required
def do_rate_project():
    with STATE_LOCK:
        result = gl.rate_project(STATE, request.form.get("project_id"), request.form.get("rating", 3))
        return render_result(result, back("projects_page"))


# ---------------------------------------------------------------------------
# Military
# ---------------------------------------------------------------------------

@app.route("/military")
@login_required
def military_page():
    with STATE_LOCK:
        unit_name = request.args.get("unit_name")
        unit_lookup = gl.unit_details_view(STATE, unit_name) if unit_name else None
        base_name = request.args.get("base_name")
        base_lookup = gl.base_info_view(STATE, base_name)
        nation_name = request.args.get("nation_name")
        nation_lookup = gl.nation_info_view(STATE, nation_name) if nation_name else None
        return render_template(
            "military.html",
            state=STATE,
            military=STATE["military"],
            inventory=gl.military_inventory_view(STATE),
            military_units=gd.military_units,
            military_bases_catalog=gd.military_bases_catalog,
            log=gl.military_log_view(STATE),
            unit_lookup=unit_lookup,
            unit_name=unit_name,
            base_lookup=base_lookup,
            base_name=base_name,
            nations=STATE["nations"],
            nation_lookup=nation_lookup,
            nation_name=nation_name,
            fmt_money=gl.fmt_money,
        )


@app.route("/military/create_unit", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_create_unit():
    with STATE_LOCK:
        result = gl.create_unit(STATE, request.form.get("branch"), request.form.get("unit_type"), request.form.get("quantity", 0))
        return render_result(result, back("military_page"))


@app.route("/military/trigger_maintenance", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_trigger_maintenance():
    with STATE_LOCK:
        result = gl.trigger_maintenance(STATE)
        return render_result(result, back("military_page"))


@app.route("/military/trade", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_military_trade():
    with STATE_LOCK:
        result = gl.military_trade(STATE, None, request.form.get("equipment_type"), request.form.get("quantity", 0),
                                    request.form.get("action"), request.form.get("price", 0))
        return render_result(result, back("military_page"))


@app.route("/military/deploy_unit", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_deploy_unit():
    with STATE_LOCK:
        result = gl.deploy_unit(STATE, request.form.get("unit_id"), request.form.get("branch"), request.form.get("mission_type"))
        return render_result(result, back("military_page"))


@app.route("/military/upgrade_unit", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_upgrade_unit():
    with STATE_LOCK:
        result = gl.upgrade_unit(STATE, request.form.get("unit_id"), request.form.get("branch"), request.form.get("upgrade_type"))
        return render_result(result, back("military_page"))


@app.route("/military/unit_status")
@login_required
def unit_status():
    with STATE_LOCK:
        unit_id = request.args.get("unit_id")
        branch = request.args.get("branch")
        result = gl.unit_status_view(STATE, unit_id, branch) if (unit_id and branch) else None
        return render_template("unit_status.html", result=result, unit_id=unit_id, branch=branch)


@app.route("/military/create_base", methods=["POST"])
@login_required
@roles_required("Secretary of Defense")
def do_create_base():
    with STATE_LOCK:
        result = gl.create_base(STATE, request.form.get("base_name"), request.form.get("location"))
        return render_result(result, back("military_page"))


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------

@app.route("/admin")
@login_required
@roles_required("Admin")
def admin_page():
    with STATE_LOCK:
        return render_template(
            "admin.html",
            state=STATE,
            economy=STATE["economy"],
            users=db.list_users_with_roles(),
            assignable_roles=gd.ADMIN_ASSIGNABLE_ROLES + ["President", "Prime Minister"],
        )


@app.route("/admin/set_gdp", methods=["POST"])
@login_required
@roles_required("Admin")
def do_set_gdp():
    with STATE_LOCK:
        result = gl.set_gdp(STATE, request.form.get("amount", 0))
        return render_result(result, back("admin_page"))


@app.route("/admin/edit_economy", methods=["POST"])
@login_required
@roles_required("Admin")
def do_edit_economy():
    with STATE_LOCK:
        result = gl.edit_economy(STATE, request.form.get("indicator"), request.form.get("value", 0))
        return render_result(result, back("admin_page"))


@app.route("/admin/save_now", methods=["POST"])
@login_required
@roles_required("Admin")
def do_save_now():
    save_now()
    flash("Game state saved to Postgres.", "success")
    return redirect(back("admin_page"))


@app.route("/admin/export_csv")
@login_required
@roles_required("Admin")
def export_csv():
    with STATE_LOCK:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Department", "Budget", "Spent", "Remaining", "Efficiency", "Active Projects"])
        for dept, data in STATE["departments"].items():
            writer.writerow([
                dept, f"{data['budget']:.2f}", f"{data['spent']:.2f}",
                f"{data['budget'] - data['spent']:.2f}", data["efficiency"], len(data["projects"]),
            ])
        mem = io.BytesIO(buf.getvalue().encode("utf-8"))
        return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="department_budgets.csv")


@app.route("/admin/users/<int:user_id>/reset_password", methods=["POST"])
@login_required
@roles_required("Admin")
def do_reset_password(user_id):
    new_password = request.form.get("new_password", "")
    if len(new_password) < 6:
        flash("New password must be at least 6 characters.", "danger")
        return redirect(url_for("admin_page"))
    db.set_password(user_id, hash_password(new_password))
    target = db.get_user_by_id(user_id)
    flash(f"Password reset for {target['username']}. Share the new password with them directly.", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/users/<int:user_id>/roles", methods=["POST"])
@login_required
@roles_required("Admin")
def do_manage_roles(user_id):
    action = request.form.get("role_action")
    role = request.form.get("role", "").strip()
    custom_role = request.form.get("custom_role", "").strip()
    role = custom_role or role
    if not role:
        flash("Pick or type a role.", "danger")
        return redirect(url_for("admin_page"))

    if action == "add":
        # Mirror on_member_update: block adding a political role on top of a
        # Septarch/Warden role (or vice versa) rather than silently stripping
        # it later, since there's no live "role changed" event on the web.
        existing = db.get_user_roles(user_id)
        warden_names = list(gd.ALL_WARDEN_TERRITORIES.keys())
        has_political_existing = any(r in gd.POLITICAL_ROLE_NAMES for r in existing)
        has_warden_existing = any(r in warden_names for r in existing)
        adding_political = role in gd.POLITICAL_ROLE_NAMES
        adding_warden = role in warden_names
        if (adding_political and has_warden_existing) or (adding_warden and has_political_existing):
            flash("Septarchs/Wardens cannot simultaneously hold political office. Remove the conflicting role first.", "danger")
            return redirect(url_for("admin_page"))
        db.add_role(user_id, role)
        flash(f"Added role '{role}'.", "success")
    else:
        db.remove_role(user_id, role)
        flash(f"Removed role '{role}'.", "success")
    return redirect(url_for("admin_page"))


@app.route("/admin/government/set", methods=["POST"])
@login_required
@roles_required("Admin")
def do_set_government_office():
    """Admin utility (not in the original bot, but necessary here since
    there's no Discord role-assignment event to populate /government from):
    set who holds President / Prime Minister / OC Leader / Secretary of
    Defense / an MP seat."""
    with STATE_LOCK:
        office = request.form.get("office")
        value = request.form.get("value", "").strip() or None
        gov = STATE["government"]
        if office in ("president", "prime_minister", "oc_leader", "secretary_defense"):
            if office in ("president", "prime_minister") and value:
                can_hold, reason = gl.term_limit_check(STATE, office, value)
                if not can_hold:
                    flash(reason, "danger")
                    return redirect(back("government"))
            gov[office] = value
            if office in ("president", "prime_minister") and value:
                gl.start_term(STATE, office, value)
            flash(f"Set {office.replace('_', ' ').title()} to {value or 'Vacant'}.", "success")
        elif office == "mp":
            state_name = request.form.get("state_name")
            seat = int(request.form.get("seat", 1)) - 1
            if state_name in gov["mps"] and 0 <= seat <= 1:
                gov["mps"][state_name][seat] = value
                flash(f"Set MP-{state_name}-{seat+1} to {value or 'Vacant'}.", "success")
            else:
                flash("Invalid state/seat.", "danger")
        else:
            flash("Unknown office.", "danger")
        save_now()
        return redirect(back("government"))


# ---------------------------------------------------------------------------
# Actions Catalog — 240+ role-gated actions across every department plus
# national leadership, executed through one generic route.
# ---------------------------------------------------------------------------

@app.route("/actions")
@login_required
def actions_page():
    with STATE_LOCK:
        groups = []
        for group_label in ac.catalog_role_groups():
            actions = ac.actions_for_group(group_label)
            unlocked = group_label.startswith("National") or current_user.has_role(group_label)
            groups.append({"label": group_label, "actions": actions, "unlocked": unlocked})
        return render_template("actions.html", groups=groups, departments=STATE["departments"], economy=STATE["economy"], fmt_money=gl.fmt_money)


@app.route("/action/<action_id>", methods=["POST"])
@login_required
def do_catalog_action(action_id):
    action = ac.ACTION_CATALOG_BY_ID.get(action_id)
    if action is None:
        abort(404)
    if not current_user.has_any_role(*action["roles"]):
        abort(403, description=f"You need one of these roles to use this action: {', '.join(action['roles'])}.")
    with STATE_LOCK:
        spend = request.form.get("spend") if action["cost_type"] != "none" else None
        result = gl.execute_catalog_action(STATE, current_user.name, action, spend=spend)
        return render_result(result, back("actions_page"))


@app.route("/profile/action/unrest", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister")
def do_address_unrest():
    with STATE_LOCK:
        result = gl.address_unrest(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


# ---------------------------------------------------------------------------
# Judiciary
# ---------------------------------------------------------------------------

@app.route("/judiciary")
@login_required
def judiciary_page():
    with STATE_LOCK:
        return render_template("judiciary.html", view=gl.judiciary_view(STATE), state=STATE)


@app.route("/judiciary/appoint", methods=["POST"])
@login_required
@roles_required("Admin", "President")
def do_appoint_justice():
    with STATE_LOCK:
        result = gl.appoint_justice(STATE, current_user.name, request.form.get("username", "").strip(),
                                     chief=request.form.get("chief") == "on")
        return render_result(result, back("judiciary_page"))


@app.route("/judiciary/remove", methods=["POST"])
@login_required
@roles_required("Admin", "President")
def do_remove_justice():
    with STATE_LOCK:
        result = gl.remove_justice(STATE, current_user.name, request.form.get("username", "").strip())
        return render_result(result, back("judiciary_page"))


@app.route("/judiciary/file_case", methods=["POST"])
@login_required
def do_file_case():
    with STATE_LOCK:
        result = gl.file_case(
            STATE, current_user.name, request.form.get("title"), request.form.get("description", ""),
            request.form.get("case_type"), respondent=request.form.get("respondent"),
            bill_id=request.form.get("bill_id") or None,
        )
        return render_result(result, back("judiciary_page"))


@app.route("/judiciary/vote", methods=["POST"])
@login_required
@roles_required("Justice")
def do_vote_case():
    with STATE_LOCK:
        result = gl.vote_case(STATE, current_user.name, request.form.get("case_id"), request.form.get("vote"))
        return render_result(result, back("judiciary_page"))


@app.route("/judiciary/close_case", methods=["POST"])
@login_required
@roles_required("Justice", "Admin")
def do_close_case():
    with STATE_LOCK:
        result = gl.close_case(STATE, current_user.name, request.form.get("case_id"))
        return render_result(result, back("judiciary_page"))


# ---------------------------------------------------------------------------
# Legislature — Bills & Impeachment
# ---------------------------------------------------------------------------

@app.route("/legislature")
@login_required
def legislature_page():
    with STATE_LOCK:
        return render_template(
            "legislature.html", state=STATE, bills=gl.bills_view(STATE), impeachments=gl.impeachments_view(STATE),
            templates=gd.BILL_TEMPLATES, term_president=gl.term_status(STATE, "president"),
            term_pm=gl.term_status(STATE, "prime_minister"),
        )


@app.route("/legislature/propose", methods=["POST"])
@login_required
@roles_required("MP", "President", "Prime Minister")
def do_propose_bill():
    with STATE_LOCK:
        result = gl.propose_bill(STATE, current_user.name, request.form.get("template_id"),
                                  custom_title=request.form.get("custom_title") or None,
                                  custom_description=request.form.get("custom_description") or None)
        return render_result(result, back("legislature_page"))


@app.route("/legislature/vote", methods=["POST"])
@login_required
@roles_required("MP")
def do_vote_bill():
    with STATE_LOCK:
        result = gl.vote_bill(STATE, current_user.id, request.form.get("bill_id"), request.form.get("vote"))
        return render_result(result, back("legislature_page"))


@app.route("/legislature/sign", methods=["POST"])
@login_required
@roles_required("President")
def do_sign_bill():
    with STATE_LOCK:
        result = gl.sign_bill(STATE, current_user.name, request.form.get("bill_id"))
        return render_result(result, back("legislature_page"))


@app.route("/legislature/veto", methods=["POST"])
@login_required
@roles_required("President")
def do_veto_bill():
    with STATE_LOCK:
        result = gl.veto_bill(STATE, current_user.name, request.form.get("bill_id"))
        return render_result(result, back("legislature_page"))


@app.route("/legislature/override", methods=["POST"])
@login_required
@roles_required("MP")
def do_override_veto():
    with STATE_LOCK:
        result = gl.override_veto_vote(STATE, current_user.id, request.form.get("bill_id"), request.form.get("vote"))
        return render_result(result, back("legislature_page"))


@app.route("/legislature/impeach", methods=["POST"])
@login_required
@roles_required("MP")
def do_file_impeachment():
    with STATE_LOCK:
        result = gl.file_impeachment(STATE, current_user.name, request.form.get("office"), request.form.get("reason", ""))
        return render_result(result, back("legislature_page"))


@app.route("/legislature/impeach_vote", methods=["POST"])
@login_required
@roles_required("MP")
def do_vote_impeachment():
    with STATE_LOCK:
        result = gl.vote_impeachment(STATE, current_user.id, request.form.get("impeachment_id"), request.form.get("vote"))
        return render_result(result, back("legislature_page"))


# ---------------------------------------------------------------------------
# Civics — Parties, Press, Petitions
# ---------------------------------------------------------------------------

@app.route("/civics")
@login_required
def civics_page():
    with STATE_LOCK:
        return render_template(
            "civics.html", state=STATE, parties=STATE["parties"], articles=STATE["press_articles"][:30],
            petitions=sorted(STATE["petitions"].values(), key=lambda p: p["id"], reverse=True),
            my_party=gl.user_party(STATE, current_user.username),
        )


@app.route("/civics/found_party", methods=["POST"])
@login_required
def do_found_party():
    with STATE_LOCK:
        result = gl.found_party(STATE, current_user.username, request.form.get("party_name", "").strip(), request.form.get("ideology", "").strip())
        return render_result(result, back("civics_page"))


@app.route("/civics/join_party", methods=["POST"])
@login_required
def do_join_party():
    with STATE_LOCK:
        result = gl.join_party(STATE, current_user.username, request.form.get("party_name"))
        return render_result(result, back("civics_page"))


@app.route("/civics/leave_party", methods=["POST"])
@login_required
def do_leave_party():
    with STATE_LOCK:
        result = gl.leave_party(STATE, current_user.username)
        return render_result(result, back("civics_page"))


@app.route("/civics/publish", methods=["POST"])
@login_required
@roles_required("Journalist")
def do_publish_article():
    with STATE_LOCK:
        result = gl.publish_article(STATE, current_user.username, request.form.get("title"), request.form.get("body"), request.form.get("category"))
        return render_result(result, back("civics_page"))


@app.route("/civics/petition/create", methods=["POST"])
@login_required
def do_create_petition():
    with STATE_LOCK:
        result = gl.create_petition(STATE, current_user.username, request.form.get("title"), request.form.get("description", ""), request.form.get("threshold", 100))
        return render_result(result, back("civics_page"))


@app.route("/civics/petition/sign", methods=["POST"])
@login_required
def do_sign_petition():
    with STATE_LOCK:
        result = gl.sign_petition(STATE, current_user.username, request.form.get("petition_id"))
        return render_result(result, back("civics_page"))


# ---------------------------------------------------------------------------
# Elections
# ---------------------------------------------------------------------------

@app.route("/elections")
@login_required
def elections_page():
    with STATE_LOCK:
        return render_template("elections.html", state=STATE, elections=gl.elections_view(STATE), septarchs=gd.septarchs)


@app.route("/elections/create", methods=["POST"])
@login_required
@roles_required("Admin")
def do_create_election():
    with STATE_LOCK:
        candidates = [c.strip() for c in request.form.get("candidates", "").split(",")]
        seat = request.form.get("seat")
        result = gl.create_election(
            STATE, current_user.name, request.form.get("office"), candidates,
            state_name=request.form.get("state_name"), seat=int(seat) if seat else None,
        )
        return render_result(result, back("elections_page"))


@app.route("/elections/npc_split", methods=["POST"])
@login_required
@roles_required("Admin")
def do_set_npc_split():
    with STATE_LOCK:
        election_id = request.form.get("election_id")
        election = STATE["elections"].get(str(int(election_id))) if election_id else None
        if election is None:
            flash("Election not found.", "danger")
            return redirect(back("elections_page"))
        split = {}
        for candidate in election["candidates"]:
            raw = request.form.get(f"pct_{candidate}", "0")
            try:
                split[candidate] = float(raw)
            except ValueError:
                split[candidate] = 0
        result = gl.set_npc_split(STATE, election_id, split)
        return render_result(result, back("elections_page"))


@app.route("/elections/vote", methods=["POST"])
@login_required
def do_vote_election():
    with STATE_LOCK:
        result = gl.cast_vote(STATE, request.form.get("election_id"), current_user.id, request.form.get("candidate"))
        return render_result(result, back("elections_page"))


@app.route("/elections/close", methods=["POST"])
@login_required
@roles_required("Admin")
def do_close_election():
    with STATE_LOCK:
        result = gl.close_election(STATE, current_user.name, request.form.get("election_id"))
        return render_result(result, back("elections_page"))


# ---------------------------------------------------------------------------
# Nation Profile — live stats, coup, war
# ---------------------------------------------------------------------------

@app.route("/profile")
@login_required
def profile_page():
    with STATE_LOCK:
        return render_template(
            "profile.html",
            state=STATE,
            profile=STATE["nation_profile"],
            problems=gd.NATION_PROBLEMS,
            defense=gl.live_defense_summary(STATE),
            economy=STATE["economy"],
            nations=STATE["nations"],
            wars=STATE["wars"],
            interest_groups=STATE["interest_groups"],
            diplomacy=STATE["diplomacy"],
            fmt_money=gl.fmt_money,
        )


@app.route("/profile/edit", methods=["POST"])
@login_required
@roles_required("Admin")
def do_edit_profile():
    with STATE_LOCK:
        result = gl.edit_profile_stat(STATE, request.form.get("section"), request.form.get("key"), request.form.get("value"))
        return render_result(result, back("profile_page"))


@app.route("/profile/coup", methods=["POST"])
@login_required
@roles_required("Admin")
def do_military_coup():
    with STATE_LOCK:
        result = gl.military_coup(STATE, current_user.name)
        return render_result(result, back("profile_page"))


@app.route("/profile/declare_war", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Secretary of Defense")
def do_declare_war():
    with STATE_LOCK:
        result = gl.declare_war(STATE, current_user.name, request.form.get("nation"))
        return render_result(result, back("profile_page"))


@app.route("/profile/resolve_war", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Secretary of Defense")
def do_resolve_war():
    with STATE_LOCK:
        result = gl.resolve_war(STATE, current_user.name, request.form.get("nation"), request.form.get("outcome", "peace"))
        return render_result(result, back("profile_page"))


# --- Department Secretary actions (spend dept budget, move live stats) ---

@app.route("/profile/action/health", methods=["POST"])
@login_required
@roles_required("Healthcare Secretary")
def do_public_health_initiative():
    with STATE_LOCK:
        result = gl.public_health_initiative(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/education", methods=["POST"])
@login_required
@roles_required("Education Secretary")
def do_education_reform():
    with STATE_LOCK:
        result = gl.education_reform(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/infrastructure", methods=["POST"])
@login_required
@roles_required("Infrastructure Secretary")
def do_infrastructure_upgrade():
    with STATE_LOCK:
        result = gl.infrastructure_upgrade(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/housing", methods=["POST"])
@login_required
@roles_required("Infrastructure Secretary")
def do_housing_development():
    with STATE_LOCK:
        result = gl.housing_development(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/energy", methods=["POST"])
@login_required
@roles_required("Energy Secretary")
def do_renewable_energy():
    with STATE_LOCK:
        result = gl.renewable_energy_investment(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/agriculture", methods=["POST"])
@login_required
@roles_required("Agriculture Secretary")
def do_food_security():
    with STATE_LOCK:
        result = gl.food_security_program(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


# --- National-level actions (President/PM/Finance Minister/Admin, treasury-funded) ---

@app.route("/profile/action/crackdown", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister")
def do_anti_corruption_crackdown():
    with STATE_LOCK:
        result = gl.anti_corruption_crackdown(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/disaster_strike", methods=["POST"])
@login_required
@roles_required("Admin")
def do_natural_disaster():
    with STATE_LOCK:
        result = gl.natural_disaster_strike(STATE)
        return render_result(result, back("profile_page"))


@app.route("/profile/action/disaster_relief", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister", "Department Secretary", *gd.DEPT_SECRETARY_ROLES.keys())
def do_disaster_relief():
    with STATE_LOCK:
        result = gl.disaster_relief(STATE, current_user.name, request.form.get("spend", 0))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/trade_deal", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister", "Finance Minister")
def do_trade_deal():
    with STATE_LOCK:
        result = gl.trade_deal(STATE, current_user.name, request.form.get("nation"))
        return render_result(result, back("profile_page"))


@app.route("/profile/action/foreign_aid", methods=["POST"])
@login_required
@roles_required("Admin", "President", "Prime Minister")
def do_foreign_aid():
    with STATE_LOCK:
        result = gl.foreign_aid(STATE, current_user.name, request.form.get("nation"))
        return render_result(result, back("profile_page"))


# ---------------------------------------------------------------------------
# error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message=str(e.description or "You don't have the required role for that action.")), 403


@app.errorhandler(401)
def unauthorized(e):
    return redirect(url_for("login"))


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
