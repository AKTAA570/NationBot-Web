"""
Game logic ported from cogs/*.py in the original Discord bot.

Each function here is the direct equivalent of one slash command. Discord
`interaction.response.send_message(embed=...)` calls become plain
`{"ok": bool, "message": str, ...}` dicts that the Flask routes render into
HTML. Role checks that used to be `@app_commands.checks.has_role(...)`
decorators now live in Flask routes via `auth.roles_required(...)`, so the
functions below assume the caller is already authorized and just need the
acting user's display name (and sometimes their roles) for record-keeping.

Background loops (threat_escalation, economic_update, military_maintenance,
magical_evolution_update) that used to post to a Discord announcement
channel now append to state["announcements"] instead, which the dashboard
displays as a live feed.
"""
import random
import re
from datetime import datetime, timedelta

import game_data as gd

from game_data import (
    Branch, Department, DEPT_SECRETARY_ROLES, ThreatType,
    septarchs, territories, ALL_WARDEN_TERRITORIES, threat_types,
    military_units, military_bases_catalog, BASE_TYPE_TO_BRANCH, BRANCH_TO_BASE_LIST_KEY,
    CRISIS_TEMPLATES, AUDIT_FINDINGS, SCANDAL_TEMPLATES, PROJECT_STATUSES,
    REST_ENERGY_PER_HOUR, BATTLE_ENERGY_COST, CHALLENGE_COOLDOWN_HOURS, RELATIONSHIP_LADDER,
)


def fmt_money(amount) -> str:
    try:
        return f"${amount:,.2f}"
    except (TypeError, ValueError):
        return f"${amount}"


def ok(message, **extra):
    return {"ok": True, "message": message, **extra}


def err(message, **extra):
    return {"ok": False, "message": message, **extra}


def announce(state, text):
    state.setdefault("announcements", [])
    state["announcements"].insert(0, {"text": text, "timestamp": datetime.now()})
    state["announcements"] = state["announcements"][:50]


def can_hold_office(political_roles, warden_roles) -> bool:
    """Mirrors utils.can_hold_office: a user can't hold both a political role
    (President/PM/MP/OC Leader/Secretary of Defense) and a Septarch/Warden role."""
    has_political = len(political_roles) > 0
    has_warden = len(warden_roles) > 0
    return not (has_political and has_warden)


def _resolve_territory(name: str):
    if not name:
        return None, None
    name_cap = name.strip().title()
    if name_cap in septarchs:
        return name_cap, septarchs[name_cap]
    if name_cap in territories:
        return name_cap, territories[name_cap]
    return None, None


# ---------------------------------------------------------------------------
# Government (cogs/government.py)
# ---------------------------------------------------------------------------

def get_government_view(state):
    return state["government"]


def check_eligibility(target_roles: list):
    from game_data import POLITICAL_ROLE_NAMES
    warden_names = list(ALL_WARDEN_TERRITORIES.keys())
    political = [r for r in target_roles if r in POLITICAL_ROLE_NAMES]
    warden = [r for r in target_roles if r in warden_names]
    eligible = can_hold_office(political, warden)
    if eligible:
        return ok("Eligible to hold political office.")
    return err("NOT eligible to hold political office (holds a Septarch/Warden role).")


# ---------------------------------------------------------------------------
# Septarchs (cogs/septarchs.py)
# ---------------------------------------------------------------------------

def septarch_info(state, territory):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Unknown territory: {territory}. Available: {', '.join(ALL_WARDEN_TERRITORIES.keys())}")
    status = state["septarch_status"][name]
    evolution = state["magical_evolution"][name]
    return ok("", name=name, info=info, status=status, evolution=evolution)


def magical_power(state, territory):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Territory '{territory}' not found!")
    evolution = state["magical_evolution"][name]
    next_level = evolution["power_level"] + 1 if evolution["power_level"] < 10 else 10
    return ok("", name=name, info=info, evolution=evolution, next_level=next_level)


def threats_view(state):
    return [(key, level, threat_types[key]) for key, level in state["threat_levels"].items()]


def assign_septarch_owner(state, territory, username):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Unknown territory: {territory}. Available: {', '.join(ALL_WARDEN_TERRITORIES.keys())}")
    state["septarch_owners"][name] = username or None
    if username:
        return ok(f"{username} now operates {info['title']}.")
    return ok(f"{info['title']} is now unowned/NPC-controlled.")


def battle(state, actor_name, territory, threat_key):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Unknown territory: {territory}. Available: {', '.join(ALL_WARDEN_TERRITORIES.keys())}")
    if threat_key not in threat_types:
        return err(f"Unknown threat type: {threat_key}")

    status = state["septarch_status"][name]
    if not status["active"]:
        return err(f"{info['title']} is currently inactive and cannot battle!")
    if status["energy"] < BATTLE_ENERGY_COST:
        return err(f"{info['title']} doesn't have enough energy to battle ({status['energy']}%, needs {BATTLE_ENERGY_COST}%). Rest first.")

    threat_info = threat_types[threat_key]
    evolution = state["magical_evolution"][name]

    base_roll = random.randint(30, 70)
    specialty_bonus = 25 if any(s in threat_info["vulnerabilities"] for s in info["specialty"]) else 0
    resistance_penalty = 20 if any(s in threat_info["resistances"] for s in info["specialty"]) else 0
    power_bonus = evolution["power_level"] * 2
    effectiveness = max(0, min(100, base_roll + specialty_bonus - resistance_penalty + power_bonus))

    threat_reduction = int(effectiveness / 100 * random.randint(15, 30))
    old_level = state["threat_levels"][threat_key]
    state["threat_levels"][threat_key] = max(0, old_level - threat_reduction)

    status["energy"] = max(0, status["energy"] - BATTLE_ENERGY_COST)
    damage_taken = random.randint(5, 15) if resistance_penalty else random.randint(0, 8)
    status["health"] = max(0, status["health"] - damage_taken)
    if status["health"] <= 0:
        status["active"] = False

    evolution["experience"] += 10 if specialty_bonus else 3

    msg = (
        f"{info['title']} battles {threat_info['name']}! Effectiveness {effectiveness}%. "
        f"Threat level {old_level} → {state['threat_levels'][threat_key]}. Damage taken: {damage_taken}%."
    )
    if not status["active"]:
        msg += " Incapacitated! Needs rest before acting again."
    return ok(msg, effectiveness=effectiveness, status=status)


def rest(state, territory, hours=8):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Unknown territory: {territory}. Available: {', '.join(ALL_WARDEN_TERRITORIES.keys())}")

    hours = max(1, min(int(hours), 168))
    status = state["septarch_status"][name]
    energy_gain = min(100 - status["energy"], hours * REST_ENERGY_PER_HOUR)
    health_gain = min(100 - status["health"], hours * 2)
    status["energy"] = min(100, status["energy"] + energy_gain)
    status["health"] = min(100, status["health"] + health_gain)
    if status["health"] > 0:
        status["active"] = True

    msg = f"{info['title']} rests for {hours} hours. Energy +{energy_gain} → {status['energy']}% | Health +{health_gain} → {status['health']}%"
    if status["active"]:
        msg += " Back to active duty!"
    return ok(msg)


def challenge(state, territory, challenger_online=True, defender_online=True):
    name, info = _resolve_territory(territory)
    if info is None:
        return err(f"Unknown territory: {territory}. Available: {', '.join(ALL_WARDEN_TERRITORIES.keys())}")

    status = state["septarch_status"][name]
    if not status["active"]:
        return err(f"{info['title']} is incapacitated and cannot challenge!")

    now = datetime.now()
    last_change = state["last_protector_change"]
    hours_since = (now - last_change).total_seconds() / 3600
    if hours_since < CHALLENGE_COOLDOWN_HOURS and state["current_protector"] is not None:
        remaining = CHALLENGE_COOLDOWN_HOURS - hours_since
        return err(f"A challenge cannot be made yet. Try again in {remaining:.1f} hours.")

    current_protector = state["current_protector"]
    defender_owned = current_protector is not None and state["septarch_owners"].get(current_protector)
    if defender_owned:
        # It's someone's Septarch — you can't force a duel on them unless
        # both operators are online at the same time.
        if not (challenger_online and defender_online):
            defender_title = ALL_WARDEN_TERRITORIES[current_protector]["title"]
            return err(
                f"{defender_title} is operated by another player and currently offline. "
                f"A challenge can only happen when both operators are online at the same time."
            )

    evolution = state["magical_evolution"][name]
    challenger_score = evolution["power_level"] * 10 + status["energy"] / 5 + random.randint(0, 30)

    if current_protector is None:
        result = "won"
    else:
        defender_evolution = state["magical_evolution"].get(current_protector)
        defender_status = state["septarch_status"].get(current_protector)
        if defender_evolution is None or defender_status is None:
            result = "won"
        else:
            defender_score = defender_evolution["power_level"] * 10 + defender_status["energy"] / 5 + random.randint(0, 30)
            result = "won" if challenger_score > defender_score else "lost"

    state["challenge_history"].append({
        "challenger": name, "previous_protector": current_protector,
        "result": result, "timestamp": now,
    })

    if result == "won":
        state["current_protector"] = name
        state["last_protector_change"] = now
        return ok(f"{info['title']} has won the challenge and is now the Protector of the realm!")
    else:
        prev_title = ALL_WARDEN_TERRITORIES[current_protector]["title"]
        return err(f"{info['title']} challenged for Protector status but was defeated. {prev_title} remains Protector.")


def protector_view(state):
    current = state["current_protector"]
    if current is None:
        return None
    info = ALL_WARDEN_TERRITORIES[current]
    days_held = (datetime.now() - state["last_protector_change"]).days
    return {"name": current, "info": info, "days_held": days_held}


def mp_budget(state, mp_name, amount, action):
    if mp_name not in state["mp_budgets"]:
        return err("MP not found!")
    amount = float(amount)
    if action == "add":
        state["mp_budgets"][mp_name] += amount
        return ok(f"Added {fmt_money(amount)} to {mp_name}'s budget. New total: {fmt_money(state['mp_budgets'][mp_name])}")
    elif action == "remove":
        if amount > state["mp_budgets"][mp_name]:
            return err("Cannot remove more than the current budget!")
        state["mp_budgets"][mp_name] -= amount
        return ok(f"Removed {fmt_money(amount)} from {mp_name}'s budget. New total: {fmt_money(state['mp_budgets'][mp_name])}")
    else:
        state["mp_budgets"][mp_name] = amount
        return ok(f"Set {mp_name}'s budget to {fmt_money(amount)}")


