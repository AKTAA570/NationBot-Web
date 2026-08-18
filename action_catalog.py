"""
Action Catalog — a data table of role-gated actions, executed by one
generic engine in game_logic.py instead of hundreds of near-identical
hand-written functions. Every entry here is a real, playable action that
shows up on the Actions page for the roles listed, spends a real resource
(department budget or treasury), and moves a real, live stat.

Each action dict:
  id           unique string
  name         display name
  roles        list of account roles allowed to use it
  cost_type    "department" | "treasury" | "none"
  department   Department value, required when cost_type == "department"
  min_cost     suggested minimum spend shown as a UI placeholder
  effects      list of effect dicts (see apply_effect in game_logic.py):
                 {"type": "profile", "section", "key", "delta", "min", "max"}
                 {"type": "union", "union", "delta"}
                 {"type": "diplomacy_indicator", "key", "delta", "min", "max"}
                 {"type": "diplomacy_counter", "key", "delta"}
                 {"type": "diplomacy_org", "org", "action": "apply"|"improve"}
                 {"type": "threat", "threat", "delta"}
                 {"type": "economy", "key", "delta"}
               `delta` is the effect at a spend of $10,000,000 (cost_type
               "department"/"treasury"); for cost_type "none" it's applied
               once, flat, per use.
  flavor       one-line description shown in the UI
"""
from game_data import (
    Department, ThreatType, NATION_PROFILE_DEFAULT, INTEREST_GROUPS_DEFAULT, DIPLOMACY_DEFAULT,
)

