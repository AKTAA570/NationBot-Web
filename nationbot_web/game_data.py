"""
Static game data and the default game_state factory.

Ported directly from the original Discord bot's game_data.py. Nothing here
depends on discord.py, so it works unchanged in the web app.
"""
from datetime import datetime, timedelta
from enum import Enum


class Department(Enum):
    DEFENSE = "Defense"
    HEALTHCARE = "Healthcare"
    EDUCATION = "Education"
    INFRASTRUCTURE = "Infrastructure"
    ENERGY = "Energy"
    AGRICULTURE = "Agriculture"


class Branch(Enum):
    ARMY = "Army"
    NAVY = "Navy"
    AIR_FORCE = "Air Force"


class ThreatType(Enum):
    MILITARY = "military"
    LAWLESSNESS = "lawlessness"
    NATURAL_DISASTERS = "natural_disasters"
    ECONOMIC_CRISIS = "economic_crisis"
    FOREIGN_THREATS = "foreign_threats"


DEPT_SECRETARY_ROLES = {
    "Defense Secretary": Department.DEFENSE.value,
    "Healthcare Secretary": Department.HEALTHCARE.value,
    "Education Secretary": Department.EDUCATION.value,
    "Infrastructure Secretary": Department.INFRASTRUCTURE.value,
    "Energy Secretary": Department.ENERGY.value,
    "Agriculture Secretary": Department.AGRICULTURE.value,
}

POLITICAL_ROLE_NAMES = ["President", "Prime Minister", "MP", "OC Leader", "Secretary of Defense"]

ADMIN_ASSIGNABLE_ROLES = sorted(set(
    ["Admin", "President", "Prime Minister", "MP", "OC Leader", "Secretary of Defense",
     "Finance Minister", "Department Secretary", "Justice", "Journalist"]
    + list(DEPT_SECRETARY_ROLES.keys())
))

# ---------------------------------------------------------------------------
# Judiciary / Legislature / civics configuration
# ---------------------------------------------------------------------------

MAX_JUSTICES = 7
IMPEACHMENT_CONVICT_FRACTION = 2 / 3
VETO_OVERRIDE_FRACTION = 2 / 3

DEFAULT_TERM_LENGTH_DAYS = {"president": 120, "prime_minister": 120}
DEFAULT_TERM_LIMITS = {"president": 2, "prime_minister": 3}

# Curated bill templates MPs/President/PM can introduce. Effects reuse the
# exact same effect-dict format as action_catalog.py, so signing a bill into
# law runs through the same apply-effect engine as any catalog action.
BILL_TEMPLATES = [
    {"id": "min_wage_hike", "title": "Minimum Wage Increase Act", "category": "Economic",
     "description": "Raises the minimum wage and mandates a review of low-income support programs.",
     "effects": [{"type": "profile", "section": "Social Indices", "key": "Government Trust", "delta": 2, "min": 0, "max": 100},
                 {"type": "economy", "key": "economic_stability", "delta": -1}]},
    {"id": "tax_reform", "title": "Progressive Tax Reform Act", "category": "Economic",
     "description": "Restructures the tax code to be more progressive.",
     "effects": [{"type": "profile", "section": "Social Indices", "key": "Business Confidence", "delta": -2, "min": 0, "max": 100},
                 {"type": "profile", "section": "Social Indices", "key": "Consumer Confidence", "delta": 2, "min": 0, "max": 100}]},
    {"id": "healthcare_expansion", "title": "Universal Healthcare Expansion Act", "category": "Healthcare",
     "description": "Expands public healthcare coverage toward universal access.",
     "effects": [{"type": "profile", "section": "Healthcare", "key": "Vaccination Coverage", "delta": 3, "min": 0, "max": 99.9},
                 {"type": "economy", "key": "treasury", "delta": -2_000_000_000}]},
    {"id": "education_funding", "title": "Public Education Funding Act", "category": "Education",
     "description": "Increases funding for public schools and universities.",
     "effects": [{"type": "profile", "section": "Education", "key": "School Enrollment", "delta": 2, "min": 0, "max": 99.9}]},
    {"id": "environmental_protection", "title": "Environmental Protection Act", "category": "Environment",
     "description": "Sets stricter environmental protections and emissions standards.",
     "effects": [{"type": "profile", "section": "Environment", "key": "Grid Modernization Index", "delta": 3, "min": 0, "max": 100},
                 {"type": "profile", "section": "Social Indices", "key": "Business Confidence", "delta": -1, "min": 0, "max": 100}]},
    {"id": "criminal_justice_reform", "title": "Criminal Justice Reform Act", "category": "Criminal Justice",
     "description": "Reforms sentencing guidelines and expands rehabilitation programs.",
     "effects": [{"type": "profile", "section": "Law Enforcement & Justice", "key": "Conviction Rate", "delta": -1, "min": 0, "max": 100},
                 {"type": "profile", "section": "Social Indices", "key": "Institutional Trust", "delta": 2, "min": 0, "max": 100}]},
    {"id": "anti_corruption_act", "title": "Anti-Corruption Transparency Act", "category": "Constitutional",
     "description": "Mandates financial disclosure for public officials.",
     "effects": [{"type": "profile", "section": "Social Indices", "key": "Corruption Perception", "delta": -3, "min": 0, "max": 100},
                 {"type": "profile", "section": "Social Indices", "key": "Institutional Trust", "delta": 2, "min": 0, "max": 100}]},
    {"id": "press_freedom_act", "title": "Press Freedom Protection Act", "category": "Constitutional",
     "description": "Strengthens legal protections for journalists and independent media.",
     "effects": [{"type": "profile", "section": "Social Indices", "key": "Press Freedom Index", "delta": 4, "min": 0, "max": 100}]},
    {"id": "labor_rights_act", "title": "Labor Rights Protection Act", "category": "Social",
     "description": "Strengthens collective bargaining rights and workplace protections.",
     "effects": [{"type": "union", "union": "National Trade Union Confederation (NTUC)", "delta": 4},
                 {"type": "profile", "section": "Social Indices", "key": "Institutional Trust", "delta": 1, "min": 0, "max": 100}]},
    {"id": "immigration_reform", "title": "Immigration & Residency Reform Act", "category": "Social",
     "description": "Reforms immigration and residency pathways.",
     "effects": [{"type": "profile", "section": "Population & Demographics", "key": "Urbanization", "delta": 1, "min": 0, "max": 99}]},
    {"id": "defense_appropriations", "title": "Defense Appropriations Act", "category": "Defense",
     "description": "Increases funding for national defense modernization.",
     "effects": [{"type": "profile", "section": "Defense & Security", "key": "Military Modernization Index", "delta": 3, "min": 0, "max": 100},
                 {"type": "economy", "key": "treasury", "delta": -1_500_000_000}]},
    {"id": "agricultural_subsidy", "title": "Agricultural Subsidy Act", "category": "Economic",
     "description": "Expands subsidies for domestic agriculture.",
     "effects": [{"type": "union", "union": "National Farmers' Federation (NFF)", "delta": 4},
                 {"type": "profile", "section": "Agriculture & Food Security", "key": "Farm Subsidy Coverage", "delta": 3, "min": 0, "max": 90}]},
    {"id": "digital_rights_act", "title": "Digital Rights & Privacy Act", "category": "Constitutional",
     "description": "Establishes data privacy protections and digital rights.",
     "effects": [{"type": "profile", "section": "Digital Development", "key": "Digital Government Services", "delta": 2, "min": 0, "max": 99}]},
    {"id": "housing_affordability", "title": "Housing Affordability Act", "category": "Social",
     "description": "Expands rent controls and affordable housing requirements.",
     "effects": [{"type": "profile", "section": "Housing & Urban Development", "key": "Affordable Housing Coverage", "delta": 3, "min": 0, "max": 80},
                 {"type": "profile", "section": "Social Indices", "key": "Business Confidence", "delta": -1, "min": 0, "max": 100}]},
    {"id": "term_limits_amendment", "title": "Constitutional Term Limits Amendment", "category": "Constitutional",
     "description": "A symbolic constitutional amendment reaffirming term limits.",
     "effects": [{"type": "profile", "section": "Social Indices", "key": "National Unity Index", "delta": 2, "min": 0, "max": 100}]},
    {"id": "custom", "title": "Custom Bill", "category": "Other",
     "description": "A bill with no preset mechanical effect — pure record/roleplay.",
     "effects": []},
]