def constituency(state, actor_name, mp_role, action):
    if not mp_role:
        return err("You have the MP role but no MP-<State>-<Number> role identifying your seat! Ask an Admin to assign one.")

    parts = mp_role.split("-")
    state_name = parts[1] if len(parts) >= 2 else "Unknown"

    if action == "view":
        budget = state["mp_budgets"].get(mp_role, 0)
        data = {"state_name": state_name, "budget": budget}
        if state_name in septarchs:
            data["septarch"] = septarchs[state_name]
        return ok("", **data)

    elif action == "develop":
        budget = state["mp_budgets"].get(mp_role, 0)
        if budget < 1000000:
            return err("Insufficient budget for development projects! Minimum $1,000,000 required.")
        development_cost = min(budget, 5000000)
        state["mp_budgets"][mp_role] -= development_cost
        if state_name in septarchs:
            state["economy"]["gdp"] += development_cost * 2
            return ok(f"Developed {state_name} constituency with {fmt_money(development_cost)}. State economy improved! Remaining budget: {fmt_money(state['mp_budgets'][mp_role])}")
        return ok(f"Developed {state_name} constituency with {fmt_money(development_cost)}. Remaining budget: {fmt_money(state['mp_budgets'][mp_role])}")

    elif action == "represent":
        if state_name in septarchs:
            s = septarchs[state_name]
            return ok(f"Representing {state_name} constituency! The {s['title']} has the power of {s['power']}. Specialties: {', '.join(s['specialty'])}")
        return ok(f"Representing {state_name} constituency!")

    return err("Unknown action.")


# ---------------------------------------------------------------------------
# Economy (cogs/economy.py)
# ---------------------------------------------------------------------------

def set_gdp(state, amount):
    state["economy"]["gdp"] = float(amount)
    return ok(f"GDP set to {fmt_money(amount)}")


def edit_economy(state, indicator, value):
    if indicator not in state["economy"]:
        return err(f"Invalid indicator. Available: {', '.join(state['economy'].keys())}")
    state["economy"][indicator] = float(value)
    return ok(f"{indicator.capitalize()} set to {value}")


def treasury_balance(state):
    return state["economy"]


def allocate_budget(state, department, amount):
    dept = department.capitalize()
    amount = float(amount)
    if dept not in state["departments"]:
        return err(f"Invalid department. Available: {', '.join(state['departments'].keys())}")
    if amount > state["economy"]["treasury"]:
        return err("Insufficient funds in treasury!")
    state["departments"][dept]["budget"] += amount
    state["economy"]["treasury"] -= amount
    return ok(f"Allocated {fmt_money(amount)} to {dept}. New budget: {fmt_money(state['departments'][dept]['budget'])}")


def dept_balance(state, department):
    dept = department.capitalize()
    if dept not in state["departments"]:
        return err(f"Invalid department. Available: {', '.join(state['departments'].keys())}")
    d = state["departments"][dept]
    return ok("", dept=dept, budget=d["budget"], spent=d["spent"], remaining=d["budget"] - d["spent"],
               usage=(d["spent"] / d["budget"] * 100) if d["budget"] else 0)


def request_loan(state, actor_name, department, amount, reason):
    amount = float(amount)
    if amount <= 0:
        return err("Loan amount must be positive.")
    loan_id = state["next_loan_id"]
    state["next_loan_id"] += 1
    loan = {
        "id": loan_id, "department": department or "Unspecified", "requested_by": actor_name,
        "amount": amount, "reason": reason, "status": "Pending", "interest_rate": None,
        "amount_repaid": 0.0, "created_at": datetime.now(),
    }
    state["loans"].append(loan)
    return ok(f"Loan request #{loan_id} for {fmt_money(amount)} ({loan['department']}) submitted. Awaiting Finance Minister approval.")


def approve_loan(state, actor_name, loan_id, interest_rate):
    loan_id = int(loan_id)
    interest_rate = float(interest_rate)
    loan = next((l for l in state["loans"] if l["id"] == loan_id), None)
    if loan is None:
        return err(f"Loan #{loan_id} not found.")
    if loan["status"] != "Pending":
        return err(f"Loan #{loan_id} is already {loan['status']}.")
    if loan["amount"] > state["economy"]["reserves"]:
        return err("Insufficient reserves to fund this loan!")
    loan["status"] = "Approved"
    loan["interest_rate"] = interest_rate
    loan["approved_by"] = actor_name
    loan["approved_at"] = datetime.now()
    state["economy"]["reserves"] -= loan["amount"]
    state["economy"]["treasury"] += loan["amount"]
    state["economy"]["national_debt"] += loan["amount"]
    return ok(f"Loan #{loan_id} approved at {interest_rate}% interest. {fmt_money(loan['amount'])} disbursed to treasury from reserves.")


def repay_loan(state, loan_id, amount):
    loan_id = int(loan_id)
    amount = float(amount)
    loan = next((l for l in state["loans"] if l["id"] == loan_id), None)
    if loan is None:
        return err(f"Loan #{loan_id} not found.")
    if loan["status"] != "Approved":
        return err(f"Loan #{loan_id} is not in a repayable state ({loan['status']}).")

    principal_plus_interest = loan["amount"] * (1 + (loan["interest_rate"] or 0) / 100)
    remaining_owed = principal_plus_interest - loan["amount_repaid"]
    if amount > state["economy"]["treasury"]:
        return err("Insufficient treasury funds for this repayment!")

    repay_amount = min(amount, remaining_owed)
    loan["amount_repaid"] += repay_amount
    principal_share = repay_amount * (loan["amount"] / principal_plus_interest)
    state["economy"]["treasury"] -= repay_amount
    state["economy"]["national_debt"] = max(0, state["economy"]["national_debt"] - principal_share)

    if loan["amount_repaid"] >= principal_plus_interest - 0.01:
        loan["status"] = "Repaid"
        return ok(f"Loan #{loan_id} fully repaid with {fmt_money(repay_amount)}!")
    return ok(f"Repaid {fmt_money(repay_amount)} towards loan #{loan_id}. Remaining owed: {fmt_money(principal_plus_interest - loan['amount_repaid'])}")


def loans_list(state):
    return state["loans"][-15:][::-1]


# ---------------------------------------------------------------------------
# Economy governance (cogs/economy_governance.py)
# ---------------------------------------------------------------------------

def propose_budget(state, actor_name, department, amount, description):
    dept = department.capitalize()
    amount = float(amount)
    if dept not in state["departments"]:
        return err(f"Invalid department. Available: {', '.join(state['departments'].keys())}")
    proposal_id = state["next_proposal_id"]
    state["next_proposal_id"] += 1
    state["voting_sessions"][str(proposal_id)] = {
        "id": proposal_id, "department": dept, "amount": amount, "description": description,
        "proposed_by": actor_name, "votes": {}, "status": "Open", "created_at": datetime.now(),
    }
    return ok(f"Budget Proposal #{proposal_id} opened: {fmt_money(amount)} for {dept}. \"{description}\"")


def vote_budget(state, actor_id, department_ignore, proposal_id, vote):
    proposal_id = str(int(proposal_id))
    session = state["voting_sessions"].get(proposal_id)
    if session is None:
        return err(f"Proposal #{proposal_id} not found.")
    if session["status"] != "Open":
        return err(f"Proposal #{proposal_id} is already {session['status']}.")

    session["votes"][str(actor_id)] = vote
    yes_votes = sum(1 for v in session["votes"].values() if v == "yes")
    no_votes = sum(1 for v in session["votes"].values() if v == "no")
    total_mp_seats = sum(1 for mps in state["government"]["mps"].values() for mp in mps if mp is not None)
    total_mp_seats = max(total_mp_seats, 1)

    msg = f"Vote recorded: {vote.upper()} on Proposal #{proposal_id}. Tally: {yes_votes} yes / {no_votes} no (of {total_mp_seats} seated MPs)"

    if yes_votes + no_votes >= total_mp_seats:
        if yes_votes > no_votes:
            session["status"] = "Passed"
            dept = session["department"]
            state["departments"][dept]["budget"] += session["amount"]
            msg += f" — PASSED ({yes_votes}-{no_votes}). {dept} budget increased by {fmt_money(session['amount'])}."
        else:
            session["status"] = "Rejected"
            msg += f" — REJECTED ({yes_votes}-{no_votes})."
    return ok(msg)


def audit(state, actor_name, department):
    dept = department.capitalize()
    if dept not in state["departments"]:
        return err(f"Invalid department. Available: {', '.join(state['departments'].keys())}")
    d = state["departments"][dept]
    usage_ratio = (d["spent"] / d["budget"]) if d["budget"] else 0

    if usage_ratio > 0.95:
        finding = AUDIT_FINDINGS[2]
    elif usage_ratio > 0.8 and random.random() < 0.3:
        finding = AUDIT_FINDINGS[1]
    elif random.random() < 0.05:
        finding = AUDIT_FINDINGS[3]
    else:
        finding = AUDIT_FINDINGS[0]

    state["audit_log"].append({
        "department": dept, "finding": finding, "usage_ratio": usage_ratio,
        "audited_by": actor_name, "timestamp": datetime.now(),
    })
    return ok(f"Audit of {dept}: usage {usage_ratio*100:.1f}%. Finding: {finding}")


def scandal(state):
    title, stability_hit, affected_stat = random.choice(SCANDAL_TEMPLATES)
    state["economy"][affected_stat] = max(0, state["economy"][affected_stat] - stability_hit)
    state["scandals"].append({"title": title, "stability_impact": stability_hit, "timestamp": datetime.now()})
    return ok(f"SCANDAL: {title}! Economic stability dropped by {stability_hit} points (now {state['economy']['economic_stability']}/100).")


