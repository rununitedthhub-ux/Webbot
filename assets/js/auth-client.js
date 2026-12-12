let otpCountdownTimer = null;

function showToast(message, isError = false) {
  const toast = document.getElementById("toastPill");
  const iconEl = document.getElementById("toastIcon");
  const textEl = document.getElementById("toastText");
  iconEl.innerHTML = ICONS.shieldCheck;
  iconEl.style.color = isError ? "var(--danger)" : "var(--ai-cyan)";
  textEl.textContent = message;
  toast.classList.add("show");
  clearTimeout(window._toastHide);
  window._toastHide = setTimeout(() => {
    toast.classList.remove("show");
  }, 3600);
}

function toggleDrawer(forceState) {
  const drawer = document.getElementById("rightDrawer");
  const backdrop = document.getElementById("drawerBackdrop");
  const hamBtn = document.getElementById("hamBtn");
  const willOpen = typeof forceState === "boolean" ? forceState : !drawer.classList.contains("open");

  drawer.classList.toggle("open", willOpen);
  backdrop.classList.toggle("show", willOpen);
  hamBtn.classList.toggle("is-open", willOpen);
}

function switchAuthView(mode) {
  const loginView = document.getElementById("loginView");
  const registerView = document.getElementById("registerView");
  const memberView = document.getElementById("memberView");

  loginView.style.display = mode === "login" ? "block" : "none";
  registerView.style.display = mode === "register" ? "block" : "none";
  memberView.style.display = mode === "member" ? "block" : "none";
  toggleDrawer(false);
}

function startOtpTimer(seconds = 45) {
  const btn = document.getElementById("sendOtpBtn");
  const label = document.getElementById("sendOtpLabel");
  let remain = seconds;
  btn.disabled = true;
  clearInterval(otpCountdownTimer);

  otpCountdownTimer = setInterval(() => {
    remain -= 1;
    if (remain <= 0) {
      clearInterval(otpCountdownTimer);
      btn.disabled = false;
      label.textContent = "ส่ง OTP อีกครั้ง";
    } else {
      label.textContent = `รอ ${remain} วิ`;
    }
  }, 1000);
}

async function requestEmailOtp() {
  const username = document.getElementById("regUsername").value.trim();
  const email = document.getElementById("regEmail").value.trim();
  const btn = document.getElementById("sendOtpBtn");
  const label = document.getElementById("sendOtpLabel");

  if (!username || !email) {
    showToast("กรุณากรอกชื่อผู้ใช้และอีเมลก่อนกดส่ง OTP", true);
    return;
  }

  btn.disabled = true;
  label.textContent = "กำลังส่ง...";

  try {
    const res = await fetch("/api/auth/send-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, email })
    });
    const data = await res.json();
    if (!res.ok) {
      btn.disabled = false;
      label.textContent = "ส่ง OTP";
      showToast(data.detail || "ไม่สามารถส่ง OTP ได้", true);
      return;
    }

    document.getElementById("otpFieldBox").classList.add("visible");
    document.getElementById("regOtp").focus();
    startOtpTimer(45);

    if (data.dev_mode && data.dev_otp) {
      document.getElementById("regOtp").value = data.dev_otp;
      showToast(`รหัส OTP ทดสอบของคุณคือ ${data.dev_otp}`);
    } else {
      showToast(data.message || "ส่งรหัส OTP ไปยังอีเมลเรียบร้อยแล้ว");
    }
  } catch (err) {
    btn.disabled = false;
    label.textContent = "ส่ง OTP";
    showToast("เกิดข้อผิดพลาดในการเชื่อมต่อเซิร์ฟเวอร์", true);
  }
}

async function submitRegister(e) {
  e.preventDefault();
  const username = document.getElementById("regUsername").value.trim();
  const email = document.getElementById("regEmail").value.trim();
  const password = document.getElementById("regPassword").value.trim();
  const otp = document.getElementById("regOtp").value.trim();
  const submitBtn = document.getElementById("regSubmitBtn");

  if (!otp || otp.length !== 6) {
    showToast("กรุณากดส่ง OTP และกรอกรหัส 6 หลักที่ได้รับในอีเมล", true);
    return;
  }

  submitBtn.disabled = true;
  try {
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, email, password, otp })
    });
    const data = await res.json();
    submitBtn.disabled = false;

    if (!res.ok) {
      showToast(data.detail || "สมัครสมาชิกไม่สำเร็จ", true);
      return;
    }

    localStorage.setItem("aether_token", data.token);
    showToast("ยืนยันอีเมลและสมัครสมาชิกสำเร็จ");
    renderAuthenticatedState(data.user);
  } catch (err) {
    submitBtn.disabled = false;
    showToast("ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้", true);
  }
}

async function submitLogin(e) {
  e.preventDefault();
  const identifier = document.getElementById("loginIdentifier").value.trim();
  const password = document.getElementById("loginPassword").value.trim();
  const submitBtn = document.getElementById("loginSubmitBtn");

  submitBtn.disabled = true;
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ identifier, password })
    });
    const data = await res.json();
    submitBtn.disabled = false;

    if (!res.ok) {
      showToast(data.detail || "เข้าสู่ระบบไม่สำเร็จ", true);
      return;
    }

    localStorage.setItem("aether_token", data.token);
    showToast(`ยินดีต้อนรับกลับ ${data.user.username}`);
    renderAuthenticatedState(data.user);
  } catch (err) {
    submitBtn.disabled = false;
    showToast("ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้", true);
  }
}

function renderAuthenticatedState(user) {
  document.getElementById("memId").textContent = user.id;
  document.getElementById("memUsername").textContent = user.username;
  document.getElementById("memEmail").textContent = user.email;
  document.getElementById("memRole").textContent = user.role.toUpperCase();

  document.getElementById("drawerGuestButtons").style.display = "none";
  document.getElementById("drawerMemberButtons").style.display = "flex";
  switchAuthView("member");
}

function logoutAccount() {
  localStorage.removeItem("aether_token");
  document.getElementById("drawerGuestButtons").style.display = "flex";
  document.getElementById("drawerMemberButtons").style.display = "none";
  switchAuthView("login");
  showToast("ออกจากระบบเรียบร้อยแล้ว");
}

async function bootstrapApp() {
  mountSvgIcons();
  try {
    const cfgRes = await fetch("/api/config");
    const cfg = await cfgRes.json();
    if (cfg.site_name) {
      document.getElementById("brandTitle").textContent = cfg.site_name;
      document.getElementById("drawerBrandTitle").textContent = cfg.site_name;
    }
  } catch (_) {}

  const savedToken = localStorage.getItem("aether_token");
  if (savedToken) {
    try {
      const meRes = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${savedToken}` }
      });
      if (meRes.ok) {
        const meData = await meRes.json();
        renderAuthenticatedState(meData.user);
        return;
      }
      localStorage.removeItem("aether_token");
    } catch (_) {}
  }
  switchAuthView("login");
}

document.addEventListener("DOMContentLoaded", bootstrapApp);