# (section, key, sign) — sign=+1 means "higher is better" (positive delta improves
# it), sign=-1 means "lower is better" (positive delta still improves it, but is
# subtracted from the stat). min/max clamps keep things from running away.
_DEPT_STAT_TARGETS = {
    "Healthcare Secretary": {
        "section_defaults": {"min": 0, "max": 100},
        "stats": [
            ("Healthcare", "Doctors per 1,000", +1, 0.02, 0, 12),
            ("Healthcare", "Nurses per 1,000", +1, 0.05, 0, 20),
            ("Healthcare", "Hospital Beds per 1,000", +1, 0.03, 0, 15),
            ("Healthcare", "ICU Beds per 100,000", +1, 0.1, 0, 30),
            ("Healthcare", "Infant Mortality", -1, 0.15, 2, 100),
            ("Healthcare", "Maternal Mortality", -1, 0.5, 3, 200),
            ("Healthcare", "Vaccination Coverage", +1, 0.4, 0, 99.9),
            ("Healthcare", "National Hospitals", +1, 1, 0, 2000),
            ("Healthcare", "Community Clinics", +1, 3, 0, 5000),
            ("Healthcare", "Mental Health Facilities", +1, 0.5, 0, 500),
            ("Healthcare", "Emergency Response Teams", +1, 1, 0, 1000),
            ("Healthcare", "Telemedicine", +1, 0.5, 0, 99),
            ("Major Diseases", "Heart Disease", -1, 0.1, 5, 40),
            ("Major Diseases", "Cancer", -1, 0.1, 5, 35),
            ("Major Diseases", "Stroke", -1, 0.1, 3, 20),
            ("Major Diseases", "Diabetes", -1, 0.08, 2, 25),
            ("Major Diseases", "Hypertension", -1, 0.15, 10, 45),
            ("Major Diseases", "Obesity", -1, 0.1, 5, 35),
            ("Major Diseases", "Smoking Rate", -1, 0.15, 5, 45),
            ("Major Diseases", "Depression", -1, 0.05, 2, 20),
            ("Major Diseases", "Asthma", -1, 0.04, 1, 15),
            ("Major Diseases", "HIV Prevalence", -1, 0.01, 0.05, 2),
            ("Major Diseases", "Tuberculosis", -1, 0.3, 2, 60),
        ],
    },
    "Education Secretary": {
        "stats": [
            ("Education", "Literacy Rate", +1, 0.15, 0, 99.9),
            ("Education", "Adult Literacy", +1, 0.15, 0, 99.9),
            ("Education", "Youth Literacy", +1, 0.1, 0, 99.9),
            ("Education", "School Enrollment", +1, 0.2, 0, 99.9),
            ("Education", "University Enrollment", +1, 0.15, 0, 80),
            ("Education", "University Graduates", +1, 0.15, 0, 70),
            ("Education", "Vocational Training Enrollment", +1, 0.2, 0, 80),
            ("Education", "STEM Graduates Annually", +1, 10, 0, 20000),
            ("Education", "Digital Classrooms", +1, 0.4, 0, 99),
            ("Education", "Dropout Rate", -1, 0.1, 0.5, 20),
            ("Education", "Gender Parity Index", +1, 0.005, 0.5, 1.0),
            ("Education", "School Infrastructure Quality Index", +1, 0.3, 0, 100),
            ("Education", "Scholarship Recipients Annually", +1, 100, 0, 200000),
            ("Education", "Early Childhood Education Enrollment", +1, 0.3, 0, 95),
        ],
    },
    "Infrastructure Secretary": {
        "stats": [
            ("Public Services", "Electricity Access", +1, 0.1, 0, 100),
            ("Public Services", "Water Supply Access", +1, 0.1, 0, 100),
            ("Public Services", "Safe Drinking Water", +1, 0.1, 0, 100),
            ("Public Services", "Sewage Coverage", +1, 0.15, 0, 100),
            ("Public Services", "Waste Collection Coverage", +1, 0.15, 0, 100),
            ("Public Services", "Recycling Rate", +1, 0.2, 0, 90),
            ("Transportation", "Motorways", +1, 10, 0, 20000),
            ("Transportation", "National Roads", +1, 40, 0, 100000),
            ("Transportation", "Railways", +1, 10, 0, 15000),
            ("Transportation", "High-Speed Rail", +1, 3, 0, 3000),
            ("Transportation", "International Airports", +1, 0.05, 0, 30),
            ("Transportation", "Regional Airports", +1, 0.2, 0, 100),
            ("Transportation", "Commercial Seaports", +1, 0.05, 0, 40),
            ("Transportation", "Annual Port Cargo", +1, 2, 0, 800),
            ("Public Transport", "Population within 500m of Transit", +1, 0.2, 0, 99),
            ("Public Transport", "Public Transport Satisfaction", +1, 0.3, 0, 95),
            ("Public Transport", "Rail Punctuality", +1, 0.2, 0, 99),
            ("Public Transport", "Average Commute", -1, 0.05, 15, 90),
            ("Digital Development", "Internet Access", +1, 0.2, 0, 99.5),
            ("Digital Development", "Fiber Coverage", +1, 0.3, 0, 95),
            ("Digital Development", "5G Coverage", +1, 0.3, 0, 95),
            ("Digital Development", "Digital Government Services", +1, 0.3, 0, 99),
            ("Housing & Urban Development", "Home Ownership", +1, 0.1, 0, 85),
            ("Housing & Urban Development", "Average Apartment Size", +1, 0.1, 40, 150),
            ("Housing & Urban Development", "Homeless Rate", -1, 0.005, 0.02, 5),
            ("Housing & Urban Development", "New Housing Units Built Annually", +1, 50, 0, 200000),
            ("Housing & Urban Development", "Public Housing Units", +1, 500, 0, 5000000),
            ("Housing & Urban Development", "Affordable Housing Coverage", +1, 0.2, 0, 80),
            ("Housing & Urban Development", "Slum Population", -1, 0.1, 0.5, 40),
        ],
    },
    "Energy Secretary": {
        "stats": [
            ("Energy", "Power Generation", +1, 0.3, 0, 500),
            ("Energy", "Average Grid Reliability", +1, 0.02, 90, 99.99),
            ("Energy", "Renewable Energy", +1, 0.3, 0, 90),
            ("Energy", "Nuclear", +1, 0.1, 0, 40),
            ("Energy", "Solar", +1, 0.2, 0, 60),
            ("Environment", "Forested Area", +1, 0.05, 0, 60),
            ("Environment", "Coastal Erosion", -1, 0.005, 0.1, 3),
            ("Environment", "EV Penetration", +1, 0.15, 0, 60),
            ("Environment", "Energy Poverty Rate", -1, 0.08, 1, 30),
            ("Environment", "Grid Modernization Index", +1, 0.3, 0, 100),
            ("Energy", "Average Annual Blackout Time", -1, 0.05, 0.2, 20),
            ("Energy", "Natural Gas", -1, 0.15, 5, 60),
            ("Energy", "Hydropower Share", +1, 0.1, 0, 30),
            ("Energy", "Energy Storage Capacity", +1, 0.05, 0, 20),
            ("Energy", "Carbon Tax Revenue", +1, 3, 0, 5000),
        ],
    },
    "Agriculture Secretary": {
        "stats": [
            ("Agriculture & Food Security", "Food Self-Sufficiency", +1, 0.15, 0, 99.9),
            ("Agriculture & Food Security", "Agricultural Export Revenue", +1, 0.05, 0, 40),
            ("Agriculture & Food Security", "Irrigated Land Coverage", +1, 0.2, 0, 90),
            ("Agriculture & Food Security", "Crop Yield Index", +1, 0.3, 0, 100),
            ("Agriculture & Food Security", "Livestock Health Index", +1, 0.3, 0, 100),
            ("Agriculture & Food Security", "Fisheries Stock Health", +1, 0.3, 0, 100),
            ("Agriculture & Food Security", "Farm Subsidy Coverage", +1, 0.3, 0, 90),
            ("Agriculture & Food Security", "Organic Farming Share", +1, 0.15, 0, 50),
            ("Agriculture & Food Security", "Food Waste Reduction", +1, 0.2, 0, 80),
            ("Agriculture & Food Security", "Rural Income Index", +1, 0.3, 0, 100),
            ("Agriculture & Food Security", "Water Use Efficiency", +1, 0.2, 0, 95),
            ("Agriculture & Food Security", "Pesticide Reduction Progress", +1, 0.2, 0, 90),
            ("Agriculture & Food Security", "Agricultural Technology Adoption", +1, 0.25, 0, 90),
            ("Agriculture & Food Security", "Cold Storage Capacity Index", +1, 0.3, 0, 100),
            ("Agriculture & Food Security", "Arable Land", +1, 5, 0, 100000),
        ],
    },
    "Defense Secretary": {
        "stats": [
            ("Defense & Security", "Active Duty Personnel", +1, 30, 0, 500000),
            ("Defense & Security", "Reserve Personnel", +1, 20, 0, 300000),
            ("Defense & Security", "Military Modernization Index", +1, 0.3, 0, 100),
            ("Defense & Security", "Veteran Support Coverage", +1, 0.3, 0, 95),
            ("Defense & Security", "Domestic Arms Production", +1, 0.2, 0, 80),
            ("Defense & Security", "Border Security Index", +1, 0.3, 0, 100),
            ("Defense & Security", "Cyber Defense Readiness", +1, 0.3, 0, 100),
            ("Defense & Security", "Coast Guard Capacity", +1, 0.3, 0, 100),
            ("Defense & Security", "National Guard Readiness", +1, 0.3, 0, 100),
            ("Defense & Security", "Anti-Terrorism Readiness", +1, 0.3, 0, 100),
            ("Defense & Security", "Military Housing Coverage", +1, 0.25, 0, 95),
            ("Defense & Security", "Space & Satellite Capability", +1, 0.15, 0, 100),
            ("Defense & Security", "Defense Industrial Base Index", +1, 0.3, 0, 100),
            ("Law Enforcement & Justice", "National Police", +1, 15, 0, 100000),
            ("Law Enforcement & Justice", "Local Police", +1, 15, 0, 100000),
        ],
    },
}