# ---------------------------------------------------------------------------
# Military reference data
# ---------------------------------------------------------------------------

military_units = {
    "JF-17 Thunder": {
        "type": "Fighter Jet", "branch": Branch.AIR_FORCE.value, "origin": "Pakistan/China",
        "cost": 25000000, "maintenance": 500000, "readiness_impact": 2,
        "combat_power": 85, "range": 1200, "crew": 1
    },
    "F-35 Lightning II": {
        "type": "Stealth Fighter", "branch": Branch.AIR_FORCE.value, "origin": "USA",
        "cost": 80000000, "maintenance": 2000000, "readiness_impact": 5,
        "combat_power": 95, "range": 2200, "crew": 1
    },
    "T-90": {
        "type": "Main Battle Tank", "branch": Branch.ARMY.value, "origin": "Russia",
        "cost": 4500000, "maintenance": 100000, "readiness_impact": 3,
        "combat_power": 75, "range": 550, "crew": 3
    },
    "Arleigh Burke": {
        "type": "Destroyer", "branch": Branch.NAVY.value, "origin": "USA",
        "cost": 1800000000, "maintenance": 50000000, "readiness_impact": 8,
        "combat_power": 90, "range": 4400, "crew": 300
    },
    "Soldier": {
        "type": "Infantry", "branch": Branch.ARMY.value, "origin": "Domestic",
        "cost": 50000, "maintenance": 10000, "readiness_impact": 1,
        "combat_power": 10, "range": 0, "crew": 1
    },
}

military_bases_catalog = {
    "Fort Sentinel": {"type": "Army Base", "location": "Northern Border", "capacity": 5000, "cost": 500000000},
    "Naval Station Horizon": {"type": "Navy Base", "location": "Eastern Coast", "capacity": 15, "cost": 1200000000},
    "Skyguard Airbase": {"type": "Air Force Base", "location": "Central Region", "capacity": 50, "cost": 800000000},
    "Coastal Defense Base": {"type": "Navy Base", "location": "Southern Coast", "capacity": 10, "cost": 900000000},
}

BASE_TYPE_TO_BRANCH = {
    "Army Base": Branch.ARMY.value,
    "Navy Base": Branch.NAVY.value,
    "Air Force Base": Branch.AIR_FORCE.value,
}

BRANCH_TO_BASE_LIST_KEY = {
    Branch.ARMY.value: "army_bases",
    Branch.NAVY.value: "navy_bases",
    Branch.AIR_FORCE.value: "air_force_bases",
}

# ---------------------------------------------------------------------------
# Septarchs / Territories
# ---------------------------------------------------------------------------

septarchs = {
    "Riverton": {
        "title": "Warden of Riverton", "capital": "Harborton", "type": "Modern State",
        "features": "Coastal trade and finance hub, government offices, maritime port",
        "economy": "Shipping, banking, light industry", "power": "Tides of Fortune",
        "description": "Can manipulate water and currents in harbors/seas, and 'weigh' probability like shifting trade winds.",
        "role": "Naval defense, fortune manipulation in both economy and battle.",
        "weakness": "Their luck powers are subtle and inconsistent; probability bends but doesn't guarantee outcomes. Away from the coast, their water control is limited.",
        "power_level": 8, "specialty": ["naval", "economic"]
    },
    "Lakeshire": {
        "title": "Warden of Lakeshire", "capital": "Greystone", "type": "Modern State",
        "features": "Inland plains, agriculture, small towns",
        "economy": "Farming, food processing, some manufacturing", "power": "Verdant Dominion",
        "description": "Mastery over land and life: can heal allies, cause plants to grow rapidly and entangle foes, and summon spectral beasts of burden.",
        "role": "Healer, battlefield control, guardian of the food supply.",
        "weakness": "Dependent on natural terrain; weak in barren or urban settings where soil is poor and plants are scarce.",
        "power_level": 7, "specialty": ["agriculture", "healing"]
    },
    "Marindale": {
        "title": "Warden of Marindale", "capital": "Bayport", "type": "Modern State",
        "features": "Coastal region, commerce, naval presence, tourism",
        "economy": "Port trade, tourism, fisheries", "power": "Dominion of the Deep",
        "description": "Absolute command of marine elements: tides, storms, sea creatures, and water illusions. Can shroud fleets or cities with Harbor's Veil.",
        "role": "Supreme naval commander, master of sea magic.",
        "weakness": "Their power is weaker inland — the further from the ocean, the more taxing it is to summon storms or sustain illusions.",
        "power_level": 9, "specialty": ["naval", "tourism"]
    },
    "Brantholme": {
        "title": "Warden of Brantholme", "capital": "Harboris", "type": "Ancient State",
        "features": "Coastal hub with older architecture, historical port",
        "economy": "Trade heritage, small tourism, crafts", "power": "Echoes of the Ancients",
        "description": "Can summon spirits of sailors, warriors, and traders from the past, or call forth relics of bygone ages to aid them.",
        "role": "Summoner, historian-mage, spiritual anchor of the Septarch.",
        "weakness": "Spirits are unreliable — they fade quickly, may refuse orders, or carry ancient grudges that disrupt battle plans.",
        "power_level": 7, "specialty": ["historical", "spiritual"]
    },
    "Silvaris": {
        "title": "Warden of Silvaris", "capital": "Baymaris", "type": "Ancient State",
        "features": "Coastal/fishing region with historical charm and traditions",
        "economy": "Fisheries, artisanal goods, some tourism", "power": "Soulforge",
        "description": "Can imbue ordinary objects with temporary magical properties (weapons that burn with ocean-fire, nets that trap spirits, charms that ward off harm).",
        "role": "Enchanter, armorer, battlefield enhancer.",
        "weakness": "Their enchantments are short-lived — objects lose their magic quickly, forcing them to constantly work mid-battle.",
        "power_level": 6, "specialty": ["crafting", "enchantment"]
    }
}

