import csv
import io
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from typing import Optional

from database import db, init_db, migrate_db
from models import (RegisterRequest, LoginRequest, EntryCreate,
                    CategoryCreate, CategoryUpdate,
                    OrgCreate, OrgUpdate, AdminUserCreate, AdminUserUpdate)
from auth import hash_password, verify_password, create_token, get_current_user, require_admin

app = FastAPI(title="Time Tracker API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

@app.on_event("startup")
def startup():
    migrate_db()
    init_db()

# ── Static frontend ──────────────────────────────────────────────────────────

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

@app.get("/", include_in_schema=False)
def root():
    return FileResponse(FRONTEND_DIR / "index.html")

# ── Categories (public) ──────────────────────────────────────────────────────

@app.get("/api/categories", tags=["Categories"])
def list_categories(include_inactive: bool = Query(False)):
    with db() as conn:
        if include_inactive:
            rows = conn.execute("SELECT * FROM categories ORDER BY sort_order, id").fetchall()
        else:
            rows = conn.execute("SELECT * FROM categories WHERE active=1 ORDER BY sort_order, id").fetchall()
    return [dict(r) for r in rows]

# ── Auth ─────────────────────────────────────────────────────────────────────

@app.post("/api/auth/register", tags=["Auth"])
def register(body: RegisterRequest):
    with db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (body.email,)).fetchone()
        if existing:
            raise HTTPException(400, "E-Mail bereits registriert")
        conn.execute(
            "INSERT INTO users (email, name, password) VALUES (?, ?, ?)",
            (body.email, body.name, hash_password(body.password))
        )
        user = conn.execute("SELECT * FROM users WHERE email = ?", (body.email,)).fetchone()
    token = create_token(user["id"], user["email"], user["role"])
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]}}

@app.post("/api/auth/login", tags=["Auth"])
def login(body: LoginRequest):
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (body.email,)).fetchone()
    if not user or not verify_password(body.password, user["password"]):
        raise HTTPException(401, "E-Mail oder Passwort falsch")
    token = create_token(user["id"], user["email"], user["role"])
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]}}

@app.get("/api/auth/me", tags=["Auth"])
def me(current: dict = Depends(get_current_user)):
    with db() as conn:
        user = conn.execute("SELECT id, email, name, role, created_at FROM users WHERE id = ?", (int(current["sub"]),)).fetchone()
    if not user:
        raise HTTPException(404, "Benutzer nicht gefunden")
    return dict(user)

# ── Entries ───────────────────────────────────────────────────────────────────

@app.get("/api/entries", tags=["Entries"])
def list_entries(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    current: dict = Depends(get_current_user)
):
    user_id = int(current["sub"])
    query = "SELECT * FROM entries WHERE user_id = ?"
    params: list = [user_id]
    if date_from:
        query += " AND date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND date <= ?"
        params.append(date_to)
    if category:
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY started_at DESC"
    with db() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/entries", tags=["Entries"], status_code=201)
def create_entry(body: EntryCreate, current: dict = Depends(get_current_user)):
    user_id = int(current["sub"])
    with db() as conn:
        cat = conn.execute("SELECT id FROM categories WHERE slug=? AND active=1", (body.category,)).fetchone()
        if not cat:
            raise HTTPException(400, f"Unbekannte oder inaktive Kategorie: {body.category}")
        conn.execute(
            "INSERT INTO entries (user_id, category, description, duration, date, started_at) VALUES (?,?,?,?,?,?)",
            (user_id, body.category, body.description, body.duration, body.date, body.started_at)
        )
        row = conn.execute("SELECT * FROM entries WHERE rowid = last_insert_rowid()").fetchone()
    return dict(row)

@app.delete("/api/entries/{entry_id}", tags=["Entries"], status_code=204)
def delete_entry(entry_id: int, current: dict = Depends(get_current_user)):
    user_id = int(current["sub"])
    with db() as conn:
        row = conn.execute("SELECT id FROM entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        if not row:
            raise HTTPException(404, "Eintrag nicht gefunden")
        conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))

# ── Admin ─────────────────────────────────────────────────────────────────────

@app.get("/api/admin/users", tags=["Admin"])
def admin_list_users(
    organization_id: Optional[int] = Query(None),
    admin: dict = Depends(require_admin)
):
    query = """
        SELECT u.id, u.email, u.name, u.role, u.organization_id, u.created_at,
               o.name AS org_name
        FROM users u
        LEFT JOIN organizations o ON u.organization_id = o.id
        WHERE 1=1
    """
    params: list = []
    if organization_id:
        query += " AND u.organization_id = ?"
        params.append(organization_id)
    query += " ORDER BY o.name, u.name"
    with db() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/admin/users", tags=["Admin"], status_code=201)