def trigger_crisis(state, actor_name, crisis_type):
    if crisis_type not in CRISIS_TEMPLATES:
        return err("Unknown crisis type.")
    crisis_name, threat_key = CRISIS_TEMPLATES[crisis_type]
    severity = random.randint(15, 35)
    old_level = state["threat_levels"][threat_key]
    state["threat_levels"][threat_key] = min(100, old_level + severity)
    state["crisis_events"].append({
        "name": crisis_name, "threat_type": threat_key, "severity": severity,
        "triggered_by": actor_name, "timestamp": datetime.now(),
    })
    return ok(f"CRISIS TRIGGERED: {crisis_name}! {threat_key.replace('_',' ').title()} threat level rose from {old_level} to {state['threat_levels'][threat_key]}.")


def report(state, report_type, period="current"):
    kind = report_type
    if kind == "economy":
        return {"kind": kind, "period": period, "data": state["economy"]}
    if kind == "military":
        m = state["military"]
        branches = {b: {"units": len(m[b]["units"]), "readiness": m[b]["readiness"]} for b in ["Army", "Navy", "Air Force"]}
        return {"kind": kind, "period": period, "data": branches, "funds": m["funds"]}
    if kind == "departments":
        return {"kind": kind, "period": period, "data": state["departments"]}
    return {"kind": "threats", "period": period, "data": state["threat_levels"]}


def usage_stats(state, department=None):
    depts = [department.capitalize()] if department else list(state["departments"].keys())
    out = []
    for dept in depts:
        if dept not in state["departments"]:
            continue
        d = state["departments"][dept]
        usage_pct = (d["spent"] / d["budget"] * 100) if d["budget"] else 0
        out.append({"dept": dept, "usage_pct": usage_pct, "efficiency": d["efficiency"], "projects": len(d["projects"])})
    return out


def leaderboard(state, board_type):
    board = state["leaderboard"][board_type]
    if board_type == "departments":
        if not board:
            ranked = sorted(state["departments"].items(), key=lambda kv: kv[1]["efficiency"], reverse=True)
            return [{"name": d, "score": v["efficiency"], "unit": "% efficiency"} for d, v in ranked]
        ranked = sorted(board.items(), key=lambda kv: kv[1], reverse=True)
        return [{"name": d, "score": s, "unit": "pts"} for d, s in ranked]
    else:
        ranked = sorted(board.items(), key=lambda kv: kv[1], reverse=True)
        return [{"name": m, "score": s, "unit": "pts"} for m, s in ranked]


def award(state, actor_name, recipient_type, recipient_name, title):
    board = state["leaderboard"][recipient_type]
    board[recipient_name] = board.get(recipient_name, 0) + 10
    key = f"{recipient_type}:{recipient_name}"
    state["achievements"].setdefault(key, [])
    state["achievements"][key].append({"title": title, "awarded_by": actor_name, "timestamp": datetime.now()})
    return ok(f"{recipient_name} has been awarded: \"{title}\"! (+10 leaderboard points)")


# ---------------------------------------------------------------------------
# Projects (cogs/projects.py)
# ---------------------------------------------------------------------------

def _find_project(state, project_id):
    return next((p for p in state["projects"] if p["id"] == int(project_id)), None)


def create_project(state, actor_name, user_dept, name, ptype, budget, deadline):
    budget = float(budget)
    deadline = int(deadline)
    if not user_dept:
        return err("You need a department secretary role to create projects!")
    d = state["departments"][user_dept]
    available = d["budget"] - d["spent"]
    if budget > available:
        return err(f"Department doesn't have enough budget for this project! Available: {fmt_money(available)}")
    if deadline <= 0:
        return err("Deadline must be a positive number of days.")

    project_id = state["next_project_id"]
    state["next_project_id"] += 1
    project = {
        "id": project_id, "name": name, "type": ptype, "department": user_dept, "budget": budget,
        "spent": 0, "deadline": datetime.now() + timedelta(days=deadline), "status": "Planning",
        "created_by": actor_name, "notes": [], "rating": None, "delay_log": [],
    }
    state["projects"].append(project)
    d["spent"] += budget
    d["projects"].append(project_id)
    return ok(f"Project '{name}' created with ID {project_id} and budget {fmt_money(budget)}. Deadline: {project['deadline'].strftime('%Y-%m-%d')}")


def project_update(state, actor_name, project_id, status, notes=""):
    project = _find_project(state, project_id)
    if project is None:
        return err(f"Project #{project_id} not found.")
    old_status = project["status"]
    project["status"] = status
    if notes:
        project["notes"].append({"text": notes, "by": actor_name, "timestamp": datetime.now()})
    return ok(f"Project '{project['name']}' (#{project_id}) updated: {old_status} → {status}" + (f" — {notes}" if notes else ""))


def delay_project(state, actor_name, project_id, extra_cost, reason):
    extra_cost = float(extra_cost)
    project = _find_project(state, project_id)
    if project is None:
        return err(f"Project #{project_id} not found.")
    dept = project["department"]
    d = state["departments"][dept]
    available = d["budget"] - d["spent"]
    if extra_cost > available:
        return err(f"Department doesn't have enough remaining budget to cover this delay cost! Available: {fmt_money(available)}")
    project["budget"] += extra_cost
    project["spent"] += extra_cost
    d["spent"] += extra_cost
    project["deadline"] += timedelta(days=14)
    project["delay_log"].append({"extra_cost": extra_cost, "reason": reason, "by": actor_name, "timestamp": datetime.now()})
    return ok(f"Project '{project['name']}' (#{project_id}) delayed. New deadline: {project['deadline'].strftime('%Y-%m-%d')}. Extra cost: {fmt_money(extra_cost)}")


def project_log(state, department=None):
    projects = state["projects"]
    if department:
        dept = department.capitalize()
        projects = [p for p in projects if p["department"] == dept]
    return projects[-15:][::-1]


def rate_project(state, project_id, rating):
    rating = max(1, min(5, int(rating)))
    project = _find_project(state, project_id)
    if project is None:
        return err(f"Project #{project_id} not found.")
    project["rating"] = rating
    dept = project["department"]
    efficiency_delta = (rating - 3) * 2
    d = state["departments"][dept]
    d["efficiency"] = max(0, min(100, d["efficiency"] + efficiency_delta))
    return ok(f"Project '{project['name']}' (#{project_id}) rated {rating}/5. {dept} efficiency adjusted by {efficiency_delta:+d}.")


# ---------------------------------------------------------------------------
# Military (cogs/military.py)
# ---------------------------------------------------------------------------

def _find_unit(state, unit_id, branch):
    for unit in state["military"][branch]["units"]:
        if unit["id"] == int(unit_id):
            return unit
    return None


def create_unit(state, branch_name, unit_type, quantity):
    quantity = int(quantity)
    if quantity <= 0:
        return err("Quantity must be positive.")
    unit_name, unit_info = None, None
    for name, info in military_units.items():
        if info["type"].lower() == unit_type.lower() and info["branch"] == branch_name:
            unit_name, unit_info = name, info
            break
    if unit_info is None:
        available_types = sorted({info["type"] for info in military_units.values() if info["branch"] == branch_name})
        return err(f"Invalid unit type for {branch_name}. Available types: {', '.join(available_types)}")

    total_cost = unit_info["cost"] * quantity
    if total_cost > state["military"]["funds"]:
        return err(f"Insufficient military funds! Need {fmt_money(total_cost)}, have {fmt_money(state['military']['funds'])}")

    branch_units = state["military"][branch_name]["units"]
    for _ in range(quantity):
        unit_id = (max((u["id"] for u in branch_units), default=0)) + 1
        branch_units.append({
            "id": unit_id, "name": unit_name, "type": unit_info["type"], "cost": unit_info["cost"],
            "maintenance": unit_info["maintenance"], "readiness_impact": unit_info["readiness_impact"],
            "status": "Active", "deployment": None, "base": None, "upgrades": [],
        })
    state["military"]["funds"] -= total_cost
    state["military"][branch_name]["maintenance_cost"] += unit_info["maintenance"] * quantity
    return ok(f"Created {quantity} {unit_name} units for {branch_name} at cost of {fmt_money(total_cost)}")


def trigger_maintenance(state):
    military = state["military"]
    total_maintenance = 0
    messages = []
    for branch in ["Army", "Navy", "Air Force"]:
        branch_maintenance = military[branch]["maintenance_cost"]
        total_maintenance += branch_maintenance
        if branch_maintenance > military["funds"]:
            shortfall_percent = (branch_maintenance - military["funds"]) / branch_maintenance if branch_maintenance else 0
            readiness_reduction = min(30, int(shortfall_percent * 100))
            military[branch]["readiness"] = max(0, military[branch]["readiness"] - readiness_reduction)
            messages.append(f"Insufficient funds for {branch} maintenance! Readiness reduced by {readiness_reduction}%.")
        else:
            military["funds"] -= branch_maintenance
            military[branch]["readiness"] = min(100, military[branch]["readiness"] + 5)
    messages.append(f"Maintenance completed. Total cost: {fmt_money(total_maintenance)}. Current funds: {fmt_money(military['funds'])}")
    return ok(" ".join(messages))


def military_status_view(state):
    return state["military"]


def military_inventory_view(state):
    military = state["military"]
    rows = []
    total_value = 0
    for branch in ["Army", "Navy", "Air Force"]:
        counts = {}
        for unit in military[branch]["units"]:
            counts[unit["name"]] = counts.get(unit["name"], 0) + 1
            total_value += unit.get("cost", 0)
        rows.append({"branch": branch, "counts": counts, "total": len(military[branch]["units"])})
    total_units = sum(r["total"] for r in rows)
    return {"rows": rows, "total_units": total_units, "total_value": total_value, "funds": military["funds"]}


def unit_details_view(state, unit_name):
    match = next((name for name in military_units if name.lower() == unit_name.lower()), None)
    if match is None:
        return err(f"Unit '{unit_name}' not found in database!")
    unit_info = military_units[match]
    unit_count = sum(1 for branch in ["Army", "Navy", "Air Force"] for unit in state["military"][branch]["units"] if unit["name"] == match)
    bases_with_unit = sorted({
        unit["base"] for branch in ["Army", "Navy", "Air Force"]
        for unit in state["military"][branch]["units"] if unit["name"] == match and unit.get("base")
    })
    return ok("", name=match, info=unit_info, count=unit_count, bases=bases_with_unit)