_TIERED_DEPARTMENTS = {
    "Healthcare Secretary": Department.HEALTHCARE.value,
    "Education Secretary": Department.EDUCATION.value,
    "Energy Secretary": Department.ENERGY.value,
    "Agriculture Secretary": Department.AGRICULTURE.value,
    "Defense Secretary": Department.DEFENSE.value,
}
_SINGLE_TIER_DEPARTMENTS = {
    "Infrastructure Secretary": Department.INFRASTRUCTURE.value,
}

_UNION_DEPT_LINKS = {
    "Healthcare Secretary": ["Medical Association of Pacifica (MAP)"],
    "Education Secretary": ["Teachers' Federation (TFP)", "National Student Union (NSU)", "Youth Alliance of Pacifica (YAP)"],
    "Infrastructure Secretary": ["Association of Municipal Governments (AMG)"],
    "Energy Secretary": ["Environmental Protection League (EPL)"],
    "Agriculture Secretary": ["National Farmers' Federation (NFF)"],
    "Defense Secretary": ["Police Officers' Federation (POF)"],
}

_SLUG_RE_CHARS = " ()'/-.,%"


def _slug(text):
    out = text
    for ch in _SLUG_RE_CHARS:
        out = out.replace(ch, "_")
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_").lower()


def _build_department_actions():
    actions = []
    for role, dept in {**_TIERED_DEPARTMENTS, **_SINGLE_TIER_DEPARTMENTS}.items():
        spec = _DEPT_STAT_TARGETS[role]
        tiered = role in _TIERED_DEPARTMENTS
        for section, key, sign, per10m, minv, maxv in spec["stats"]:
            base_id = f"{_slug(role)}_{_slug(section)}_{_slug(key)}"
            tiers = [("Community Program", 1.0, 5_000_000)] if not tiered else [
                ("Community Program", 1.0, 5_000_000),
                ("National Initiative", 2.3, 20_000_000),
            ]
            for tier_name, mult, min_cost in tiers:
                actions.append({
                    "id": f"{base_id}_{_slug(tier_name)}",
                    "name": f"{tier_name}: {key}",
                    "roles": [role],
                    "cost_type": "department",
                    "department": dept,
                    "min_cost": min_cost,
                    "effects": [{"type": "profile", "section": section, "key": key,
                                 "delta": sign * per10m * mult, "min": minv, "max": maxv}],
                    "flavor": f"Spend {role.replace(' Secretary', '')} department funds to move '{key}' ({section}).",
                })
        # one union-approval action per linked interest group
        for union in _UNION_DEPT_LINKS.get(role, []):
            actions.append({
                "id": f"{_slug(role)}_engage_{_slug(union)}",
                "name": f"Engage {union.split('(')[0].strip()}",
                "roles": [role],
                "cost_type": "department",
                "department": dept,
                "min_cost": 5_000_000,
                "effects": [{"type": "union", "union": union, "delta": 1.5}],
                "flavor": f"Meet with {union} leadership to improve their standing with the government.",
            })
    return actions