def admin_create_user(body: AdminUserCreate, admin: dict = Depends(require_admin)):
    with db() as conn:
        if conn.execute("SELECT id FROM users WHERE email=?", (body.email,)).fetchone():
            raise HTTPException(400, "E-Mail bereits registriert")
        if body.organization_id:
            if not conn.execute("SELECT id FROM organizations WHERE id=?", (body.organization_id,)).fetchone():
                raise HTTPException(400, "Organisation nicht gefunden")
        conn.execute(
            "INSERT INTO users (email, name, password, role, organization_id) VALUES (?,?,?,?,?)",
            (body.email, body.name, hash_password(body.password), body.role, body.organization_id)
        )
        row = conn.execute("SELECT id, email, name, role, organization_id, created_at FROM users WHERE email=?", (body.email,)).fetchone()
    return dict(row)

@app.put("/api/admin/users/{user_id}", tags=["Admin"])
def admin_update_user(user_id: int, body: AdminUserUpdate, admin: dict = Depends(require_admin)):
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(404, "Benutzer nicht gefunden")
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        if "password" in updates:
            updates["password"] = hash_password(updates["password"])
        if not updates:
            return dict(user)
        set_clause = ", ".join(f"{k}=?" for k in updates)
        conn.execute(f"UPDATE users SET {set_clause} WHERE id=?", (*updates.values(), user_id))
        row = conn.execute(
            "SELECT u.id, u.email, u.name, u.role, u.organization_id, u.created_at, o.name AS org_name FROM users u LEFT JOIN organizations o ON u.organization_id=o.id WHERE u.id=?",
            (user_id,)
        ).fetchone()
    return dict(row)

@app.get("/api/admin/entries", tags=["Admin"])
def admin_list_entries(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    organization_id: Optional[int] = Query(None),
    admin: dict = Depends(require_admin)
):
    query = """
        SELECT e.*, u.name AS user_name, u.email AS user_email,
               u.organization_id, o.name AS org_name
        FROM entries e
        JOIN users u ON e.user_id = u.id
        LEFT JOIN organizations o ON u.organization_id = o.id
        WHERE 1=1
    """
    params: list = []
    if date_from:
        query += " AND e.date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND e.date <= ?"
        params.append(date_to)
    if user_id:
        query += " AND e.user_id = ?"
        params.append(user_id)
    if organization_id:
        query += " AND u.organization_id = ?"
        params.append(organization_id)
    query += " ORDER BY e.started_at DESC"
    with db() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]

@app.patch("/api/admin/users/{user_id}/role", tags=["Admin"])
def admin_set_role(user_id: int, role: str = Query(..., pattern="^(user|admin)$"), admin: dict = Depends(require_admin)):
    with db() as conn:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    return {"ok": True}

@app.delete("/api/admin/users/{user_id}", tags=["Admin"], status_code=204)
def admin_delete_user(user_id: int, admin: dict = Depends(require_admin)):
    if user_id == int(admin["sub"]):
        raise HTTPException(400, "Eigenen Account nicht löschbar")
    with db() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))

# ── Admin: Categories ─────────────────────────────────────────────────────────

def _slug_from_name(name: str) -> str:
    import re, unicodedata
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")

@app.post("/api/admin/categories", tags=["Admin Categories"], status_code=201)
def admin_create_category(body: CategoryCreate, admin: dict = Depends(require_admin)):
    slug = _slug_from_name(body.name)
    with db() as conn:
        existing = conn.execute("SELECT id FROM categories WHERE slug=?", (slug,)).fetchone()
        if existing:
            raise HTTPException(400, f"Kategorie '{body.name}' existiert bereits")
        if body.sort_order == 0:
            max_order = conn.execute("SELECT COALESCE(MAX(sort_order),0) FROM categories").fetchone()[0]
            body.sort_order = max_order + 1
        conn.execute(
            "INSERT INTO categories (slug, name, color, icon, sort_order) VALUES (?,?,?,?,?)",
            (slug, body.name, body.color, body.icon, body.sort_order)
        )
        row = conn.execute("SELECT * FROM categories WHERE rowid = last_insert_rowid()").fetchone()
    return dict(row)