def military_trade(state, branch_name_ignore, equipment_type, quantity, action, price):
    quantity = int(quantity)
    price = float(price)
    if quantity <= 0 or price < 0:
        return err("Quantity must be positive and price cannot be negative.")
    unit_name, unit_info = None, None
    for name, info in military_units.items():
        if info["type"].lower() == equipment_type.lower():
            unit_name, unit_info = name, info
            break
    if unit_info is None:
        return err(f"Equipment type '{equipment_type}' not found!")

    branch = unit_info["branch"]
    military = state["military"]

    if action == "buy":
        total_cost = price * quantity
        if total_cost > military["funds"]:
            return err(f"Insufficient funds! Need {fmt_money(total_cost)}, have {fmt_money(military['funds'])}")
        branch_units = military[branch]["units"]
        for _ in range(quantity):
            unit_id = (max((u["id"] for u in branch_units), default=0)) + 1
            branch_units.append({
                "id": unit_id, "name": unit_name, "type": unit_info["type"], "cost": price,
                "maintenance": unit_info["maintenance"], "readiness_impact": unit_info["readiness_impact"],
                "status": "Active", "deployment": None, "base": None, "upgrades": [],
            })
        military["funds"] -= total_cost
        military[branch]["maintenance_cost"] += unit_info["maintenance"] * quantity
        return ok(f"Purchased {quantity} {unit_name} units for {fmt_money(total_cost)}. Added to {branch}.")
    else:
        available_units = [u for u in military[branch]["units"] if u["name"] == unit_name and u["status"] == "Active"]
        if len(available_units) < quantity:
            return err(f"Not enough {unit_name} units available! Only {len(available_units)} available.")
        for _ in range(quantity):
            unit = available_units.pop()
            military[branch]["units"].remove(unit)
            military[branch]["maintenance_cost"] = max(0, military[branch]["maintenance_cost"] - unit_info["maintenance"])
        total_income = price * quantity
        military["funds"] += total_income
        return ok(f"Sold {quantity} {unit_name} units for {fmt_money(total_income)}. Removed from {branch}.")


def deploy_unit(state, unit_id, branch, mission_type):
    unit = _find_unit(state, unit_id, branch)
    if unit is None:
        return err(f"Unit #{unit_id} not found in {branch}.")
    if unit["status"] != "Active":
        return err(f"Unit #{unit_id} is not Active (currently {unit['status']}) and cannot be deployed.")
    unit["deployment"] = mission_type
    unit["status"] = "Deployed"
    return ok(f"{unit['name']} (#{unit_id}) deployed on mission: {mission_type}")


def unit_status_view(state, unit_id, branch):
    unit = _find_unit(state, unit_id, branch)
    if unit is None:
        return err(f"Unit #{unit_id} not found in {branch}.")
    return ok("", unit=unit)


def upgrade_unit(state, unit_id, branch, upgrade_type):
    unit = _find_unit(state, unit_id, branch)
    if unit is None:
        return err(f"Unit #{unit_id} not found in {branch}.")
    upgrade_cost = unit["cost"] * 0.15
    military = state["military"]
    if upgrade_cost > military["funds"]:
        return err(f"Insufficient funds for this upgrade! Need {fmt_money(upgrade_cost)}, have {fmt_money(military['funds'])}")
    military["funds"] -= upgrade_cost
    unit.setdefault("upgrades", []).append(upgrade_type)
    return ok(f"{unit['name']} (#{unit_id}) upgraded with {upgrade_type} for {fmt_money(upgrade_cost)}.")


def military_log_view(state):
    military = state["military"]
    deployed = [(branch, u) for branch in ["Army", "Navy", "Air Force"] for u in military[branch]["units"] if u["status"] == "Deployed"]
    readiness = {b: military[b]["readiness"] for b in ["Army", "Navy", "Air Force"]}
    return {"deployed": deployed[:15], "readiness": readiness}


def create_base(state, base_name, location=None):
    catalog_entry = next((v for k, v in military_bases_catalog.items() if k.lower() == base_name.lower()), None)
    if catalog_entry is None:
        return err(f"Unknown base template '{base_name}'. Available: {', '.join(military_bases_catalog.keys())}")
    cost = catalog_entry["cost"]
    if cost > state["military"]["funds"]:
        return err(f"Insufficient funds! Need {fmt_money(cost)}, have {fmt_money(state['military']['funds'])}")
    state["military"]["funds"] -= cost
    base_type = catalog_entry["type"]
    base_list_key = BRANCH_TO_BASE_LIST_KEY[BASE_TYPE_TO_BRANCH[base_type]]
    new_base = {
        "name": base_name, "type": base_type, "location": location or catalog_entry["location"],
        "capacity": catalog_entry["capacity"], "established": datetime.now(),
    }
    state["bases"][base_list_key].append(new_base)
    return ok(f"{base_name} established at {new_base['location']} for {fmt_money(cost)}. Capacity: {new_base['capacity']}")


def base_info_view(state, base_name=None):
    if base_name:
        base_found = None
        for base_type in ["army_bases", "navy_bases", "air_force_bases"]:
            for base in state["bases"][base_type]:
                if base["name"].lower() == base_name.lower():
                    base_found = base
                    break
            if base_found:
                break
        if base_found is None:
            return err(f"Base '{base_name}' not found!")

        branch = BASE_TYPE_TO_BRANCH.get(base_found["type"])
        unit_counts = {}
        if branch:
            for unit in state["military"][branch]["units"]:
                if unit.get("base") == base_found["name"]:
                    unit_counts[unit["name"]] = unit_counts.get(unit["name"], 0) + 1
        return ok("", base=base_found, unit_counts=unit_counts)
    else:
        return ok("", all_bases=state["bases"])


def nation_info_view(state, nation_name):
    nation = next((v for k, v in state["nations"].items() if k.lower() == nation_name.lower()), None)
    match_name = next((k for k in state["nations"] if k.lower() == nation_name.lower()), None)
    if nation is None:
        return err(f"Unknown nation '{nation_name}'. Available: {', '.join(state['nations'].keys())}")
    relation_status = (
        "Allied" if nation["relations"] >= 75 else
        "Friendly" if nation["relations"] >= 50 else
        "Neutral" if nation["relations"] >= 25 else "Hostile"
    )
    return ok("", name=match_name, nation=nation, relation_status=relation_status)


# ---------------------------------------------------------------------------
# Background loops (originally tasks.loop(hours=24) in each cog)
# ---------------------------------------------------------------------------

def tick_threat_escalation(state):
    for threat in state["threat_levels"]:
        increase = random.randint(1, 5)
        state["threat_levels"][threat] = min(100, state["threat_levels"][threat] + increase)
    for threat, level in state["threat_levels"].items():
        if level >= 80:
            announce(state, f"CRISIS ALERT! {threat_types[threat]['name']} has reached critical level ({level})! Battle it now.")


def tick_magical_evolution(state):
    for territory, evolution_data in state["magical_evolution"].items():
        user_id = None
        for uid, data in state["user_activity"].items():
            if data.get("territory") == territory:
                user_id = uid
                break
        if user_id is None:
            continue
        activity = state["user_activity"][user_id]
        last_message = activity.get("last_message")
        if last_message is None:
            continue
        days_inactive = (datetime.now() - last_message).days
        if days_inactive > 30:
            evolution_data["power_level"] = max(1, evolution_data["power_level"] - 1)
            evolution_data["experience"] = max(0, evolution_data["experience"] - 100)
            announce(state, f"{territory}'s magical power has degraded due to inactivity! Current power level: {evolution_data['power_level']}")
        else:
            activity_bonus = min(activity["message_count"] / 10, 5)
            evolution_data["experience"] += activity_bonus
            if evolution_data["experience"] >= 100:
                evolution_data["power_level"] = min(10, evolution_data["power_level"] + 1)
                evolution_data["experience"] = 0
                announce(state, f"{territory}'s magical power has increased to level {evolution_data['power_level']}!")


def tick_economic_update(state):
    economy = state["economy"]
    growth = random.uniform(0.001, 0.003)
    economy["gdp"] *= (1 + growth)
    inflation_change = random.uniform(-0.1, 0.2)
    economy["inflation"] = max(0.1, min(10, economy["inflation"] + inflation_change))
    trade_change = random.uniform(-0.02, 0.02) * economy["gdp"]
    economy["trade_balance"] += trade_change
    tax_income = 0.0005 * economy["gdp"]
    economy["treasury"] += tax_income
    interest = 0.0001 * economy["national_debt"]
    economy["national_debt"] += interest

    for dept in state["departments"]:
        daily_budget = state["departments"][dept]["budget"] / 365
        state["departments"][dept]["spent"] = max(0, state["departments"][dept]["spent"] - daily_budget)

    if random.random() < 0.1:
        event_type = random.choice(["boom", "recession", "trade_war", "resource_discovery"])
        _trigger_economic_event(state, event_type)


def _trigger_economic_event(state, event_type):
    economy = state["economy"]
    if event_type == "boom":
        growth = random.uniform(0.01, 0.03)
        economy["gdp"] *= (1 + growth)
        economy["economic_stability"] = min(100, economy["economic_stability"] + 5)
        announce(state, f"Economic boom! GDP grew by {growth*100:.1f}%.")
    elif event_type == "recession":
        decline = random.uniform(0.005, 0.015)
        economy["gdp"] *= (1 - decline)
        economy["economic_stability"] = max(0, economy["economic_stability"] - 10)
        announce(state, f"Economic recession! GDP declined by {decline*100:.1f}%.")
    elif event_type == "trade_war":
        trade_loss = random.uniform(0.1, 0.3) * economy["trade_balance"]
        economy["trade_balance"] -= trade_loss
        announce(state, f"Trade war with neighboring nation! Trade balance decreased by {fmt_money(trade_loss)}.")
    elif event_type == "resource_discovery":
        resource_value = random.uniform(0.005, 0.01) * economy["gdp"]
        economy["treasury"] += resource_value
        announce(state, f"Major resource discovery! Treasury increased by {fmt_money(resource_value)}.")


def tick_military_maintenance(state):
    military = state["military"]
    total_maintenance = 0
    for branch in ["Army", "Navy", "Air Force"]:
        branch_maintenance = military[branch]["maintenance_cost"]
        total_maintenance += branch_maintenance
        if branch_maintenance > military["funds"]:
            shortfall_percent = (branch_maintenance - military["funds"]) / branch_maintenance if branch_maintenance else 0
            readiness_reduction = min(30, int(shortfall_percent * 100))
            military[branch]["readiness"] = max(0, military[branch]["readiness"] - readiness_reduction)
            announce(state, f"Insufficient funds for {branch} maintenance! Readiness reduced by {readiness_reduction}%.")
        else:
            military["funds"] -= branch_maintenance
            military[branch]["readiness"] = min(100, military[branch]["readiness"] + 5)
    announce(state, f"Automatic military maintenance completed. Total cost: {fmt_money(total_maintenance)}. Current military funds: {fmt_money(military['funds'])}")