territories = {
    "Eminara": {
        "title": "Warden of Eminara", "capital": "Concordia City", "type": "Central District",
        "features": "Seat of government, national assembly, presidential palace, supreme court, major embassies, central business district",
        "economy": "Administration, diplomacy, finance, services", "power": "Seal of Order",
        "description": "Can project barriers of law and command: bind someone with oaths, dispel chaotic or unlawful magic, and enforce ceasefire zones.",
        "role": "Arbiter, shield, anti-magic countermeasure.",
        "weakness": "Their power collapses in the presence of true anarchy — riots, lawless battlefields, or when no authority is recognized.",
        "power_level": 8, "specialty": ["law", "order"]
    },
    "Aurelion": {
        "title": "Warden of Aurelion", "capital": "Aerodome", "type": "Aeronvale Territory",
        "features": "Executive offices, federal ministries, corporate headquarters, aeronautical heritage district",
        "economy": "Business hub (commerce, finance, technology), government administration, aeronautics research, tourism",
        "power": "Celestial Ascent",
        "description": "True mastery of sky and storm: flight, wind-shaping, lightning strikes, and limited gravity manipulation. With Eye of the Horizon, can glimpse possible futures.",
        "role": "Supreme aerial combatant, strategist, and visionary protector.",
        "weakness": "Their foresight is blurred by unpredictability — against chaotic foes, tricksters, or rapidly shifting events, their visions fracture.",
        "power_level": 9, "specialty": ["aerial", "strategic"]
    }
}

ALL_WARDEN_TERRITORIES = {**septarchs, **territories}

threat_types = {
    ThreatType.MILITARY.value: {
        "name": "Military Threat",
        "description": "Rebel forces, foreign invaders, or rogue military units threatening the realm.",
        "vulnerabilities": ["aerial", "strategic", "naval"],
        "resistances": ["healing", "crafting"]
    },
    ThreatType.LAWLESSNESS.value: {
        "name": "Lawlessness",
        "description": "Civil unrest, crime waves, or breakdown of social order.",
        "vulnerabilities": ["law", "order"],
        "resistances": ["spiritual", "enchantment"]
    },
    ThreatType.NATURAL_DISASTERS.value: {
        "name": "Natural Disaster",
        "description": "Storms, earthquakes, or other natural catastrophes threatening the realm.",
        "vulnerabilities": ["healing", "spiritual"],
        "resistances": ["economic", "tourism"]
    },
    ThreatType.ECONOMIC_CRISIS.value: {
        "name": "Economic Crisis",
        "description": "Market collapse, trade disputes, or resource shortages.",
        "vulnerabilities": ["economic", "crafting"],
        "resistances": ["agriculture", "naval"]
    },
    ThreatType.FOREIGN_THREATS.value: {
        "name": "Foreign Threat",
        "description": "Diplomatic incidents, espionage, or external political pressure.",
        "vulnerabilities": ["diplomatic", "strategic"],
        "resistances": ["agriculture", "tourism"]
    }
}

CRISIS_TEMPLATES = {
    "military": ("Border Skirmish", "military"),
    "lawlessness": ("Crime Wave", "lawlessness"),
    "natural_disasters": ("Severe Flooding", "natural_disasters"),
    "economic_crisis": ("Market Crash", "economic_crisis"),
    "foreign_threats": ("Diplomatic Incident", "foreign_threats"),
}

AUDIT_FINDINGS = [
    "All expenditures accounted for. No irregularities found.",
    "Minor discrepancies found in procurement records; recommend tighter oversight.",
    "Significant overspending detected relative to allocated budget.",
    "Funds diverted to an unauthorized project were identified and flagged.",
]

SCANDAL_TEMPLATES = [
    ("Embezzlement Allegations", 15, "economic_stability"),
    ("Bribery Investigation", 10, "economic_stability"),
    ("Contract Rigging Exposed", 12, "economic_stability"),
    ("Nepotism Scandal", 8, "economic_stability"),
]

PROJECT_STATUSES = ["Planning", "In Progress", "On Hold", "Completed", "Cancelled"]

REST_ENERGY_PER_HOUR = 5
BATTLE_ENERGY_COST = 20
CHALLENGE_COOLDOWN_HOURS = 24
ONLINE_THRESHOLD_MINUTES = 5

ELECTABLE_OFFICES = ["president", "prime_minister", "mp"]

# ---------------------------------------------------------------------------
# Nation Profile — seeded from the Republic of Pacifica reference document.
# Organized as {section_title: {stat_label: value}}. Admin can edit any
# existing value or add new stat rows from the Profile page; a handful of
# fields (GDP, treasury, military unit counts, threat levels) are instead
# read live from state["economy"] / state["military"] / state["threat_levels"]
# so they can't drift out of sync with the actual game numbers.
# ---------------------------------------------------------------------------

