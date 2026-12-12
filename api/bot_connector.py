import httpx
from api.security_guard import is_tenant_premium

_DISCORD = httpx.AsyncClient(
    timeout=10.0,
    headers={
        "User-Agent": "DiscordBot (https://nexus-bot-saas.vercel.app, 1.0)",
        "Content-Type": "application/json"
    }
)

def get_commands_schema(premium: bool) -> list:
    cmds = [
        {
            "name": "store",
            "description": "เปิดแผงร้านค้าอัตโนมัติ (ขายยศ / ขายไอดี / ขายไฟล์)",
            "type": 1
        },
        {
            "name": "script",
            "description": "เปิดแผงรับสคริปต์โฮสต์และเช็กสถานะสคริปต์",
            "type": 1
        },
        {
            "name": "redeem",
            "description": "กรอกโค้ดเพื่อรับรางวัล พอยต์ ยศ หรือสินค้า",
            "type": 1,
            "options": [
                {
                    "name": "code",
                    "description": "รหัสโค้ดที่ต้องการใช้งาน",
                    "type": 3,
                    "required": True
                }
            ]
        },
        {
            "name": "announce",
            "description": "ส่งกล่องประกาศไปยังห้องที่กำหนด",
            "type": 1,
            "default_member_permissions": "8",
            "options": [
                {
                    "name": "channel",
                    "description": "ห้องปลายทางที่ต้องการส่งประกาศ",
                    "type": 7,
                    "channel_types": [0],
                    "required": True
                }
            ]
        },
        {
            "name": "profile",
            "description": "เช็กยอดเครดิต Mพอยต์ เลเวล และประวัติของคุณ",
            "type": 1
        }
    ]
    if premium:
        cmds.append({
            "name": "activity",
            "description": "[Premium] เปิดแผงกิจกรรมทั้งหมด (วงล้อ เสี่ยงดวง เปิดไพ่ ตีบอท ฟาร์มเวล รายวัน)",
            "type": 1
        })
    return cmds

async def sync_discord_bot(app_id: str, bot_token: str, endpoint_url: str, premium: bool) -> dict:
    headers = {"Authorization": f"Bot {bot_token.strip()}"}
    me_res = await _DISCORD.get("https://discord.com/api/v10/users/@me", headers=headers)
    if me_res.status_code != 200:
        return {"ok": False, "error": f"INVALID_BOT_TOKEN_{me_res.status_code}"}

    bot_info = me_res.json()
    ep_res = await _DISCORD.patch(
        f"https://discord.com/api/v10/applications/{app_id.strip()}",
        headers=headers,
        json={"interactions_endpoint_url": endpoint_url}
    )

    cmds = get_commands_schema(premium)
    cmd_res = await _DISCORD.put(
        f"https://discord.com/api/v10/applications/{app_id.strip()}/commands",
        headers=headers,
        json=cmds
    )
    if cmd_res.status_code not in (200, 201):
        return {
            "ok": False,
            "error": f"COMMAND_SYNC_FAILED_{cmd_res.status_code}",
            "detail": cmd_res.text[:200]
        }

    return {
        "ok": True,
        "bot_username": bot_info.get("username"),
        "bot_avatar": bot_info.get("avatar"),
        "endpoint_updated": ep_res.status_code == 200,
        "commands_synced": len(cmds)
    }

async def discord_rest(bot_token: str, method: str, path: str, json_body: dict = None) -> dict:
    headers = {"Authorization": f"Bot {bot_token.strip()}"}
    url = f"https://discord.com/api/v10{path}"
    try:
        if method == "POST":
            r = await _DISCORD.post(url, headers=headers, json=json_body)
        elif method == "PUT":
            r = await _DISCORD.put(url, headers=headers, json=json_body)
        elif method == "PATCH":
            r = await _DISCORD.patch(url, headers=headers, json=json_body)
        elif method == "DELETE":
            r = await _DISCORD.delete(url, headers=headers)
        else:
            r = await _DISCORD.get(url, headers=headers)
        return {"status": r.status_code, "data": r.json() if r.text else {}}
    except Exception as e:
        return {"status": 500, "error": str(e)}