def run_all_daily_ticks(state):
    tick_threat_escalation(state)
    tick_magical_evolution(state)
    tick_economic_update(state)
    tick_military_maintenance(state)
    check_term_expirations(state)


def record_activity(state, user_id: str):
    """Mirrors on_message: bump a lightweight per-user activity counter."""
    activity = state.setdefault("user_activity", {}).setdefault(user_id, {"message_count": 0, "last_message": None})
    activity["message_count"] += 1
    activity["last_message"] = datetime.now()


# ---------------------------------------------------------------------------
# Judiciary
# ---------------------------------------------------------------------------

def appoint_justice(state, actor_name, username, chief=False):
    j = state["judiciary"]["justices"]
    if username not in j and len(j) >= gd.MAX_JUSTICES:
        return err(f"All {gd.MAX_JUSTICES} Supreme Court seats are already filled. Remove a justice first.")
    j[username] = {"appointed_by": actor_name, "appointed_at": datetime.now(), "chief": bool(chief)}
    if chief:
        for u, info in j.items():
            info["chief"] = (u == username)
    announce(state, f"{username} appointed to the Supreme Court{' as Chief Justice' if chief else ''}.")
    return ok(f"{username} appointed to the Supreme Court{' as Chief Justice' if chief else ''} ({len(j)}/{gd.MAX_JUSTICES} seats filled).")


def remove_justice(state, actor_name, username):
    j = state["judiciary"]["justices"]
    if username not in j:
        return err(f"{username} is not a sitting justice.")
    del j[username]
    return ok(f"{username} removed from the Supreme Court.")


def file_case(state, actor_name, title, description, case_type, respondent=None, bill_id=None):
    if not title:
        return err("A case needs a title.")
    case_id = state["judiciary"]["next_case_id"]
    state["judiciary"]["next_case_id"] += 1
    case = {
        "id": case_id, "title": title, "description": description, "case_type": case_type,
        "respondent": respondent or None, "bill_id": int(bill_id) if bill_id else None,
        "status": "Filed", "votes": {}, "ruling": None,
        "filed_by": actor_name, "filed_at": datetime.now(), "ruled_at": None,
    }
    state["judiciary"]["cases"].append(case)
    return ok(f"Case #{case_id} filed: \"{title}\" ({case_type}).")


def _find_case(state, case_id):
    return next((c for c in state["judiciary"]["cases"] if c["id"] == int(case_id)), None)


def vote_case(state, justice_name, case_id, vote):
    case = _find_case(state, case_id)
    if case is None:
        return err(f"Case #{case_id} not found.")
    if case["status"] == "Ruled":
        return err("This case has already been ruled on.")
    if vote not in ("uphold", "strike_down", "dismiss"):
        return err("Vote must be uphold, strike_down, or dismiss.")
    case["status"] = "In Review"
    case["votes"][justice_name] = vote
    return ok(f"Vote recorded on Case #{case['id']}: {vote.replace('_', ' ')}. ({len(case['votes'])} of {len(state['judiciary']['justices'])} justices have voted)")


def close_case(state, actor_name, case_id):
    case = _find_case(state, case_id)
    if case is None:
        return err(f"Case #{case_id} not found.")
    if case["status"] == "Ruled":
        return err("This case has already been ruled on.")
    if not case["votes"]:
        return err("No justice has voted yet.")

    tally = {}
    for v in case["votes"].values():
        tally[v] = tally.get(v, 0) + 1
    ruling = max(tally, key=tally.get)
    case["ruling"] = ruling
    case["status"] = "Ruled"
    case["ruled_at"] = datetime.now()

    tally_str = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in tally.items())
    msg = f"Case #{case['id']} \"{case['title']}\" ruled: {ruling.replace('_', ' ').upper()} ({tally_str})."

    if ruling == "strike_down" and case.get("bill_id"):
        bill = state["bills"].get(str(case["bill_id"]))
        if bill and bill["status"] == "Law":
            for effect in bill["effects"]:
                reversed_effect = dict(effect)
                if "delta" in reversed_effect:
                    reversed_effect["delta"] = -reversed_effect["delta"]
                if effect["type"] != "diplomacy_org":
                    _apply_effect(state, reversed_effect)
            bill["status"] = "Struck Down"
            msg += f" Bill #{bill['id']} \"{bill['title']}\" has been struck down as unconstitutional; its effects have been reversed."
        elif bill:
            msg += f" (Bill #{bill['id']} was not in force, so nothing to reverse.)"

    if ruling == "uphold" and case["case_type"] == "Criminal":
        bump_profile_stat(state, "Law Enforcement & Justice", "Conviction Rate", 0.3, max_val=95)
    elif ruling == "dismiss" and case["case_type"] == "Criminal":
        bump_profile_stat(state, "Law Enforcement & Justice", "Conviction Rate", -0.2, min_val=30)

    announce(state, msg)
    return ok(msg)


def judiciary_view(state):
    return {
        "justices": state["judiciary"]["justices"],
        "cases": sorted(state["judiciary"]["cases"], key=lambda c: c["id"], reverse=True),
        "seats_filled": len(state["judiciary"]["justices"]),
        "max_seats": gd.MAX_JUSTICES,
    }


# ---------------------------------------------------------------------------
# Legislature — Bills
# ---------------------------------------------------------------------------

def _seated_mp_count(state):
    return max(1, sum(1 for mps in state["government"]["mps"].values() for mp in mps if mp is not None))


def propose_bill(state, actor_name, template_id, custom_title=None, custom_description=None):
    template = next((t for t in gd.BILL_TEMPLATES if t["id"] == template_id), None)
    if template is None:
        return err("Unknown bill template.")
    if template_id == "custom" and not custom_title:
        return err("Custom bills need a title.")

    bill_id = state["next_bill_id"]
    state["next_bill_id"] += 1
    bill = {
        "id": bill_id,
        "title": custom_title or template["title"],
        "description": custom_description or template["description"],
        "category": template["category"],
        "effects": template["effects"],
        "proposed_by": actor_name,
        "status": "Voting",
        "votes": {},
        "override_votes": {},
        "created_at": datetime.now(),
        "veto": None,
        "signed_by": None,
        "signed_at": None,
    }
    state["bills"][str(bill_id)] = bill
    return ok(f"Bill #{bill_id} \"{bill['title']}\" ({bill['category']}) introduced and open for MP vote.")


def _find_bill(state, bill_id):
    return state["bills"].get(str(int(bill_id)))


def vote_bill(state, actor_id, bill_id, vote):
    bill = _find_bill(state, bill_id)
    if bill is None:
        return err(f"Bill #{bill_id} not found.")
    if bill["status"] != "Voting":
        return err(f"Bill #{bill_id} is not open for voting (status: {bill['status']}).")
    bill["votes"][str(actor_id)] = vote
    yes = sum(1 for v in bill["votes"].values() if v == "yes")
    no = sum(1 for v in bill["votes"].values() if v == "no")
    total_seats = _seated_mp_count(state)
    msg = f"Vote recorded on Bill #{bill_id}. Tally: {yes} yes / {no} no (of {total_seats} seated MPs)."
    if yes + no >= total_seats:
        if yes > no:
            bill["status"] = "Passed - Awaiting Signature"
            msg += " PASSED. Sent to the President for signature."
        else:
            bill["status"] = "Rejected"
            msg += " REJECTED."
    return ok(msg)


def sign_bill(state, actor_name, bill_id):
    bill = _find_bill(state, bill_id)
    if bill is None:
        return err(f"Bill #{bill_id} not found.")
    if bill["status"] != "Passed - Awaiting Signature":
        return err(f"Bill #{bill_id} is not awaiting signature (status: {bill['status']}).")
    bill["status"] = "Law"
    bill["signed_by"] = actor_name
    bill["signed_at"] = datetime.now()
    details = [_apply_effect(state, e) for e in bill["effects"]] if bill["effects"] else ["no mechanical effect"]
    msg = f"Bill #{bill['id']} \"{bill['title']}\" signed into law by {actor_name}: {'; '.join(details)}."
    announce(state, msg)
    return ok(msg)


def veto_bill(state, actor_name, bill_id):
    bill = _find_bill(state, bill_id)
    if bill is None:
        return err(f"Bill #{bill_id} not found.")
    if bill["status"] != "Passed - Awaiting Signature":
        return err(f"Bill #{bill_id} is not awaiting signature (status: {bill['status']}).")
    bill["status"] = "Vetoed"
    bill["veto"] = {"by": actor_name, "at": datetime.now()}
    msg = f"Bill #{bill['id']} \"{bill['title']}\" vetoed by {actor_name}. MPs may attempt a 2/3 override vote."
    announce(state, msg)
    return ok(msg)


def override_veto_vote(state, actor_id, bill_id, vote):
    bill = _find_bill(state, bill_id)
    if bill is None:
        return err(f"Bill #{bill_id} not found.")
    if bill["status"] != "Vetoed":
        return err(f"Bill #{bill_id} is not currently vetoed (status: {bill['status']}).")
    bill["override_votes"][str(actor_id)] = vote
    yes = sum(1 for v in bill["override_votes"].values() if v == "yes")
    no = sum(1 for v in bill["override_votes"].values() if v == "no")
    total_seats = _seated_mp_count(state)
    msg = f"Override vote recorded on Bill #{bill_id}. Tally: {yes} yes / {no} no (of {total_seats} seated MPs, need 2/3)."
    if yes + no >= total_seats:
        if yes >= gd.VETO_OVERRIDE_FRACTION * total_seats:
            bill["status"] = "Law"
            bill["signed_by"] = "Veto Override"
            bill["signed_at"] = datetime.now()
            details = [_apply_effect(state, e) for e in bill["effects"]] if bill["effects"] else ["no mechanical effect"]
            msg += f" VETO OVERRIDDEN — bill becomes law: {'; '.join(details)}."
        else:
            bill["status"] = "Vetoed (Override Failed)"
            msg += " Override failed; the veto stands."
        announce(state, msg)
    return ok(msg)