_NATIONAL_ROLES = ["Admin", "President", "Prime Minister", "Finance Minister"]


def _build_national_actions():
    actions = []

    # One outreach action per interest group (any of the 14).
    for union in INTEREST_GROUPS_DEFAULT.keys():
        actions.append({
            "id": f"national_outreach_{_slug(union)}",
            "name": f"National Outreach: {union.split('(')[0].strip()}",
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 5_000_000,
            "effects": [{"type": "union", "union": union, "delta": 1.2}],
            "flavor": f"Treasury-funded outreach campaign to improve relations with {union}.",
        })

    # Diplomacy: apply for / improve standing with each organization.
    for org in DIPLOMACY_DEFAULT["organizations"].keys():
        actions.append({
            "id": f"diplomacy_apply_{_slug(org)}",
            "name": f"Apply for Membership: {org}",
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 10_000_000,
            "effects": [{"type": "diplomacy_org", "org": org, "action": "apply"}],
            "flavor": f"Formally apply to join {org}. Only affects orgs Pacifica hasn't applied to yet.",
        })
        actions.append({
            "id": f"diplomacy_improve_{_slug(org)}",
            "name": f"Strengthen Ties: {org}",
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 5_000_000,
            "effects": [{"type": "diplomacy_org", "org": org, "action": "improve", "delta": 5}],
            "flavor": f"Diplomatic effort to raise Pacifica's relation score with {org}.",
        })

    # Diplomacy indicators (direct)
    for key, label in [
        ("international_recognition", "International Recognition"),
        ("global_diplomatic_influence", "Global Diplomatic Influence"),
        ("regional_influence", "Regional Influence"),
        ("diplomatic_network", "Diplomatic Network"),
        ("alliance_network", "Alliance Network"),
    ]:
        actions.append({
            "id": f"diplomacy_indicator_{key}",
            "name": f"Diplomatic Push: {label}",
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 10_000_000,
            "effects": [{"type": "diplomacy_indicator", "key": key, "delta": 0.8, "min": 0, "max": 100}],
            "flavor": f"Dedicated diplomatic effort to raise {label}.",
        })
    actions.append({
        "id": "diplomacy_indicator_isolation",
        "name": "Reduce International Isolation",
        "roles": _NATIONAL_ROLES,
        "cost_type": "treasury",
        "min_cost": 10_000_000,
        "effects": [{"type": "diplomacy_indicator", "key": "international_isolation", "delta": -0.8, "min": 0, "max": 100}],
        "flavor": "Diplomatic outreach specifically aimed at reducing Pacifica's isolation.",
    })

    # Diplomacy counters — one-time-feeling, flat-effect actions.
    for key, label, delta in [
        ("relations_established", "Establish New Diplomatic Relations", 1),
        ("embassies_abroad", "Open an Embassy Abroad", 1),
        ("foreign_embassies", "Invite a Foreign Embassy", 1),
        ("trade_agreements", "Sign a New Trade Agreement", 1),
        ("formal_alliances", "Negotiate a Formal Alliance", 1),
        ("military_alliances", "Negotiate a Military Alliance", 1),
        ("mutual_defense_treaties", "Sign a Mutual Defense Treaty", 1),
    ]:
        actions.append({
            "id": f"diplomacy_counter_{key}",
            "name": label,
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 15_000_000,
            "effects": [{"type": "diplomacy_counter", "key": key, "delta": delta}],
            "flavor": f"{label} — a concrete step for a newly established state building its foreign footprint.",
        })

    # Social indices (numeric ones only — skip the two qualitative text fields).
    social_targets = [
        ("Street Anger Index", -1), ("Political Polarization", -1), ("Government Trust", +1),
        ("Institutional Trust", +1), ("Crime Concern", -1), ("Economic Confidence", +1),
        ("Consumer Confidence", +1), ("Business Confidence", +1), ("Social Stability Index", +1),
        ("National Unity Index", +1), ("Corruption Perception", -1), ("Press Freedom Index", +1),
    ]
    for key, sign in social_targets:
        actions.append({
            "id": f"national_social_{_slug(key)}",
            "name": f"National Policy: {key}",
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 10_000_000,
            "effects": [{"type": "profile", "section": "Social Indices", "key": key,
                         "delta": sign * 0.5, "min": 0, "max": 100}],
            "flavor": f"National-level program targeting {key.lower()}.",
        })

    # A handful of economy-level national policy levers.
    for key, label, sign, per10m in [
        ("inflation", "Monetary Tightening", -1, 0.02),
        ("economic_stability", "Economic Stimulus Package", +1, 0.3),
        ("reserves", "Reserve Fund Contribution", +1, 1.0),
        ("trade_balance", "Export Promotion Drive", +1, 0.01),
    ]:
        actions.append({
            "id": f"national_economy_{key}",
            "name": label,
            "roles": _NATIONAL_ROLES,
            "cost_type": "treasury",
            "min_cost": 10_000_000,
            "effects": [{"type": "economy", "key": key, "delta": sign * per10m}],
            "flavor": f"National economic policy lever affecting {key.replace('_', ' ')}.",
        })

    return actions


def build_action_catalog():
    return _build_department_actions() + _build_national_actions()


ACTION_CATALOG = build_action_catalog()
ACTION_CATALOG_BY_ID = {a["id"]: a for a in ACTION_CATALOG}


def actions_for_role(role):
    return [a for a in ACTION_CATALOG if role in a["roles"]]


def catalog_role_groups():
    """Roles worth showing their own tab on the Actions page, in a sensible order."""
    return list(_TIERED_DEPARTMENTS.keys()) + list(_SINGLE_TIER_DEPARTMENTS.keys()) + ["National (President/PM/Finance Minister/Admin)"]


def actions_for_group(group_label):
    if group_label.startswith("National"):
        return [a for a in ACTION_CATALOG if set(a["roles"]) == set(_NATIONAL_ROLES)]
    return actions_for_role(group_label)