NATION_PROFILE_DEFAULT = {
    "Overview": {
        "Nation Name": "Republic of Pacifica",
        "Capital": "Eminara (Capital Territory)",
        "Area": "184,000 sq km",
        "Official Language": "Pacifican (Latin-based)",
        "Government": "Presidential Democracy",
        "Currency": "Pacifican Aquan (P$)",
        "Timezone": "Pacifica Standard Time (UTC+10)",
        "Statehood": "Newly Established",
    },
    "Population & Demographics": {
        "Total Population": "16,000,000",
        "Median Age": "28",
        "Urbanization": "68%",
        "Ethnic Composition": "Pacifican 70%, Indian diaspora 12%, Others 18%",
        "Religion": "Christianity 52%, Hinduism 13%, Islam 17%, Secular/Other 18%",
        "Life Expectancy": "78",
        "Youth (0-24)": "39%",
    },
    "Education": {
        "Literacy Rate": "93.1%",
        "Adult Literacy": "91.8%",
        "Youth Literacy": "97.2%",
        "School Enrollment": "89.7%",
        "University Enrollment": "32.6%",
        "University Graduates": "25%",
        "Education Spending": "5.8% of GDP",
        "Gender Parity Index": "0.89",
        "Vocational Training Enrollment": "35%",
        "STEM Graduates Annually": "3,600",
        "Teacher-to-Student Ratio": "1:22",
        "Digital Classrooms": "41%",
        "Dropout Rate": "6.8%",
        "School Infrastructure Quality Index": "58/100",
        "Scholarship Recipients Annually": "42,000",
        "Early Childhood Education Enrollment": "61%",
    },
    "Healthcare": {
        "Universal Healthcare Coverage": "No (mixed public/private)",
        "Doctors per 1,000": "2.1",
        "Nurses per 1,000": "5.8",
        "Hospital Beds per 1,000": "2.9",
        "ICU Beds per 100,000": "7.6",
        "Infant Mortality": "15.7 per 1,000 births",
        "Maternal Mortality": "42 per 100,000 births",
        "Vaccination Coverage": "88.4%",
        "National Hospitals": "410",
        "Community Clinics": "1,020",
        "Mental Health Facilities": "55 nationwide",
        "Emergency Response Teams": "109",
        "Telemedicine": "48% of households",
    },
    "Major Diseases": {
        "Heart Disease": "21.7% of deaths",
        "Cancer": "18.9% of deaths",
        "Stroke": "11.8% of deaths",
        "Diabetes": "10.6% of adults",
        "Hypertension": "31.4% of adults",
        "Obesity": "17.8%",
        "Smoking Rate": "27.6%",
        "Depression": "8.4%",
        "Asthma": "6.7%",
        "Seasonal Influenza": "Moderate",
        "HIV Prevalence": "0.31%",
        "Tuberculosis": "31 per 100,000",
        "Malaria": "Eliminated",
    },
    "Public Services": {
        "Electricity Access": "98.7%",
        "Water Supply Access": "96.2%",
        "Safe Drinking Water": "94.8%",
        "Sewage Coverage": "87.2%",
        "Waste Collection Coverage": "86.4%",
        "Recycling Rate": "24.7%",
    },
    "Energy": {
        "Power Generation": "152 TWh/year",
        "Peak Demand": "24.8 GW",
        "Average Grid Reliability": "99.21%",
        "Average Annual Blackout Time": "6.9 hours/customer",
        "Renewable Energy": "31.4%",
        "Natural Gas": "47.8%",
        "Nuclear": "8.6%",
        "Solar": "12.2%",
        "Hydropower Share": "6.4%",
        "Energy Storage Capacity": "2.1 GWh",
        "Carbon Tax Revenue": "USD 340 Million",
    },
    "Environment": {
        "Carbon Reduction Target": "-25% by 2035",
        "Forested Area": "32%",
        "Water Stress": "Severe inland, moderate coastal",
        "Coastal Erosion": "1.5 m/year",
        "EV Penetration": "9%",
        "Energy Poverty Rate": "11.4%",
        "Grid Modernization Index": "38/100",
    },
    "Transportation": {
        "Motorways": "6,180 km",
        "National Roads": "41,700 km",
        "Railways": "4,860 km",
        "High-Speed Rail": "420 km",
        "Metro Systems": "4 cities",
        "Tram Systems": "6 cities",
        "International Airports": "8",
        "Regional Airports": "24",
        "Commercial Seaports": "15",
        "Annual Port Cargo": "241 million tonnes",
    },
    "Public Transport": {
        "Population within 500m of Transit": "78.6%",
        "Public Transport Satisfaction": "63.8%",
        "Rail Punctuality": "87.4%",
        "Average Commute": "42 minutes",
    },
    "Digital Development": {
        "Internet Access": "86.3%",
        "Fiber Coverage": "62.7%",
        "5G Coverage": "71.8%",
        "Smartphone Ownership": "82.6%",
        "Digital Government Services": "68.4%",
        "AI Adoption": "28% of medium-large enterprises",
        "Startups": "1,900",
        "Research Funding": "USD 450 Million",
    },
    "Housing & Urban Development": {
        "Home Ownership": "61.8%",
        "Average Household Size": "3.4",
        "Average Apartment Size": "74 m2",
        "Homeless Rate": "0.31%",
        "New Housing Units Built Annually": "45,000",
        "Public Housing Units": "1,200,000",
        "Affordable Housing Coverage": "28% of urban population",
        "Slum Population": "7% of urban residents",
    },
    "Tourism & Culture": {
        "Tourist Arrivals": "23,200,000/year",
        "Tourism Revenue": "USD 4.8 Billion",
        "Hotels & Resorts": "1,350 (90,000 beds, 71% occupancy)",
        "UNESCO World Heritage Sites": "3",
        "Key Attractions": "Marindale resorts, North Tique mountains, Silvaris eco-parks",
    },
    "Agriculture & Food Security": {
        "Arable Land": "46,000 sq km",
        "Food Self-Sufficiency": "92%",
        "Agricultural Export Revenue": "USD 8.5 Billion",
        "Irrigated Land Coverage": "40.2%",
        "Crop Yield Index": "68/100",
        "Livestock Health Index": "72/100",
        "Fisheries Stock Health": "61/100",
        "Agricultural Employment": "18.5%",
        "Farm Subsidy Coverage": "34%",
        "Organic Farming Share": "9.6%",
        "Food Waste Reduction": "22%",
        "Rural Income Index": "54/100",
        "Water Use Efficiency": "58%",
        "Pesticide Reduction Progress": "17%",
        "Agricultural Technology Adoption": "29%",
        "Cold Storage Capacity Index": "44/100",
        "Agricultural Research Funding": "USD 120 Million",
    },
    "Defense & Security": {
        "Active Duty Personnel": "60,000",
        "Reserve Personnel": "24,000",
        "Defense Spending": "3.1% of GDP",
        "Military Modernization Index": "47/100",
        "Veteran Support Coverage": "52%",
        "Domestic Arms Production": "18%",
        "Border Security Index": "61/100",
        "Cyber Defense Readiness": "44/100",
        "Coast Guard Capacity": "56/100",
        "National Guard Readiness": "63/100",
        "Intelligence Budget": "USD 1.2 Billion",
        "Anti-Terrorism Readiness": "58/100",
        "Military Housing Coverage": "49%",
        "Peacekeeping Contributions": "3 missions",
        "Space & Satellite Capability": "22/100",
        "Defense Industrial Base Index": "36/100",
    },
    "Law Enforcement & Justice": {
        "National Police": "18,500",
        "Local Police": "12,000",
        "Crime Rate": "38 per 1,000 population",
        "Conviction Rate": "72%",
        "Prison Population": "8,200",
    },
    "Social Indices": {
        "Street Anger Index": "53.7/100",
        "Protest Risk": "Moderate-High",
        "Strike Activity": "High",
        "Political Polarization": "54.8/100",
        "Government Trust": "46.3%",
        "Institutional Trust": "57.1%",
        "Crime Concern": "47.6/100",
        "Economic Confidence": "48.7/100",
        "Consumer Confidence": "51.4/100",
        "Business Confidence": "61.8/100",
        "Social Stability Index": "65.7/100",
        "National Unity Index": "68.2/100",
        "Corruption Perception": "46.8/100",
        "Press Freedom Index": "76.4/100",
    },
}

# Static, not admin-editable stats — this is a reference list of known
# national issues, shown for context on the Profile page.
NATION_PROBLEMS = [
    "Low voter turnout indicates limited political engagement",
    "Heavy reliance on tourism and shipping creates vulnerability to global shocks",
    "Poverty rate remains elevated; minimum wage struggles to meet urban cost of living",
    "Doctor ratio below WHO recommendations; mental health facilities insufficient",
    "Rural digital divide persists outside major fiber/5G corridors",
    "Housing shortage and overcrowding in Eminara; slum population remains significant",
    "Small active defense force limits rapid deployment capacity",
    "Street Anger Index and strike activity both elevated — labor relations are tense",
    "Newly established statehood means minimal international recognition and no formal alliances yet",
]