@app.put("/api/admin/categories/{cat_id}", tags=["Admin Categories"])
def admin_update_category(cat_id: int, body: CategoryUpdate, admin: dict = Depends(require_admin)):
    with db() as conn:
        cat = conn.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
        if not cat:
            raise HTTPException(404, "Kategorie nicht gefunden")
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        if "active" in updates:
            updates["active"] = 1 if updates["active"] else 0
        if not updates:
            return dict(cat)
        set_clause = ", ".join(f"{k}=?" for k in updates)
        conn.execute(f"UPDATE categories SET {set_clause} WHERE id=?", (*updates.values(), cat_id))
        row = conn.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
    return dict(row)

@app.delete("/api/admin/categories/{cat_id}", tags=["Admin Categories"], status_code=204)
def admin_delete_category(cat_id: int, admin: dict = Depends(require_admin)):
    with db() as conn:
        cat = conn.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
        if not cat:
            raise HTTPException(404, "Kategorie nicht gefunden")
        usage = conn.execute("SELECT COUNT(*) FROM entries WHERE category=?", (cat["slug"],)).fetchone()[0]
        if usage > 0:
            raise HTTPException(400, f"Kategorie hat {usage} Einträge und kann nicht gelöscht werden. Deaktivieren statt löschen.")
        conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))

@app.patch("/api/admin/categories/reorder", tags=["Admin Categories"])
def admin_reorder_categories(order: list[int], admin: dict = Depends(require_admin)):
    with db() as conn:
        for pos, cat_id in enumerate(order, 1):
            conn.execute("UPDATE categories SET sort_order=? WHERE id=?", (pos, cat_id))
    return {"ok": True}

# ── Admin: Organizations ──────────────────────────────────────────────────────

@app.get("/api/admin/organizations", tags=["Organizations"])
def admin_list_orgs(admin: dict = Depends(require_admin)):
    with db() as conn:
        orgs = [dict(r) for r in conn.execute(
            "SELECT * FROM organizations ORDER BY name"
        ).fetchall()]
        for org in orgs:
            org["member_count"] = conn.execute(
                "SELECT COUNT(*) FROM users WHERE organization_id=?", (org["id"],)
            ).fetchone()[0]
            org["total_entries"] = conn.execute(
                "SELECT COUNT(*) FROM entries e JOIN users u ON e.user_id=u.id WHERE u.organization_id=?",
                (org["id"],)
            ).fetchone()[0]
    return orgs

@app.post("/api/admin/organizations", tags=["Organizations"], status_code=201)
def admin_create_org(body: OrgCreate, admin: dict = Depends(require_admin)):
    with db() as conn:
        if conn.execute("SELECT id FROM organizations WHERE name=?", (body.name,)).fetchone():
            raise HTTPException(400, f"Organisation '{body.name}' existiert bereits")
        conn.execute(
            "INSERT INTO organizations (name, description) VALUES (?,?)",
            (body.name, body.description)
        )
        row = conn.execute("SELECT * FROM organizations WHERE rowid=last_insert_rowid()").fetchone()
    return dict(row)

@app.put("/api/admin/organizations/{org_id}", tags=["Organizations"])
def admin_update_org(org_id: int, body: OrgUpdate, admin: dict = Depends(require_admin)):
    with db() as conn:
        if not conn.execute("SELECT id FROM organizations WHERE id=?", (org_id,)).fetchone():
            raise HTTPException(404, "Organisation nicht gefunden")
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        if "active" in updates:
            updates["active"] = 1 if updates["active"] else 0
        if updates:
            set_clause = ", ".join(f"{k}=?" for k in updates)
            conn.execute(f"UPDATE organizations SET {set_clause} WHERE id=?", (*updates.values(), org_id))
        row = conn.execute("SELECT * FROM organizations WHERE id=?", (org_id,)).fetchone()
    return dict(row)

@app.delete("/api/admin/organizations/{org_id}", tags=["Organizations"], status_code=204)
def admin_delete_org(org_id: int, admin: dict = Depends(require_admin)):
    with db() as conn:
        members = conn.execute("SELECT COUNT(*) FROM users WHERE organization_id=?", (org_id,)).fetchone()[0]
        if members > 0:
            raise HTTPException(400, f"Organisation hat noch {members} Mitarbeiter. Bitte zuerst entfernen.")
        conn.execute("DELETE FROM organizations WHERE id=?", (org_id,))

@app.get("/api/admin/organizations/{org_id}/members", tags=["Organizations"])
def admin_org_members(org_id: int, admin: dict = Depends(require_admin)):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, email, name, role, created_at FROM users WHERE organization_id=? ORDER BY name",
            (org_id,)
        ).fetchall()
    return [dict(r) for r in rows]

