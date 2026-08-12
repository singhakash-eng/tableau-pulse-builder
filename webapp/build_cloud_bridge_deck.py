#!/usr/bin/env python3
"""
Build a Tableau Cloud + Bridge enablement deck on the Salesforce Corporate
Template 2026. Audience framing: a Senior Success Guide briefing a customer
(e.g. USAA) admin/architecture team.
"""

import os
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEMPLATE = os.path.join(ROOT, " Salesforce Corporate Template 2026.pptx")
OUT = os.path.join(ROOT, "demos", "tableau_cloud_bridge_enablement.pptx")

prs = Presentation(TEMPLATE)
L = prs.slide_layouts


# ── remove template's example slides (keep masters/layouts/theme) ──
def strip(prs):
    lst = prs.slides._sldIdLst
    for s in list(lst):
        rId = s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        try:
            prs.part.drop_rel(rId)
        except Exception:
            pass
        lst.remove(s)
strip(prs)


def ph_by_idx(slide, idx):
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            return ph
    return None


def set_text(slide, idx, text):
    ph = ph_by_idx(slide, idx)
    if ph is not None and text is not None:
        ph.text = text
    return ph


def set_bullets(slide, idx, items):
    ph = ph_by_idx(slide, idx)
    if ph is None:
        return None
    tf = ph.text_frame
    tf.clear()
    for i, it in enumerate(items):
        # tuple = (text, level)
        text, lvl = (it if isinstance(it, tuple) else (it, 0))
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = text
        p.level = lvl
    return ph


def body_idxs(slide):
    return [ph.placeholder_format.idx for ph in slide.placeholders
            if "BODY" in str(ph.placeholder_format.type)]


def add(layout_idx):
    return prs.slides.add_slide(L[layout_idx])


# Layout roles picked from the template inspection:
COVER = 0          # TITLE + 2 subtitle
DIVIDER = 32       # TITLE only (section break)
TWO_COL = 3        # TITLE + subtitle + 2 BODY columns
COMPARE = 30       # multi title+body cells (good for X vs Y)
LIST = 19          # TITLE + subtitle + 3 BODY


# 1 — COVER
s = add(COVER)
set_text(s, 0, "Tableau Cloud & Tableau Bridge")
set_text(s, 1, "Platform Enablement: Site Setup, Bridge, Capacity & Shared Responsibility")
set_text(s, 2, "Prepared by Senior Success Guide  ·  Customer Architecture & Admin Briefing")

# 2 — AGENDA
s = add(LIST)
set_text(s, 0, "What we'll cover today")
set_text(s, 1, "A practical walkthrough for administrators and platform owners.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "Tableau Cloud overview & setup",
    "  Site structure and content organization",
    "  Onboarding and enabling users",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Tableau Bridge: when, why, scheduling",
        "Bridge limits, connection abuse & sizing",
        "Cloud capacity & backgrounder behavior",
    ])
if len(cols) > 2:
    set_bullets(s, cols[2], [
        "SaaS shared responsibility model",
        "Hosting options: Server vs Cloud",
        "Recommendations & next steps",
    ])

# 3 — SECTION DIVIDER
s = add(DIVIDER)
set_text(s, 0, "Tableau Cloud: Overview & Setup")

# 4 — Site structure & content organization
s = add(TWO_COL)
set_text(s, 0, "Site structure & content organization")
set_text(s, 1, "One Tableau Cloud site is your tenant — design its hierarchy before scaling users.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "Site = the tenant boundary; all content, users, and licenses live inside it.",
    "Projects are the organizing containers — nest them to mirror business units.",
    "Workbooks, data sources, flows, metrics, and Pulse definitions live in projects.",
    "Use a controlled project taxonomy: BU → Team → Certified vs. Sandbox.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Permissions: set at the project level, lock them, let content inherit.",
        "Certified / promoted content signals trusted data to the business.",
        "Tags, descriptions, and data-source certification aid discoverability.",
        "Establish naming standards early — retrofitting a live site is painful.",
    ])

# 5 — Onboarding & enabling users
s = add(TWO_COL)
set_text(s, 0, "Onboarding & enabling users")
set_text(s, 1, "Provisioning is quick; adoption is the real work of a Success Guide.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "Site roles map to licenses: Creator, Explorer, Viewer.",
    "Add users manually, by CSV/bulk, or automate with SCIM + SSO (SAML).",
    "Group-based permissions scale far better than per-user grants.",
    "Right-size roles — don't over-provision Creators; it inflates cost.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Enablement: guided onboarding, sample content, office hours.",
        "Publish a 'getting started' project every new user can see.",
        "Track adoption via the Admin Insights starter workbooks.",
        "Name site admins and project leaders — federate governance.",
    ])

# 6 — Hosting options: Server vs Cloud
s = add(COMPARE)
set_text(s, 0, "Hosting options: Tableau Server vs. Tableau Cloud")
# COMPARE layout: title/body pairs. Map pairs.
pairs = [(2, 3), (4, 5), (6, 7), (8, 9)]
titles = ["Tableau Server", "Tableau Cloud", "Runs where?", "Who operates it?"]
bodies = [
    "Self-managed. You install and run it on your own infrastructure — on-prem data centers or your own cloud (AWS/Azure/GCP).",
    "Fully-hosted SaaS. Tableau runs and operates the platform for you; you access it in the browser and Desktop.",
    "Server = your VMs / hardware. Cloud = Salesforce-managed, multi-tenant, regional pods.",
    "Server = your IT owns OS, upgrades, scaling, HA. Cloud = Tableau owns the platform; you own the site.",
]
# fill the title cells (idx 0 already used for main title on this layout; use the sub-title cells)
try:
    set_text(s, 2, titles[0]); set_text(s, 3, bodies[0])
    set_text(s, 4, titles[2]); set_text(s, 5, bodies[2])
    set_text(s, 6, titles[1]); set_text(s, 7, bodies[1])
    set_text(s, 8, titles[3]); set_text(s, 9, bodies[3])