# ---------------------------------------------------------------------------
# Interest Groups — unions, trade bodies, and civic associations. Each has
# a membership count, a government approval rating (0-100), and a qualitative
# relationship with the government. National-level actions can shift these.
# ---------------------------------------------------------------------------

INTEREST_GROUPS_DEFAULT = {
    "National Trade Union Confederation (NTUC)": {"members": 5820000, "approval": 58.4, "relationship": "Neutral"},
    "Federation of Public Workers (FPW)": {"members": 2740000, "approval": 51.7, "relationship": "Opposed"},
    "United Business Association (UBA)": {"members": 931000, "approval": 64.8, "relationship": "Supportive"},
    "National Farmers' Federation (NFF)": {"members": 1080000, "approval": 61.2, "relationship": "Neutral"},
    "Youth Alliance of Pacifica (YAP)": {"members": 2140000, "approval": 55.6, "relationship": "Opposed"},
    "National Student Union (NSU)": {"members": 1370000, "approval": 57.9, "relationship": "Slightly Opposed"},
    "Association of Municipal Governments (AMG)": {"members": None, "approval": 68.3, "relationship": "Cooperative"},
    "Chamber of Commerce and Industry (CCI)": {"members": None, "approval": 67.2, "relationship": "Supportive"},
    "Environmental Protection League (EPL)": {"members": 1020000, "approval": 62.8, "relationship": "Neutral"},
    "National Consumers' Association (NCA)": {"members": 1740000, "approval": 66.1, "relationship": "Neutral"},
    "Police Officers' Federation (POF)": {"members": 192000, "approval": 55.7, "relationship": "Supportive"},
    "Medical Association of Pacifica (MAP)": {"members": 281000, "approval": 71.4, "relationship": "Neutral"},
    "Teachers' Federation (TFP)": {"members": 786000, "approval": 62.1, "relationship": "Slightly Opposed"},
    "Journalists' Union (JUP)": {"members": 64000, "approval": 51.8, "relationship": "Critical"},
}

RELATIONSHIP_LADDER = ["Critical", "Opposed", "Slightly Opposed", "Neutral", "Cooperative", "Supportive"]

# ---------------------------------------------------------------------------
# Diplomacy — Pacifica is a newly established state with minimal standing.
# ---------------------------------------------------------------------------

DIPLOMACY_DEFAULT = {
    "statehood": "Newly Established",
    "relations_established": 0,
    "formal_alliances": 0,
    "military_alliances": 0,
    "trade_agreements": 0,
    "mutual_defense_treaties": 0,
    "embassies_abroad": 3,
    "foreign_embassies": 3,
    "organizations": {
        "United Nations (UN)": {"membership": "Member", "relation_score": 0},
        "European Union (EU)": {"membership": "Non-Member", "relation_score": 0},
        "NATO": {"membership": "Non-Member", "relation_score": 0},
        "African Union (AU)": {"membership": "Not Yet Applied", "relation_score": 0},
        "Arab League": {"membership": "Not Yet Applied", "relation_score": 0},
        "Union for the Mediterranean (UfM)": {"membership": "Not Yet Applied", "relation_score": 0},
        "World Trade Organization (WTO)": {"membership": "Member", "relation_score": 0},
        "International Monetary Fund (IMF)": {"membership": "Member", "relation_score": 0},
        "World Bank": {"membership": "Member", "relation_score": 0},
        "WHO": {"membership": "Member", "relation_score": 0},
    },
    "indicators": {
        "international_recognition": 12.4,
        "global_diplomatic_influence": 4.8,
        "regional_influence": 3.1,
        "international_isolation": 86.7,
        "diplomatic_network": 3.7,
        "alliance_network": 0.0,
    },
}





# ---------------------------------------------------------------------------
# Other Nations — all 195 UN member/observer states, real names, so
# international actions (trade deals, foreign aid, war, nation lookups) are
# against real, recognizable countries rather than placeholder names.
# Every nation starts at relations=20 ("newly established statehood", per
# DIPLOMACY_DEFAULT above) — real diplomatic standing is built through
# gameplay (Trade Deal, Foreign Aid, war/peace), not assigned randomly.
# economy = approximate nominal GDP (USD); military_power = approximate
# active-duty personnel. Both are order-of-magnitude illustrative figures
# for game balance, not live real-world statistics.
# ---------------------------------------------------------------------------

