from pathlib import Path


def patch(path, old, new):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{path}: expected 1 match, got {n}")
    p.write_text(s.replace(old, new), encoding="utf-8")
    print("patched", path)


patch(
    "backend/traffic.py",
    "\n\ndef is_test_lead(lead: dict) -> bool:",
    "\n\n# The owner's own accounts never count as outside users. The admin account comes from ADMIN_EMAIL; these three\n"
    "# Legenddary Outlook accounts are the owner's accounts too.\n"
    "OWNER_EMAILS = (\n"
    '    "legenddarybusiness@outlook.coom",\n'
    '    "legenddaryuniverse@outlook.coom",\n'
    '    "legenddarytools@outlook.com",\n'
    ")\n\n\n"
    "def is_owner_email(email: str, admin_email: str | None = None) -> bool:\n"
    '    """True for the owner\'s own accounts: the admin account and the Legenddary Outlook accounts."""\n'
    '    value = (email or "").strip().lower()\n'
    "    if not value:\n"
    "        return False\n"
    '    admin = (admin_email if admin_email is not None else os.environ.get("ADMIN_EMAIL") or "").strip().lower()\n'
    "    return value in OWNER_EMAILS or (bool(admin) and value == admin)\n\n\n"
    "def is_test_lead(lead: dict) -> bool:",
)

patch(
    "backend/second_brain/core.py",
    '    registered = sum(1 for u in users if not u.get("is_guest") and not _traffic.is_test_email(u.get("email") or ""))\n',
    "    registered = sum(\n"
    "        1 for u in users\n"
    '        if not u.get("is_guest")\n'
    '        and not _traffic.is_test_email(u.get("email") or "")\n'
    '        and not _traffic.is_owner_email(u.get("email") or "")\n'
    "    )\n",
)

patch(
    "backend/second_brain/core.py",
    '"counted_data": "Lead, free-check',
    '"counted_data": "Registered users count only outside accounts: the admin account, the owner\'s Legenddary Outlook accounts and test accounts are left out, while the accounts stay in the database. Lead, free-check',
)

patch(
    "backend/second_brain/core.py",
    '"model": "No model is in use. All 20 LSF positions and the Second Brain overseer are empty; no agent runs and no report is written.",',
    '"model": "All 20 LSF positions are empty; no manager or staff agent runs. Brain-lite is a read-only helper: it can make one real model call with the saved Groq key, write a read-only Good, Bad and Ugly report from real aggregate site numbers, and email it to the owner with the saved mail sender. Brain-lite changes no site record and writes no outreach, public content or social posts.",',
)

patch(
    "backend/brain_api.py",
    '        registered_users = 0\n'
    '        guest_users = 0\n'
    '        async for u in getattr(db, "users").find({}):\n'
    '            if u.get("is_guest") is True:\n'
    "                guest_users += 1\n"
    "            else:\n"
    "                registered_users += 1\n",
    "        # Registered users count only outside accounts: guests, test accounts and\n"
    "        # the owner's own accounts (admin and Legenddary Outlook accounts) never count.\n"
    "        from traffic import is_owner_email, is_test_email\n"
    "        registered_users = 0\n"
    "        guest_users = 0\n"
    '        async for u in getattr(db, "users").find({}):\n'
    '            email = u.get("email") or ""\n'
    '             if u.get("is_guest") is True:\n'
    "                guest_users += 1\n"
    "            elif not is_test_email(email) and not is_owner_email(email):\n"
    "                registered_users += 1\n",
)