except Exception:
    pass

# 7 — SaaS shared responsibility
s = add(TWO_COL)
set_text(s, 0, "SaaS shared-responsibility model")
set_text(s, 1, "On Tableau Cloud, Tableau owns the platform; the customer owns the site.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "TABLEAU (platform) owns:",
    "  Provisioning & environment setup",
    "  Patching, upgrades, and version currency",
    "  Scaling, uptime & SLA, capacity management",
    "  Disaster recovery & backups",
    "  Infrastructure monitoring & security hardening",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "CUSTOMER (e.g. USAA) owns — site administration only:",
        "  Users, groups, roles, and licenses",
        "  Projects, permissions & governance",
        "  Content lifecycle & certification",
        "  Data connections & Bridge (for private data)",
        "  Adoption, training, and monitoring usage",
    ])

# 8 — SECTION DIVIDER
s = add(DIVIDER)
set_text(s, 0, "Tableau Bridge: Connecting Private Data to Cloud")

# 9 — Bridge: when & why + scheduling
s = add(TWO_COL)
set_text(s, 0, "Tableau Bridge: when, why & scheduling")
set_text(s, 1, "Bridge is the secure conduit from private/on-prem data to Tableau Cloud.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "When: your data sits behind a firewall or in a private network Cloud can't reach.",
    "Why: keeps data private — Bridge makes an outbound connection, no inbound ports.",
    "Supports both scheduled extract refreshes and live queries.",
    "Runs as a client on a machine inside your network, in a Bridge pool.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Scheduling strategy: stagger refreshes — avoid all jobs at the top of the hour.",
        "Group data sources by SLA; refresh hot data often, cold data rarely.",
        "Use pooling so refresh jobs load-balance across multiple clients.",
        "Run Bridge on dedicated, always-on hosts — not someone's laptop.",
    ])

# 10 — Bridge limits & connection abuse
s = add(TWO_COL)
set_text(s, 0, "Bridge limits, connection abuse & queuing")
set_text(s, 1, "Each client has finite parallelism — overloading it just makes jobs wait.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "Each Bridge client runs a limited number of concurrent jobs.",
    "Overload it and refreshes don't fail — they QUEUE and back up.",
    "Symptoms of abuse: late refreshes, growing queue, stale extracts.",
    "Live queries compete with scheduled extracts for the same capacity.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Mitigation: add clients to the pool to raise parallelism.",
        "Isolate heavy/live data sources onto their own client or pool.",
        "Move long refreshes off-peak; shorten by filtering/incremental extracts.",
        "Monitor the Bridge pages in Cloud to catch queue growth early.",
    ])

# 11 — Sizing: how many Bridge clients
s = add(TWO_COL)
set_text(s, 0, "How many Bridge clients do you need?")
set_text(s, 1, "Size to peak concurrency and the refresh window — not to the number of sources.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "1. Inventory refreshes: how many, how big, how long each runs.",
    "2. Find the peak window — how many must run in the same time slot.",
    "3. Note per-client parallel-job capacity (concurrent refreshes).",
    "4. Clients needed ≈ peak concurrent jobs ÷ jobs-per-client, rounded up.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Add headroom: +1 client for failover / growth.",
        "Keep live-query sources separate from extract-refresh load.",
        "Example: 20 jobs must run 8-9am, ~10 jobs/client → 2 clients + 1 spare = 3.",
        "Re-check quarterly as data volume and source count grow.",
    ])

# 12 — Cloud capacity & backgrounder (Devin's point)
s = add(TWO_COL)
set_text(s, 0, "Cloud capacity & backgrounder behavior")
set_text(s, 1, "A Cloud site-capacity topic that rides alongside Bridge — SME to speak to directly.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "On Tableau Cloud, extract & refresh jobs run on Tableau-managed backgrounders.",
    "The site has defined concurrent-job and resource limits you don't tune.",
    "Exceed them and jobs queue behind the site's capacity — you can't add nodes.",
    "Capacity is a Cloud-side constraint; plan schedules around it.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "On-prem Server: you scale backgrounder processes/nodes yourself.",
        "Server lets you add capacity and control how jobs queue and prioritize.",
        "Trade-off: Cloud removes ops burden but caps tuning; Server is the reverse.",
        "Action: engage the SME/SME to confirm current site limits for this account.",
    ])

# 13 — Takeaways
s = add(LIST)
set_text(s, 0, "Key takeaways & next steps")
set_text(s, 1, "What to lock down as you stand up and scale Tableau Cloud.")
cols = body_idxs(s)
set_bullets(s, cols[0], [
    "Design the site's project & permission taxonomy before onboarding at scale.",
    "Automate user provisioning with SSO + SCIM; govern with groups.",
    "Treat Bridge as infrastructure: dedicated hosts, pooling, staggered schedules.",
])
if len(cols) > 1:
    set_bullets(s, cols[1], [
        "Size Bridge to peak concurrency, with failover headroom.",
        "Plan schedules around Cloud's fixed backgrounder capacity.",
        "Confirm shared-responsibility boundaries with the customer's admins.",
    ])
if len(cols) > 2:
    set_bullets(s, cols[2], [
        "Next: capacity review with SME for this account.",
        "Next: Bridge sizing worksheet with the data team.",
        "Next: onboarding & enablement plan for user cohorts.",
    ])

prs.save(OUT)
print("Saved ->", OUT, "| slides:", len(prs.slides._sldIdLst))