# ── Reporting ─────────────────────────────────────────────────────────────────

def _entry_query(date_from, date_to, user_id, category, organization_id=None):
    query = """
        SELECT e.*, u.name AS user_name, u.email AS user_email,
               u.organization_id, o.name AS org_name
        FROM entries e
        JOIN users u ON e.user_id = u.id
        LEFT JOIN organizations o ON u.organization_id = o.id
        WHERE 1=1
    """
    params: list = []
    if date_from:       query += " AND e.date >= ?";          params.append(date_from)
    if date_to:         query += " AND e.date <= ?";          params.append(date_to)
    if user_id:         query += " AND e.user_id = ?";        params.append(user_id)
    if category:        query += " AND e.category = ?";       params.append(category)
    if organization_id: query += " AND u.organization_id = ?"; params.append(organization_id)
    return query, params

@app.get("/api/admin/reports/summary", tags=["Reporting"])
def reports_summary(
    date_from:       Optional[str] = Query(None),
    date_to:         Optional[str] = Query(None),
    user_id:         Optional[int] = Query(None),
    organization_id: Optional[int] = Query(None),
    admin: dict = Depends(require_admin)
):
    query, params = _entry_query(date_from, date_to, user_id, None, organization_id)
    with db() as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]

    cats = ["project", "sales", "education", "administration"]
    cat_labels = {"project": "Projekt Work", "sales": "Sales & Marketing",
                  "education": "Education", "administration": "Administration"}

    # By category
    by_category = []
    for cat in cats:
        entries = [r for r in rows if r["category"] == cat]
        total = sum(r["duration"] for r in entries)
        by_category.append({
            "category": cat,
            "label": cat_labels[cat],
            "total_seconds": total,
            "entry_count": len(entries),
        })

    # By user
    user_map: dict = {}
    for r in rows:
        uid = r["user_id"]
        if uid not in user_map:
            user_map[uid] = {"user_id": uid, "user_name": r["user_name"],
                             "user_email": r["user_email"], "total_seconds": 0,
                             "entry_count": 0, "by_category": {c: 0 for c in cats}}
        user_map[uid]["total_seconds"] += r["duration"]
        user_map[uid]["entry_count"]   += 1
        user_map[uid]["by_category"][r["category"]] += r["duration"]
    by_user = sorted(user_map.values(), key=lambda x: x["total_seconds"], reverse=True)

    # By date
    date_map: dict = {}
    for r in rows:
        d = r["date"]
        if d not in date_map:
            date_map[d] = {"date": d, "total_seconds": 0, "by_category": {c: 0 for c in cats}}
        date_map[d]["total_seconds"]       += r["duration"]
        date_map[d]["by_category"][r["category"]] += r["duration"]
    by_date = sorted(date_map.values(), key=lambda x: x["date"])

    return {
        "total_seconds": sum(r["duration"] for r in rows),
        "entry_count":   len(rows),
        "by_category":   by_category,
        "by_user":       by_user,
        "by_date":       by_date,
    }

@app.get("/api/admin/export/csv", tags=["Reporting"])
def export_csv(
    date_from:       Optional[str] = Query(None),
    date_to:         Optional[str] = Query(None),
    user_id:         Optional[int] = Query(None),
    organization_id: Optional[int] = Query(None),
    category:        Optional[str] = Query(None),
    admin: dict = Depends(require_admin)
):
    query, params = _entry_query(date_from, date_to, user_id, category, organization_id)
    query += " ORDER BY e.date, e.started_at"
    with db() as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Datum", "Uhrzeit", "Organisation", "Mitarbeiter", "E-Mail",
                     "Kategorie", "Beschreibung", "Dauer (Min)", "Dauer (h)"])
    cat_labels = {"project": "Projekt Work", "sales": "Sales & Marketing",
                  "education": "Education", "administration": "Administration"}
    for r in rows:
        mins = round(r["duration"] / 60, 1)
        hrs  = round(r["duration"] / 3600, 2)
        writer.writerow([
            r["date"],
            r.get("started_at","")[11:16],
            r.get("org_name") or "",
            r["user_name"],
            r["user_email"],
            cat_labels.get(r["category"], r["category"]),
            r["description"],
            str(mins).replace(".", ","),
            str(hrs).replace(".", ","),
        ])

    fname = f"zeiterfassung_{date_from or 'alle'}_{date_to or 'alle'}.csv"
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
