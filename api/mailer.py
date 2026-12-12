import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import httpx

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
RESEND_FROM = os.environ.get("RESEND_FROM_EMAIL", "onboarding@resend.dev").strip()

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").strip()

async def send_otp_email(to_email: str, otp_code: str, site_name: str = "AETHER AI") -> dict:
    html_body = f"""
    <div style="background:#090b10;color:#f8fafc;padding:32px;font-family:sans-serif;border-radius:16px;max-width:460px;margin:auto;border:1px solid #1e293b;">
      <h2 style="margin:0 0 12px;color:#38bdf8;">{site_name}</h2>
      <p style="color:#94a3b8;font-size:14px;margin:0 0 20px;">รหัสยืนยันตัวตน (OTP) สำหรับการสมัครสมาชิกของคุณคือ:</p>
      <div style="background:#0f172a;border:1px solid #38bdf8;border-radius:12px;padding:18px;text-align:center;font-size:32px;font-weight:800;letter-spacing:8px;color:#ffffff;">
        {otp_code}
      </div>
      <p style="color:#64748b;font-size:12px;margin:20px 0 0;">รหัสนี้มีอายุการใช้งาน 5 นาที หากคุณไม่ได้ทำรายการนี้ กรุณาเพิกเฉยต่ออีเมลฉบับนี้</p>
    </div>
    """

    if RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {RESEND_API_KEY}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "from": f"{site_name} <{RESEND_FROM}>",
                        "to": [to_email],
                        "subject": f"[{otp_code}] รหัสยืนยันการสมัครสมาชิก {site_name}",
                        "html": html_body
                    }
                )
                if r.status_code in (200, 201):
                    return {"sent": True, "provider": "resend"}
                return {"sent": False, "error": f"RESEND_ERR_{r.status_code}"}
        except Exception as e:
            return {"sent": False, "error": str(e)}

    if SMTP_USER and SMTP_PASS:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"[{otp_code}] รหัสยืนยันการสมัครสมาชิก {site_name}"
            msg["From"] = f"{site_name} <{SMTP_USER}>"
            msg["To"] = to_email
            msg.attach(MIMEText(html_body, "html", "utf-8"))

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(SMTP_USER, [to_email], msg.as_string())
            return {"sent": True, "provider": "smtp"}
        except Exception as e:
            return {"sent": False, "error": str(e)}

    return {"sent": False, "provider": "unconfigured"}