def bills_view(state):
    return sorted(state["bills"].values(), key=lambda b: b["id"], reverse=True)


# ---------------------------------------------------------------------------
# Impeachment
# ---------------------------------------------------------------------------

def file_impeachment(state, actor_name, office, reason):
    if office not in ("president", "prime_minister"):
        return err("Office must be president or prime_minister.")
    target = state["government"].get(office)
    if not target:
        return err(f"No one currently holds {office.replace('_', ' ')}.")
    imp_id = state["next_impeachment_id"]
    state["next_impeachment_id"] += 1
    state["impeachments"][str(imp_id)] = {
        "id": imp_id, "office": office, "target": target, "reason": reason,
        "filed_by": actor_name, "status": "Voting", "votes": {},
        "filed_at": datetime.now(), "resolved_at": None,
    }
    msg = f"Impeachment #{imp_id} filed against {office.replace('_', ' ').title()} {target}. Reason: {reason}"
    announce(state, msg)
    return ok(msg)


def vote_impeachment(state, actor_id, imp_id, vote):
    imp = state["impeachments"].get(str(int(imp_id)))
    if imp is None:
        return err(f"Impeachment #{imp_id} not found.")
    if imp["status"] != "Voting":
        return err(f"Impeachment #{imp_id} is already {imp['status']}.")
    imp["votes"][str(actor_id)] = vote
    guilty = sum(1 for v in imp["votes"].values() if v == "guilty")
    total_seats = _seated_mp_count(state)
    msg = f"Impeachment vote recorded ({guilty} guilty of {total_seats} seated MPs so far, need 2/3 to convict)."
    if len(imp["votes"]) >= total_seats:
        if guilty >= gd.IMPEACHMENT_CONVICT_FRACTION * total_seats:
            state["government"][imp["office"]] = None
            imp["status"] = "Convicted"
            msg += f" CONVICTED — {imp['target']} removed as {imp['office'].replace('_', ' ')}."
        else:
            imp["status"] = "Acquitted"
            msg += f" ACQUITTED — {imp['target']} remains in office."
        imp["resolved_at"] = datetime.now()
        announce(state, msg)
    return ok(msg)


def impeachments_view(state):
    return sorted(state["impeachments"].values(), key=lambda i: i["id"], reverse=True)


# ---------------------------------------------------------------------------
# Political Parties
# ---------------------------------------------------------------------------

def found_party(state, actor_name, party_name, ideology):
    if not party_name:
        return err("A party needs a name.")
    if party_name in state["parties"]:
        return err(f"'{party_name}' already exists.")
    state["parties"][party_name] = {
        "leader": actor_name, "ideology": ideology or "Unaligned",
        "members": [actor_name], "founded_at": datetime.now(),
    }
    return ok(f"'{party_name}' founded by {actor_name}.")


def join_party(state, actor_name, party_name):
    party = state["parties"].get(party_name)
    if party is None:
        return err(f"'{party_name}' not found.")
    for p in state["parties"].values():
        if actor_name in p["members"]:
            p["members"].remove(actor_name)
    party["members"].append(actor_name)
    return ok(f"{actor_name} joined '{party_name}'.")


def leave_party(state, actor_name):
    for name, p in state["parties"].items():
        if actor_name in p["members"]:
            p["members"].remove(actor_name)
            return ok(f"{actor_name} left '{name}'.")
    return err("You're not currently in a party.")


def user_party(state, username):
    for name, p in state["parties"].items():
        if username in p["members"]:
            return name
    return None


# ---------------------------------------------------------------------------
# Terms of office (President & Prime Minister)
# ---------------------------------------------------------------------------

def start_term(state, office, username):
    if office not in ("president", "prime_minister") or not username:
        return
    state["government"]["term_started"][office] = datetime.now()
    counts = state["government"]["term_counts"][office]
    counts[username] = counts.get(username, 0) + 1


def term_status(state, office):
    started = state["government"]["term_started"].get(office)
    length = state["government"]["term_length_days"].get(office, 120)
    if started is None:
        return None
    elapsed = (datetime.now() - started).days
    remaining = max(0, length - elapsed)
    return {"started": started, "length_days": length, "elapsed_days": elapsed,
            "remaining_days": remaining, "expired": remaining <= 0}


def term_limit_check(state, office, username):
    if office not in ("president", "prime_minister"):
        return True, None
    limit = state["government"]["term_limits"].get(office)
    if limit is None:
        return True, None
    count = state["government"]["term_counts"][office].get(username, 0)
    if count >= limit:
        return False, f"{username} has already served {count} term(s) as {office.replace('_', ' ')} (limit {limit})."
    return True, None


def check_term_expirations(state):
    for office in ("president", "prime_minister"):
        status = term_status(state, office)
        if status and status["expired"] and state["government"].get(office):
            who = state["government"][office]
            state["government"][office] = None
            state["government"]["term_started"][office] = None
            announce(state, f"{office.replace('_', ' ').title()} {who}'s term has expired. The office is now vacant — a new election is needed.")


# ---------------------------------------------------------------------------
# Press & Petitions
# ---------------------------------------------------------------------------

def publish_article(state, actor_name, title, body, category):
    if not title or not body:
        return err("An article needs a title and body.")
    article_id = state["next_article_id"]
    state["next_article_id"] += 1
    state["press_articles"].insert(0, {
        "id": article_id, "title": title, "body": body, "category": category,
        "author": actor_name, "published_at": datetime.now(),
    })
    if category == "Critical":
        bump_profile_stat(state, "Social Indices", "Government Trust", -0.3, min_val=0, max_val=100)
    elif category == "Investigative":
        bump_profile_stat(state, "Social Indices", "Press Freedom Index", 0.3, min_val=0, max_val=100)
    return ok(f"Article #{article_id} \"{title}\" published.")


def create_petition(state, actor_name, title, description, threshold=100):
    if not title:
        return err("A petition needs a title.")
    threshold = max(1, int(threshold))
    petition_id = state["next_petition_id"]
    state["next_petition_id"] += 1
    petition = {
        "id": petition_id, "title": title, "description": description,
        "created_by": actor_name, "signatures": [actor_name],
        "threshold": threshold, "created_at": datetime.now(), "status": "Open",
    }
    state["petitions"][str(petition_id)] = petition
    msg = f"Petition #{petition_id} \"{title}\" created. Needs {threshold} signatures."
    if len(petition["signatures"]) >= threshold:
        petition["status"] = "Notable"
        msg += " Threshold already met — flagged Notable immediately!"
        announce(state, f"Petition \"{title}\" reached {threshold} signatures and is now Notable.")
    return ok(msg)


def sign_petition(state, actor_name, petition_id):
    petition = state["petitions"].get(str(int(petition_id)))
    if petition is None:
        return err(f"Petition #{petition_id} not found.")
    if actor_name in petition["signatures"]:
        return err("You already signed this petition.")
    petition["signatures"].append(actor_name)
    msg = f"Signed. {len(petition['signatures'])}/{petition['threshold']} signatures."
    if len(petition["signatures"]) >= petition["threshold"] and petition["status"] == "Open":
        petition["status"] = "Notable"
        msg += " Petition has reached its threshold and is now flagged Notable for government attention!"
        announce(state, f"Petition \"{petition['title']}\" reached {petition['threshold']} signatures and is now Notable.")
    return ok(msg)


# ---------------------------------------------------------------------------
# Elections — real votes weighted 50/50 against an Admin-set NPC split.
# ---------------------------------------------------------------------------

def create_election(state, actor_name, office, candidates, state_name=None, seat=None):
    office = office.strip().lower()
    if office not in ("president", "prime_minister", "mp"):
        return err("Office must be president, prime_minister, or mp.")
    candidates = [c.strip() for c in candidates if c.strip()]
    if len(candidates) < 2:
        return err("Need at least two candidates.")
    if office == "mp":
        if state_name not in septarchs:
            return err(f"Unknown state '{state_name}'. Available: {', '.join(septarchs.keys())}")
        if seat not in (1, 2):
            return err("Seat must be 1 or 2.")

    excluded_note = ""
    if office in ("president", "prime_minister"):
        eligible, excluded = [], []
        for c in candidates:
            can_run, reason = term_limit_check(state, office, c)
            (eligible if can_run else excluded).append(c)
        if excluded:
            excluded_note = f" (excluded due to term limits: {', '.join(excluded)})"
        candidates = eligible
        if len(candidates) < 2:
            return err(f"Not enough term-eligible candidates left after applying term limits.{excluded_note}")

    election_id = state["next_election_id"]
    state["next_election_id"] += 1
    state["elections"][str(election_id)] = {
        "id": election_id, "office": office, "state_name": state_name, "seat": seat,
        "candidates": candidates, "votes": {}, "npc_split": {}, "status": "Open",
        "created_by": actor_name, "created_at": datetime.now(), "winner": None,
    }
    seat_desc = f" ({state_name} seat {seat})" if office == "mp" else ""
    return ok(f"Election #{election_id} opened for {office.replace('_',' ').title()}{seat_desc}: {', '.join(candidates)}{excluded_note}")


def set_npc_split(state, election_id, split: dict):
    election = state["elections"].get(str(int(election_id)))
    if election is None:
        return err(f"Election #{election_id} not found.")
    if election["status"] != "Open":
        return err(f"Election #{election_id} is already {election['status']}.")
    total = sum(split.values())
    if abs(total - 100) > 0.01:
        return err(f"NPC split must add up to 100% (got {total}%).")
    unknown = [c for c in split if c not in election["candidates"]]
    if unknown:
        return err(f"Unknown candidate(s) in split: {', '.join(unknown)}")
    election["npc_split"] = split
    return ok(f"NPC vote split set for Election #{election_id}: " + ", ".join(f"{c} {p}%" for c, p in split.items()))


def cast_vote(state, election_id, voter_id, candidate):
    election = state["elections"].get(str(int(election_id)))
    if election is None:
        return err(f"Election #{election_id} not found.")
    if election["status"] != "Open":
        return err(f"Election #{election_id} is already {election['status']}.")
    if candidate not in election["candidates"]:
        return err(f"'{candidate}' is not a candidate in this election.")
    election["votes"][str(voter_id)] = candidate
    return ok(f"Vote recorded for {candidate} in Election #{election_id}.")