NATIONS_DEFAULT = {
    "Algeria": {"military_power": 130000, "relations": 20, "economy": 240000000000},
    "Angola": {"military_power": 107000, "relations": 20, "economy": 90000000000},
    "Benin": {"military_power": 11000, "relations": 20, "economy": 20000000000},
    "Botswana": {"military_power": 9000, "relations": 20, "economy": 20000000000},
    "Burkina Faso": {"military_power": 11000, "relations": 20, "economy": 20000000000},
    "Burundi": {"military_power": 30000, "relations": 20, "economy": 3000000000},
    "Cabo Verde": {"military_power": 1200, "relations": 20, "economy": 2400000000},
    "Cameroon": {"military_power": 24000, "relations": 20, "economy": 48000000000},
    "Central African Republic": {"military_power": 9000, "relations": 20, "economy": 2500000000},
    "Chad": {"military_power": 33000, "relations": 20, "economy": 14000000000},
    "Comoros": {"military_power": 1000, "relations": 20, "economy": 1300000000},
    "Congo (Republic of the)": {"military_power": 10000, "relations": 20, "economy": 15000000000},
    "Democratic Republic of the Congo": {"military_power": 134000, "relations": 20, "economy": 65000000000},
    "Djibouti": {"military_power": 13000, "relations": 20, "economy": 4000000000},
    "Egypt": {"military_power": 440000, "relations": 20, "economy": 420000000000},
    "Equatorial Guinea": {"military_power": 2000, "relations": 20, "economy": 12000000000},
    "Eritrea": {"military_power": 200000, "relations": 20, "economy": 2600000000},
    "Eswatini": {"military_power": 3000, "relations": 20, "economy": 4600000000},
    "Ethiopia": {"military_power": 200000, "relations": 20, "economy": 160000000000},
    "Gabon": {"military_power": 5000, "relations": 20, "economy": 20000000000},
    "Gambia": {"military_power": 2500, "relations": 20, "economy": 2200000000},
    "Ghana": {"military_power": 15000, "relations": 20, "economy": 76000000000},
    "Guinea": {"military_power": 12000, "relations": 20, "economy": 20000000000},
    "Guinea-Bissau": {"military_power": 4400, "relations": 20, "economy": 1800000000},
    "Ivory Coast": {"military_power": 22000, "relations": 20, "economy": 78000000000},
    "Kenya": {"military_power": 25000, "relations": 20, "economy": 115000000000},
    "Lesotho": {"military_power": 2000, "relations": 20, "economy": 2200000000},
    "Liberia": {"military_power": 2000, "relations": 20, "economy": 4500000000},
    "Libya": {"military_power": 76000, "relations": 20, "economy": 45000000000},
    "Madagascar": {"military_power": 21000, "relations": 20, "economy": 16000000000},
    "Malawi": {"military_power": 10000, "relations": 20, "economy": 13000000000},
    "Mali": {"military_power": 33000, "relations": 20, "economy": 20000000000},
    "Mauritania": {"military_power": 16000, "relations": 20, "economy": 10000000000},
    "Mauritius": {"military_power": 2000, "relations": 20, "economy": 15000000000},
    "Morocco": {"military_power": 210000, "relations": 20, "economy": 150000000000},
    "Mozambique": {"military_power": 11000, "relations": 20, "economy": 21000000000},
    "Namibia": {"military_power": 9000, "relations": 20, "economy": 13000000000},
    "Niger": {"military_power": 15000, "relations": 20, "economy": 17000000000},
    "Nigeria": {"military_power": 143000, "relations": 20, "economy": 480000000000},
    "Rwanda": {"military_power": 33000, "relations": 20, "economy": 14000000000},
    "Sao Tome and Principe": {"military_power": 1000, "relations": 20, "economy": 600000000},
    "Senegal": {"military_power": 21000, "relations": 20, "economy": 30000000000},
    "Seychelles": {"military_power": 500, "relations": 20, "economy": 1900000000},
    "Sierra Leone": {"military_power": 15000, "relations": 20, "economy": 5000000000},
    "Somalia": {"military_power": 20000, "relations": 20, "economy": 11000000000},
    "South Africa": {"military_power": 73000, "relations": 20, "economy": 400000000000},
    "South Sudan": {"military_power": 200000, "relations": 20, "economy": 5000000000},
    "Sudan": {"military_power": 200000, "relations": 20, "economy": 50000000000},
    "Tanzania": {"military_power": 27000, "relations": 20, "economy": 79000000000},
    "Togo": {"military_power": 11000, "relations": 20, "economy": 8500000000},
    "Tunisia": {"military_power": 36000, "relations": 20, "economy": 50000000000},
    "Uganda": {"military_power": 45000, "relations": 20, "economy": 50000000000},
    "Zambia": {"military_power": 16000, "relations": 20, "economy": 30000000000},
    "Zimbabwe": {"military_power": 51000, "relations": 20, "economy": 26000000000},
    "Afghanistan": {"military_power": 150000, "relations": 20, "economy": 14000000000},
    "Armenia": {"military_power": 45000, "relations": 20, "economy": 20000000000},
    "Azerbaijan": {"military_power": 67000, "relations": 20, "economy": 78000000000},
    "Bahrain": {"military_power": 19000, "relations": 20, "economy": 44000000000},
    "Bangladesh": {"military_power": 165000, "relations": 20, "economy": 460000000000},
    "Bhutan": {"military_power": 10000, "relations": 20, "economy": 3000000000},
    "Brunei": {"military_power": 7000, "relations": 20, "economy": 15000000000},
    "Cambodia": {"military_power": 125000, "relations": 20, "economy": 30000000000},
    "China": {"military_power": 2035000, "relations": 20, "economy": 18000000000000},
    "Cyprus": {"military_power": 15000, "relations": 20, "economy": 33000000000},
    "Georgia": {"military_power": 37000, "relations": 20, "economy": 30000000000},
    "India": {"military_power": 1455000, "relations": 20, "economy": 3700000000000},
    "Indonesia": {"military_power": 400000, "relations": 20, "economy": 1400000000000},
    "Iran": {"military_power": 610000, "relations": 20, "economy": 400000000000},
    "Iraq": {"military_power": 190000, "relations": 20, "economy": 260000000000},
    "Israel": {"military_power": 170000, "relations": 20, "economy": 520000000000},
    "Japan": {"military_power": 247000, "relations": 20, "economy": 4200000000000},
    "Jordan": {"military_power": 100000, "relations": 20, "economy": 50000000000},
    "Kazakhstan": {"military_power": 39000, "relations": 20, "economy": 260000000000},
    "Kuwait": {"military_power": 17000, "relations": 20, "economy": 160000000000},
    "Kyrgyzstan": {"military_power": 11000, "relations": 20, "economy": 13000000000},
    "Laos": {"military_power": 29000, "relations": 20, "economy": 15000000000},
    "Lebanon": {"military_power": 80000, "relations": 20, "economy": 22000000000},
    "Malaysia": {"military_power": 113000, "relations": 20, "economy": 420000000000},
    "Maldives": {"military_power": 3500, "relations": 20, "economy": 7000000000},
    "Mongolia": {"military_power": 10000, "relations": 20, "economy": 19000000000},
    "Myanmar": {"military_power": 400000, "relations": 20, "economy": 65000000000},
    "Nepal": {"military_power": 96000, "relations": 20, "economy": 43000000000},
    "North Korea": {"military_power": 1280000, "relations": 20, "economy": 30000000000},
    "Oman": {"military_power": 43000, "relations": 20, "economy": 110000000000},
    "Pakistan": {"military_power": 650000, "relations": 20, "economy": 340000000000},
    "Philippines": {"military_power": 143000, "relations": 20, "economy": 470000000000},
    "Qatar": {"military_power": 16000, "relations": 20, "economy": 230000000000},
    "Saudi Arabia": {"military_power": 257000, "relations": 20, "economy": 1100000000000},
    "Singapore": {"military_power": 73000, "relations": 20, "economy": 500000000000},
    "South Korea": {"military_power": 555000, "relations": 20, "economy": 1700000000000},
    "Sri Lanka": {"military_power": 255000, "relations": 20, "economy": 85000000000},
    "Syria": {"military_power": 130000, "relations": 20, "economy": 17000000000},
    "Tajikistan": {"military_power": 9000, "relations": 20, "economy": 11000000000},
    "Thailand": {"military_power": 360000, "relations": 20, "economy": 510000000000},
    "Timor-Leste": {"military_power": 1400, "relations": 20, "economy": 2000000000},
    "Turkey": {"military_power": 355000, "relations": 20, "economy": 1100000000000},
    "Turkmenistan": {"military_power": 36000, "relations": 20, "economy": 60000000000},
    "United Arab Emirates": {"military_power": 65000, "relations": 20, "economy": 500000000000},
    "Uzbekistan": {"military_power": 65000, "relations": 20, "economy": 90000000000},
    "Vietnam": {"military_power": 480000, "relations": 20, "economy": 450000000000},
    "Yemen": {"military_power": 40000, "relations": 20, "economy": 21000000000},
    "Albania": {"military_power": 8000, "relations": 20, "economy": 20000000000},
    "Andorra": {"military_power": 250, "relations": 20, "economy": 3700000000},
    "Austria": {"military_power": 22000, "relations": 20, "economy": 500000000000},
    "Belarus": {"military_power": 48000, "relations": 20, "economy": 70000000000},
    "Belgium": {"military_power": 25000, "relations": 20, "economy": 650000000000},
    "Bosnia and Herzegovina": {"military_power": 10000, "relations": 20, "economy": 25000000000},
    "Bulgaria": {"military_power": 37000, "relations": 20, "economy": 100000000000},
    "Croatia": {"military_power": 15000, "relations": 20, "economy": 80000000000},
    "Czechia": {"military_power": 27000, "relations": 20, "economy": 320000000000},
    "Denmark": {"military_power": 17000, "relations": 20, "economy": 400000000000},
    "Estonia": {"military_power": 7000, "relations": 20, "economy": 40000000000},
    "Finland": {"military_power": 23000, "relations": 20, "economy": 300000000000},
    "France": {"military_power": 205000, "relations": 20, "economy": 3000000000000},
    "Germany": {"military_power": 185000, "relations": 20, "economy": 4500000000000},
    "Greece": {"military_power": 143000, "relations": 20, "economy": 240000000000},
    "Hungary": {"military_power": 37000, "relations": 20, "economy": 210000000000},
    "Iceland": {"military_power": 250, "relations": 20, "economy": 31000000000},
    "Ireland": {"military_power": 9000, "relations": 20, "economy": 550000000000},
    "Italy": {"military_power": 165000, "relations": 20, "economy": 2200000000000},
    "Latvia": {"military_power": 8000, "relations": 20, "economy": 44000000000},
    "Liechtenstein": {"military_power": 100, "relations": 20, "economy": 7000000000},
    "Lithuania": {"military_power": 23000, "relations": 20, "economy": 75000000000},
    "Luxembourg": {"military_power": 1000, "relations": 20, "economy": 90000000000},
    "Malta": {"military_power": 2200, "relations": 20, "economy": 21000000000},
    "Moldova": {"military_power": 6000, "relations": 20, "economy": 16000000000},
    "Monaco": {"military_power": 300, "relations": 20, "economy": 8500000000},
    "Montenegro": {"military_power": 2000, "relations": 20, "economy": 7000000000},
    "Netherlands": {"military_power": 41000, "relations": 20, "economy": 1100000000000},
    "North Macedonia": {"military_power": 8000, "relations": 20, "economy": 15000000000},
    "Norway": {"military_power": 24000, "relations": 20, "economy": 490000000000},
    "Poland": {"military_power": 202000, "relations": 20, "economy": 850000000000},
    "Portugal": {"military_power": 27000, "relations": 20, "economy": 280000000000},
    "Romania": {"military_power": 71000, "relations": 20, "economy": 350000000000},
    "Russia": {"military_power": 1330000, "relations": 20, "economy": 2000000000000},
    "San Marino": {"military_power": 200, "relations": 20, "economy": 2000000000},
    "Serbia": {"military_power": 29000, "relations": 20, "economy": 75000000000},
    "Slovakia": {"military_power": 16000, "relations": 20, "economy": 130000000000},
    "Slovenia": {"military_power": 7000, "relations": 20, "economy": 68000000000},
    "Spain": {"military_power": 122000, "relations": 20, "economy": 1600000000000},
    "Sweden": {"military_power": 50000, "relations": 20, "economy": 620000000000},
    "Switzerland": {"military_power": 21000, "relations": 20, "economy": 900000000000},
    "Ukraine": {"military_power": 200000, "relations": 20, "economy": 180000000000},
    "United Kingdom": {"military_power": 194000, "relations": 20, "economy": 3300000000000},
    "Holy See": {"military_power": 130, "relations": 20, "economy": 30000000},
    "Antigua and Barbuda": {"military_power": 200, "relations": 20, "economy": 2000000000},
    "Argentina": {"military_power": 75000, "relations": 20, "economy": 640000000000},
    "Bahamas": {"military_power": 1000, "relations": 20, "economy": 14000000000},
    "Barbados": {"military_power": 600, "relations": 20, "economy": 6300000000},
    "Belize": {"military_power": 1500, "relations": 20, "economy": 3300000000},
    "Bolivia": {"military_power": 34000, "relations": 20, "economy": 45000000000},
    "Brazil": {"military_power": 335000, "relations": 20, "economy": 2200000000000},
    "Canada": {"military_power": 68000, "relations": 20, "economy": 2100000000000},
    "Chile": {"military_power": 60000, "relations": 20, "economy": 330000000000},
    "Colombia": {"military_power": 300000, "relations": 20, "economy": 360000000000},
    "Costa Rica": {"military_power": 9000, "relations": 20, "economy": 78000000000},
    "Cuba": {"military_power": 49000, "relations": 20, "economy": 107000000000},
    "Dominica": {"military_power": 200, "relations": 20, "economy": 700000000},
    "Dominican Republic": {"military_power": 56000, "relations": 20, "economy": 115000000000},
    "Ecuador": {"military_power": 40000, "relations": 20, "economy": 120000000000},
    "El Salvador": {"military_power": 30000, "relations": 20, "economy": 33000000000},
    "Grenada": {"military_power": 300, "relations": 20, "economy": 1300000000},
    "Guatemala": {"military_power": 20000, "relations": 20, "economy": 105000000000},
    "Guyana": {"military_power": 3000, "relations": 20, "economy": 21000000000},
    "Haiti": {"military_power": 2000, "relations": 20, "economy": 20000000000},
    "Honduras": {"military_power": 15000, "relations": 20, "economy": 34000000000},
    "Jamaica": {"military_power": 4500, "relations": 20, "economy": 19000000000},
    "Mexico": {"military_power": 277000, "relations": 20, "economy": 1800000000000},
    "Nicaragua": {"military_power": 14000, "relations": 20, "economy": 18000000000},
    "Panama": {"military_power": 20000, "relations": 20, "economy": 76000000000},
    "Paraguay": {"military_power": 12000, "relations": 20, "economy": 44000000000},
    "Peru": {"military_power": 90000, "relations": 20, "economy": 260000000000},
    "Saint Kitts and Nevis": {"military_power": 300, "relations": 20, "economy": 1100000000},
    "Saint Lucia": {"military_power": 300, "relations": 20, "economy": 2500000000},
    "Saint Vincent and the Grenadines": {"military_power": 100, "relations": 20, "economy": 1100000000},
    "Suriname": {"military_power": 2000, "relations": 20, "economy": 3800000000},
    "Trinidad and Tobago": {"military_power": 4000, "relations": 20, "economy": 28000000000},
    "United States": {"military_power": 1330000, "relations": 20, "economy": 27000000000000},
    "Uruguay": {"military_power": 24000, "relations": 20, "economy": 77000000000},
    "Venezuela": {"military_power": 123000, "relations": 20, "economy": 100000000000},
    "Australia": {"military_power": 59000, "relations": 20, "economy": 1700000000000},
    "Fiji": {"military_power": 3500, "relations": 20, "economy": 5500000000},
    "Kiribati": {"military_power": 0, "relations": 20, "economy": 280000000},
    "Marshall Islands": {"military_power": 0, "relations": 20, "economy": 280000000},
    "Micronesia": {"military_power": 0, "relations": 20, "economy": 460000000},
    "Nauru": {"military_power": 0, "relations": 20, "economy": 150000000},
    "New Zealand": {"military_power": 9000, "relations": 20, "economy": 250000000000},
    "Palau": {"military_power": 0, "relations": 20, "economy": 300000000},
    "Papua New Guinea": {"military_power": 3600, "relations": 20, "economy": 32000000000},
    "Samoa": {"military_power": 0, "relations": 20, "economy": 900000000},
    "Solomon Islands": {"military_power": 0, "relations": 20, "economy": 1800000000},
    "Tonga": {"military_power": 400, "relations": 20, "economy": 550000000},
    "Tuvalu": {"military_power": 0, "relations": 20, "economy": 65000000},
    "Vanuatu": {"military_power": 0, "relations": 20, "economy": 1000000000},
    "State of Palestine": {"military_power": 30000, "relations": 20, "economy": 18000000000},
}


