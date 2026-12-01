"""Switch the staff workroom on/off for a Telegram bot (docs/arch/workroom.md).

    python scripts/workroom.py list                 # bots + workroom state
    python scripts/workroom.py on  <bot_id>         # make the bot internal
    python scripts/workroom.py off <bot_id>
    python scripts/workroom.py add <bot_id> <tg_id> [name] [--admin]
    python scripts/workroom.py link <bot_id> <tg_id> <username>   # panel/app account

``link`` ties a panel/app account to a staff member, so the same projects open
in the admin panel and the mobile app. Staff can do it themselves: the app
shows a code, they send ``/link CODE`` to the bot.

Live: the bot picks the change up within 30 s, no restart. Admins are the
bot's ``admin_users`` plus staff added with ``--admin``.
"""

import argparse
import asyncio
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def main() -> None:
    import db.models  # noqa: F401
    from modules.channels.telegram.service import bot_instance_service
    from modules.workroom.service import workroom_service

    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "on", "off", "add", "link"])
    ap.add_argument("bot_id", nargs="?")
    ap.add_argument("tg_id", nargs="?", type=int)
    ap.add_argument("name", nargs="?", default="")
    ap.add_argument("--admin", action="store_true")
    args = ap.parse_args()

    settings = (await workroom_service.get_settings())["bots"]
    if args.cmd == "list":
        for inst in await bot_instance_service.list_instances():
            cfg = settings.get(inst["id"]) or {}
            state = "ON" if cfg.get("enabled") else "off"
            print(
                f"{inst['id']:<28} {state:<4} admins={inst.get('admin_users') or []} "
                f"staff={len(cfg.get('staff') or [])}  {inst.get('name')}"
            )
        return
    if not args.bot_id:
        ap.error("bot_id is required")
    if args.cmd in ("on", "off"):
        cfg = await workroom_service.update_bot_settings(args.bot_id, enabled=args.cmd == "on")
    elif args.cmd == "link":
        from modules.core.service import user_service

        if args.tg_id is None or not args.name:
            ap.error("link needs <tg_id> <username>")
        user = await user_service.get_by_username(args.name)
        if not user:
            ap.error(f"no user {args.name!r}")
        current = (settings.get(args.bot_id) or {}).get("staff") or []
        staff = [{k: v for k, v in s.items() if v != user["id"] or k != "user_id"} for s in current]
        member = next((s for s in staff if int(s["id"]) == args.tg_id), None)
        if member is None:
            ap.error(f"{args.tg_id} is not staff of {args.bot_id}: add it first")
        member["user_id"] = user["id"]
        cfg = await workroom_service.update_bot_settings(args.bot_id, staff=staff)
    else:
        if args.tg_id is None:
            ap.error("tg_id is required")
        current = (settings.get(args.bot_id) or {}).get("staff") or []
        old = next((s for s in current if int(s["id"]) == args.tg_id), {})
        staff = [s for s in current if int(s["id"]) != args.tg_id]
        staff.append({**old, "id": args.tg_id, "name": args.name, "admin": args.admin})
        cfg = await workroom_service.update_bot_settings(args.bot_id, staff=staff)
    print(cfg)


if __name__ == "__main__":
    asyncio.run(main())