def close_election(state, actor_name, election_id):
    election = state["elections"].get(str(int(election_id)))
    if election is None:
        return err(f"Election #{election_id} not found.")
    if election["status"] != "Open":
        return err(f"Election #{election_id} is already {election['status']}.")

    real_counts = {c: 0 for c in election["candidates"]}
    for candidate in election["votes"].values():
        real_counts[candidate] += 1
    total_real = sum(real_counts.values())

    npc_split = election["npc_split"]
    if not npc_split:
        # No split configured — default to an even NPC split across candidates.
        share = 100 / len(election["candidates"])
        npc_split = {c: share for c in election["candidates"]}

    # NPC bloc is sized to exactly match the real turnout, so the final
    # tally is a genuine 50% real / 50% NPC weighting.
    npc_counts = {c: round(npc_split.get(c, 0) / 100 * total_real) for c in election["candidates"]}

    totals = {c: real_counts[c] + npc_counts[c] for c in election["candidates"]}
    winner = max(totals, key=totals.get)
    tied = [c for c, v in totals.items() if v == totals[winner]]

    election["status"] = "Closed"
    election["closed_at"] = datetime.now()
    election["real_counts"] = real_counts
    election["npc_counts"] = npc_counts
    election["totals"] = totals

    if len(tied) > 1:
        winner = random.choice(tied)
        election["winner"] = winner
        election["tie_broken"] = True
    else:
        election["winner"] = winner
        election["tie_broken"] = False

    gov = state["government"]
    if election["office"] == "president":
        gov["president"] = winner
        start_term(state, "president", winner)
    elif election["office"] == "prime_minister":
        gov["prime_minister"] = winner
        start_term(state, "prime_minister", winner)
    elif election["office"] == "mp":
        gov["mps"][election["state_name"]][election["seat"] - 1] = winner

    tally_str = ", ".join(f"{c}: {totals[c]} ({real_counts[c]} real + {npc_counts[c]} NPC)" for c in election["candidates"])
    msg = f"Election #{election_id} closed. {tally_str}. Winner: {winner}."
    if election["tie_broken"]:
        msg += " (tie broken at random)"
    announce(state, msg)
    return ok(msg)


def elections_view(state):
    return sorted(state["elections"].values(), key=lambda e: e["id"], reverse=True)


# ---------------------------------------------------------------------------
# Nation profile, military coup & war (live-updating national stats)
# ---------------------------------------------------------------------------

def edit_profile_stat(state, section, key, value):
    if not section or not key:
        return err("Section and stat name are required.")
    state["nation_profile"].setdefault(section, {})[key] = value
    return ok(f"{section} → {key} set to \"{value}\"")


def military_coup(state, actor_name):
    gov = state["government"]
    ousted_president = gov["president"]
    ousted_pm = gov["prime_minister"]
    gov["president"] = None
    gov["prime_minister"] = None

    state["threat_levels"][ThreatType.LAWLESSNESS.value] = min(100, state["threat_levels"][ThreatType.LAWLESSNESS.value] + 40)
    state["economy"]["economic_stability"] = max(0, state["economy"]["economic_stability"] - 20)
    state["nation_profile"].setdefault("Government & Political Structure", {})["Government Type"] = "Military Junta (post-coup)"
    state["nation_profile"].setdefault("Tourism & Culture", {})
    if "Tourist Arrivals" in state["nation_profile"].get("Tourism & Culture", {}):
        pass  # left as-is; coups make headlines, not spreadsheets

    state["coup_history"].append({"by": actor_name, "ousted_president": ousted_president, "ousted_pm": ousted_pm, "timestamp": datetime.now()})
    msg = (
        f"MILITARY COUP! President ({ousted_president or 'vacant'}) and Prime Minister ({ousted_pm or 'vacant'}) "
        f"have been removed from power. Lawlessness threat spiked, economic stability dropped."
    )
    announce(state, msg)
    return ok(msg)


def declare_war(state, actor_name, nation_name):
    match_name = next((k for k in state["nations"] if k.lower() == nation_name.lower()), None)
    if match_name is None:
        return err(f"Unknown nation '{nation_name}'. Available: {', '.join(state['nations'].keys())}")
    if any(w["nation"] == match_name and w["active"] for w in state["wars"]):
        return err(f"Already at war with {match_name}.")

    nation = state["nations"][match_name]
    nation["relations"] = max(0, nation["relations"] - 40)
    state["threat_levels"][ThreatType.MILITARY.value] = min(100, state["threat_levels"][ThreatType.MILITARY.value] + 25)
    state["economy"]["economic_stability"] = max(0, state["economy"]["economic_stability"] - 10)
    state["wars"].append({"nation": match_name, "declared_by": actor_name, "started_at": datetime.now(), "active": True})
    msg = f"WAR DECLARED against {match_name}! Relations collapsed to {nation['relations']}, military threat rose, economic stability shaken."
    announce(state, msg)
    return ok(msg)


def resolve_war(state, actor_name, nation_name, outcome="peace"):
    match_name = next((k for k in state["nations"] if k.lower() == nation_name.lower()), None)
    if match_name is None:
        return err(f"Unknown nation '{nation_name}'.")
    war = next((w for w in state["wars"] if w["nation"] == match_name and w["active"]), None)
    if war is None:
        return err(f"Not currently at war with {match_name}.")

    war["active"] = False
    war["ended_at"] = datetime.now()
    war["outcome"] = outcome
    nation = state["nations"][match_name]
    if outcome == "victory":
        nation["relations"] = min(100, nation["relations"] + 10)
        state["economy"]["gdp"] *= 1.01
        msg = f"Victory against {match_name}! A modest GDP boost from war reparations; relations partially stabilized."
    else:
        nation["relations"] = min(100, nation["relations"] + 20)
        msg = f"Peace treaty signed with {match_name}. Relations improving."
    state["threat_levels"][ThreatType.MILITARY.value] = max(0, state["threat_levels"][ThreatType.MILITARY.value] - 15)
    announce(state, msg)
    return ok(msg)


def live_defense_summary(state):
    """Defense counts pulled live from military state instead of a static profile field."""
    military = state["military"]
    counts = {}
    for branch in ["Army", "Navy", "Air Force"]:
        for unit in military[branch]["units"]:
            counts[unit["name"]] = counts.get(unit["name"], 0) + 1
    active_wars = [w["nation"] for w in state["wars"] if w["active"]]
    return {
        "counts": counts,
        "total_units": sum(counts.values()),
        "readiness": {b: military[b]["readiness"] for b in ["Army", "Navy", "Air Force"]},
        "funds": military["funds"],
        "active_wars": active_wars,
    }


# ---------------------------------------------------------------------------
# Generic action-catalog execution engine (see action_catalog.py)
# ---------------------------------------------------------------------------