def build_default_state() -> dict:
    """Fresh game_state. Called at boot and merged with anything loaded from Postgres."""
    now = datetime.now()

    state = {
        "current_protector": None,
        "last_protector_change": now,
        "next_challenge": now + timedelta(days=5 * 365),
        "threat_levels": {
            ThreatType.MILITARY.value: 30,
            ThreatType.LAWLESSNESS.value: 25,
            ThreatType.NATURAL_DISASTERS.value: 20,
            ThreatType.ECONOMIC_CRISIS.value: 35,
            ThreatType.FOREIGN_THREATS.value: 15
        },
        "septarch_status": {},
        "challenge_history": [],
        "economy": {
            "gdp": 500000000000,
            "inflation": 2.5,
            "reserves": 100000000000,
            "trade_balance": 5000000000,
            "treasury": 50000000000,
            "national_debt": 200000000000,
            "economic_stability": 75,
        },
        "departments": {
            Department.DEFENSE.value: {"budget": 80000000000, "spent": 0, "projects": [], "efficiency": 85},
            Department.HEALTHCARE.value: {"budget": 50000000000, "spent": 0, "projects": [], "efficiency": 78},
            Department.EDUCATION.value: {"budget": 40000000000, "spent": 0, "projects": [], "efficiency": 82},
            Department.INFRASTRUCTURE.value: {"budget": 60000000000, "spent": 0, "projects": [], "efficiency": 75},
            Department.ENERGY.value: {"budget": 30000000000, "spent": 0, "projects": [], "efficiency": 80},
            Department.AGRICULTURE.value: {"budget": 20000000000, "spent": 0, "projects": [], "efficiency": 88},
        },
        "loans": [],
        "next_loan_id": 1,
        "military": {
            Branch.ARMY.value: {"units": [], "readiness": 100, "maintenance_cost": 0, "bases": []},
            Branch.NAVY.value: {"units": [], "readiness": 100, "maintenance_cost": 0, "bases": []},
            Branch.AIR_FORCE.value: {"units": [], "readiness": 100, "maintenance_cost": 0, "bases": []},
            "budget": 80000000000,
            "funds": 80000000000,
        },
        "government": {
            "president": None,
            "prime_minister": None,
            "mps": {},
            "oc_leader": None,
            "secretary_defense": None,
            "other_ministers": {},
        },
        "projects": [],
        "next_project_id": 1,
        "crisis_events": [],
        "leaderboard": {
            "departments": {},
            "ministers": {}
        },
        "bases": {
            "army_bases": [],
            "navy_bases": [],
            "air_force_bases": []
        },
        "nations": {name: dict(v) for name, v in NATIONS_DEFAULT.items()},
        "audit_log": [],
        "scandals": [],
        "voting_sessions": {},
        "next_proposal_id": 1,
        "achievements": {},
        "mp_budgets": {},
        "military_market": {
            "JF-17 Thunder": 25000000,
            "F-35 Lightning II": 80000000,
            "T-90": 4500000,
            "Arleigh Burke": 1800000000,
            "Soldier": 50000
        },
        "political_offices": {},
        "user_activity": {},
        "magical_evolution": {},
    }

    for territory in septarchs:
        state["septarch_status"][territory] = {"health": 100, "energy": 100, "active": True}
        state["magical_evolution"][territory] = {
            "power_level": septarchs[territory]["power_level"],
            "experience": 0,
            "last_activity": now
        }

    for territory in territories:
        state["septarch_status"][territory] = {"health": 100, "energy": 100, "active": True}
        state["magical_evolution"][territory] = {
            "power_level": territories[territory]["power_level"],
            "experience": 0,
            "last_activity": now
        }

    for state_name in septarchs.keys():
        state["government"]["mps"][state_name] = [None, None]
        for i in range(2):
            mp_name = f"MP-{state_name}-{i + 1}"
            state["mp_budgets"][mp_name] = 10000000

    # Septarch/Warden ownership — which account "operates" each of the 8
    # territories, used to gate duels behind both operators being online.
    state["septarch_owners"] = {name: None for name in ALL_WARDEN_TERRITORIES}

    # Elections: real votes weighted 50/50 against an Admin-set NPC split.
    state["elections"] = {}
    state["next_election_id"] = 1

    # Live nation profile (seeded from the reference document) + war state.
    state["nation_profile"] = {section: dict(stats) for section, stats in NATION_PROFILE_DEFAULT.items()}
    state["interest_groups"] = {name: dict(v) for name, v in INTEREST_GROUPS_DEFAULT.items()}
    state["diplomacy"] = {
        **{k: v for k, v in DIPLOMACY_DEFAULT.items() if k not in ("organizations", "indicators")},
        "organizations": {name: dict(v) for name, v in DIPLOMACY_DEFAULT["organizations"].items()},
        "indicators": dict(DIPLOMACY_DEFAULT["indicators"]),
    }
    state["wars"] = []
    state["coup_history"] = []

    # Judiciary
    state["judiciary"] = {"justices": {}, "cases": [], "next_case_id": 1}

    # Legislature: bills + impeachment
    state["bills"] = {}
    state["next_bill_id"] = 1
    state["impeachments"] = {}
    state["next_impeachment_id"] = 1

    # Political parties
    state["parties"] = {}

    # Press & petitions
    state["press_articles"] = []
    state["next_article_id"] = 1
    state["petitions"] = {}
    state["next_petition_id"] = 1

    # Terms of office (President & Prime Minister only)
    state["government"]["term_length_days"] = dict(DEFAULT_TERM_LENGTH_DAYS)
    state["government"]["term_limits"] = dict(DEFAULT_TERM_LIMITS)
    state["government"]["term_started"] = {"president": None, "prime_minister": None}
    state["government"]["term_counts"] = {"president": {}, "prime_minister": {}}

    return state