def bump_union_approval(state, union_key, delta):
    group = state["interest_groups"].get(union_key)
    if group is None:
        return None
    group["approval"] = max(0, min(100, group["approval"] + delta))
    idx = min(len(RELATIONSHIP_LADDER) - 1, max(0, int(group["approval"] // (100 / len(RELATIONSHIP_LADDER)))))
    group["relationship"] = RELATIONSHIP_LADDER[idx]
    return group["approval"]


def _apply_effect(state, effect):
    """Apply one effect dict from an action catalog entry. `scale` (spend/10M,
    or 1.0 for free actions) has already been folded into effect['delta']
    by execute_catalog_action before this is called."""
    etype = effect["type"]
    if etype == "profile":
        bump_profile_stat(state, effect["section"], effect["key"], effect["delta"],
                           effect.get("min"), effect.get("max"))
        return f"{effect['key']} adjusted"
    if etype == "union":
        new_val = bump_union_approval(state, effect["union"], effect["delta"])
        return f"{effect['union']} approval now {new_val:.1f}%" if new_val is not None else "union not found"
    if etype == "diplomacy_indicator":
        ind = state["diplomacy"]["indicators"]
        key = effect["key"]
        new_val = max(effect.get("min", 0), min(effect.get("max", 100), ind.get(key, 0) + effect["delta"]))
        ind[key] = round(new_val, 2)
        return f"{key.replace('_', ' ')} now {ind[key]}"
    if etype == "diplomacy_counter":
        key = effect["key"]
        state["diplomacy"][key] = state["diplomacy"].get(key, 0) + effect["delta"]
        return f"{key.replace('_', ' ')} now {int(state['diplomacy'][key])}"
    if etype == "diplomacy_org":
        org = state["diplomacy"]["organizations"].get(effect["org"])
        if org is None:
            return "organization not found"
        if effect["action"] == "apply":
            if org["membership"] in ("Member",):
                return f"already a member of {effect['org']}"
            if org["membership"] == "Not Yet Applied":
                org["membership"] = "Applied"
                return f"applied for membership in {effect['org']}"
            if org["membership"] == "Applied":
                org["membership"] = "Member"
                state["diplomacy"]["relations_established"] = state["diplomacy"].get("relations_established", 0) + 1
                return f"accepted as a member of {effect['org']}!"
            if org["membership"] == "Non-Member":
                org["membership"] = "Applied"
                return f"applied for membership in {effect['org']}"
            return f"{effect['org']} status unchanged"
        else:  # improve
            org["relation_score"] = org.get("relation_score", 0) + effect.get("delta", 1)
            return f"{effect['org']} relation score now {org['relation_score']}"
    if etype == "threat":
        key = effect["threat"]
        state["threat_levels"][key] = max(0, min(100, state["threat_levels"][key] + effect["delta"]))
        return f"{key} threat now {state['threat_levels'][key]}"
    if etype == "economy":
        key = effect["key"]
        state["economy"][key] = max(0, state["economy"][key] + effect["delta"]) if key != "inflation" else max(0.1, state["economy"][key] + effect["delta"])
        return f"{key.replace('_', ' ')} adjusted"
    return "no-op"


def execute_catalog_action(state, actor_name, action, spend=None):
    """Run one action_catalog.py entry: charge the cost, scale every effect
    by spend (or apply once, flat, for free actions), apply them, announce."""
    cost_type = action["cost_type"]
    if cost_type == "department":
        spend = float(spend or 0)
        problem = _dept_spend(state, action["department"], spend)
        if problem:
            return err(problem)
        scale = spend / 10_000_000
    elif cost_type == "treasury":
        spend = float(spend or 0)
        problem = _treasury_spend(state, spend)
        if problem:
            return err(problem)
        scale = spend / 10_000_000
    else:
        scale = 1.0

    details = []
    UNSCALED_TYPES = {"diplomacy_counter", "diplomacy_org"}
    for effect in action["effects"]:
        scaled_effect = dict(effect)
        if "delta" in scaled_effect and cost_type != "none" and effect["type"] not in UNSCALED_TYPES:
            scaled_effect["delta"] = scaled_effect["delta"] * scale
        details.append(_apply_effect(state, scaled_effect))

    cost_note = f" ({fmt_money(spend)} spent)" if cost_type != "none" else ""
    msg = f"{action['name']}{cost_note}: {'; '.join(details)}."
    announce(state, msg)
    return ok(msg)


# ---------------------------------------------------------------------------
# Live nation-profile stat editing engine
# ---------------------------------------------------------------------------

def _adjust_numeric_prefix(value_str, delta, min_val=None, max_val=None):
    """Nudge the first number found anywhere in a profile value string,
    keeping surrounding text intact — e.g. '87%' -> '88%', '8/1,000' ->
    '7/1,000', 'USD 8.5 Billion' -> 'USD 8.6 Billion'."""
    m = re.search(r"([-+]?[0-9][0-9,]*\.?[0-9]*)", value_str)
    if not m:
        return value_str, None, None
    num_str = m.group(1)
    old_num = float(num_str.replace(",", ""))
    new_num = old_num + delta
    if min_val is not None:
        new_num = max(min_val, new_num)
    if max_val is not None:
        new_num = min(max_val, new_num)
    decimals = len(num_str.split(".")[1]) if "." in num_str else (1 if abs(delta) < 1 else 0)
    comma_fmt = "," if "," in num_str else ""
    formatted = f"{new_num:{comma_fmt}.{decimals}f}"
    return f"{value_str[:m.start()]}{formatted}{value_str[m.end():]}", old_num, new_num


def bump_profile_stat(state, section, key, delta, min_val=None, max_val=None):
    stats = state["nation_profile"].setdefault(section, {})
    current = stats.get(key)
    if current is None:
        return None, None
    new_value, old_num, new_num = _adjust_numeric_prefix(str(current), delta, min_val, max_val)
    stats[key] = new_value
    return old_num, new_num


def _dept_spend(state, department, amount):
    """Deduct `amount` from a department's available (budget - spent), like
    creating a project does. Returns an error message or None on success."""
    if department not in state["departments"]:
        return f"Invalid department '{department}'."
    d = state["departments"][department]
    available = d["budget"] - d["spent"]
    if amount <= 0:
        return "Amount must be positive."
    if amount > available:
        return f"Department doesn't have enough remaining budget! Available: {fmt_money(available)}"
    d["spent"] += amount
    return None


def _treasury_spend(state, amount):
    if amount <= 0:
        return "Amount must be positive."
    if amount > state["economy"]["treasury"]:
        return f"Insufficient treasury funds! Have {fmt_money(state['economy']['treasury'])}."
    state["economy"]["treasury"] -= amount
    return None


# ---------------------------------------------------------------------------
# Department Secretary actions — spend department budget, move live stats
# ---------------------------------------------------------------------------

def public_health_initiative(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.HEALTHCARE.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Public Health", "Vaccination Coverage", 0.5 * scale, max_val=99.9)
    bump_profile_stat(state, "Social Welfare, Healthcare & Education", "Hospital Beds per 1,000", 0.05 * scale)
    bump_profile_stat(state, "Social Welfare, Healthcare & Education", "Infant Mortality", -0.1 * scale, min_val=2)
    msg = f"Public Health Initiative funded with {fmt_money(spend)}: vaccination coverage and hospital capacity improved, infant mortality reduced."
    announce(state, msg)
    return ok(msg)


def education_reform(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.EDUCATION.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Social Welfare, Healthcare & Education", "University Graduates", 0.3 * scale, max_val=60)
    bump_profile_stat(state, "Population & Demographics", "Literacy Rate", 0.2 * scale, max_val=99)
    msg = f"Education Reform funded with {fmt_money(spend)}: literacy rate and university graduation rate improved."
    announce(state, msg)
    return ok(msg)


def infrastructure_upgrade(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.INFRASTRUCTURE.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Infrastructure & Connectivity", "Internet Penetration", 0.4 * scale, max_val=99)
    bump_profile_stat(state, "Infrastructure & Connectivity", "Public Transport Coverage", 0.5 * scale, max_val=90)
    msg = f"Infrastructure Upgrade funded with {fmt_money(spend)}: internet penetration and public transport coverage improved."
    announce(state, msg)
    return ok(msg)


def housing_development(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.INFRASTRUCTURE.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Housing & Urban Development", "Slum Population", -0.3 * scale, min_val=1)
    bump_profile_stat(state, "Housing & Urban Development", "Affordable Housing Coverage", 0.4 * scale, max_val=80)
    msg = f"Housing Development Program funded with {fmt_money(spend)}: slum population reduced, affordable housing coverage expanded."
    announce(state, msg)
    return ok(msg)


def renewable_energy_investment(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.ENERGY.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Energy & Environment", "EV Penetration", 0.3 * scale, max_val=60)
    msg = f"Renewable Energy Investment funded with {fmt_money(spend)}: EV adoption rising, groundwork laid for lower emissions."
    announce(state, msg)
    return ok(msg)


def food_security_program(state, actor_name, spend):
    spend = float(spend)
    problem = _dept_spend(state, Department.AGRICULTURE.value, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Agriculture & Food Security", "Food Self-Sufficiency", 0.3 * scale, max_val=99)
    bump_profile_stat(state, "Agriculture & Food Security", "Agricultural Export Revenue", 0.05 * scale)
    msg = f"Food Security Program funded with {fmt_money(spend)}: food self-sufficiency and agricultural exports improved."
    announce(state, msg)
    return ok(msg)


# ---------------------------------------------------------------------------
# National-level actions — President/PM/Finance Minister/Admin, treasury-funded
# ---------------------------------------------------------------------------

def anti_corruption_crackdown(state, actor_name, spend):
    spend = float(spend)
    problem = _treasury_spend(state, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    bump_profile_stat(state, "Law Enforcement & Justice", "Conviction Rate", 1 * scale, max_val=95)
    bump_profile_stat(state, "Law Enforcement & Justice", "Crime Rate", -0.5 * scale, min_val=10)
    state["economy"]["economic_stability"] = max(0, state["economy"]["economic_stability"] - 2)
    msg = f"Anti-Corruption Crackdown funded with {fmt_money(spend)}: conviction rate up, crime rate down (some short-term instability)."
    announce(state, msg)
    return ok(msg)


def natural_disaster_strike(state):
    hit = random.choice([
        ("Housing & Urban Development", "Slum Population", 2, None, 40),
        ("Infrastructure & Connectivity", "Public Transport Coverage", -3, 5, None),
        ("Tourism & Culture", "Tourist Arrivals", -5, 1, None),
    ])
    section, key, delta, min_val, max_val = hit
    bump_profile_stat(state, section, key, delta, min_val, max_val)
    state["threat_levels"][ThreatType.NATURAL_DISASTERS.value] = min(100, state["threat_levels"][ThreatType.NATURAL_DISASTERS.value] + 25)
    msg = f"NATURAL DISASTER! A major event has struck, damaging '{key}' figures in {section} and raising the natural disaster threat level."
    announce(state, msg)
    return ok(msg)


def disaster_relief(state, actor_name, spend):
    spend = float(spend)
    problem = _treasury_spend(state, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    reduction = min(30, int(3 * scale))
    state["threat_levels"][ThreatType.NATURAL_DISASTERS.value] = max(0, state["threat_levels"][ThreatType.NATURAL_DISASTERS.value] - reduction)
    state["economy"]["economic_stability"] = min(100, state["economy"]["economic_stability"] + min(5, scale))
    msg = f"Disaster Relief funded with {fmt_money(spend)}: natural disaster threat level down {reduction} points, recovery underway."
    announce(state, msg)
    return ok(msg)


def trade_deal(state, actor_name, nation_name):
    match_name = next((k for k in state["nations"] if k.lower() == nation_name.lower()), None)
    if match_name is None:
        return err(f"Unknown nation '{nation_name}'. Available: {', '.join(state['nations'].keys())}")
    nation = state["nations"][match_name]
    if nation["relations"] < 50:
        return err(f"Relations with {match_name} are too low ({nation['relations']}/100) for a trade deal. Need at least 50.")
    boost = 0.01 * state["economy"]["gdp"]
    state["economy"]["trade_balance"] += boost
    nation["relations"] = min(100, nation["relations"] + 10)
    msg = f"Trade Deal signed with {match_name}! Trade balance improved by {fmt_money(boost)}, relations now {nation['relations']}/100."
    announce(state, msg)
    return ok(msg)


def foreign_aid(state, actor_name, nation_name):
    match_name = next((k for k in state["nations"] if k.lower() == nation_name.lower()), None)
    if match_name is None:
        return err(f"Unknown nation '{nation_name}'. Available: {', '.join(state['nations'].keys())}")
    nation = state["nations"][match_name]
    if nation["relations"] < 75:
        return err(f"{match_name} will only send aid to close allies. Relations must be at least 75 (currently {nation['relations']}).")
    aid_amount = 0.002 * nation["economy"]
    state["economy"]["treasury"] += aid_amount
    msg = f"{match_name} has sent a foreign aid package of {fmt_money(aid_amount)} to the treasury."
    announce(state, msg)
    return ok(msg)


def address_unrest(state, actor_name, spend):
    spend = float(spend)
    problem = _treasury_spend(state, spend)
    if problem:
        return err(problem)
    scale = spend / 10_000_000
    reduction = min(30, int(3 * scale))
    state["threat_levels"][ThreatType.LAWLESSNESS.value] = max(0, state["threat_levels"][ThreatType.LAWLESSNESS.value] - reduction)
    state["economy"]["economic_stability"] = min(100, state["economy"]["economic_stability"] + min(5, scale))
    msg = f"Unrest addressed with {fmt_money(spend)} in relief/policing spend: lawlessness threat down {reduction} points."
    announce(state, msg)
    return ok(msg)

