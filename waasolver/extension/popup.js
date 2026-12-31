













const AI_URL = "https://aistudio.google.com/";
const MAX_AUTHUSER = 9;



function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function pickGoogleCookies(all) {
  return (all || [])
    .filter((c) => /(^|\.)google\.com$/.test(String(c.domain || "").replace(/^\./, ""))
             || String(c.domain || "").indexOf("googleusercontent") >= 0)
    .map((c) => ({
      name: c.name,
      value: c.value,
      domain: c.domain,
      path: c.path || "/",
      secure: !!c.secure,
      httpOnly: !!c.httpOnly,
      expires: Math.floor(c.expirationDate || 0)
    }));
}

function hasLogin(cookies) {
  const names = cookies.map((c) => c.name);
  return names.includes("SID") && names.includes("SAPISID");
}

function emailFromHtml(html) {
  const text = String(html || "");
  const m = text.match(/"oPEP7c":"([^"]+)"/);
  if (m && m[1] && m[1].indexOf("@") >= 0) return m[1].toLowerCase();
  const found = text.match(/[a-zA-Z0-9._%+\-]+@(gmail|googlemail|google)\.com/g) || [];
  for (const e of found) return e.toLowerCase();
  return null;
}

/* --------------------------- probe layers ---------------------------- */

async function fetchProbe(n) {
  const resp = await fetch(AI_URL + "?authuser=" + n, {
    credentials: "include",
    redirect: "follow"
  });
  const html = await resp.text();
  return emailFromHtml(html);
}

function swProbe(n) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (v) => { if (!settled) { settled = true; resolve(v); } };
    try {
      chrome.runtime.sendMessage({ type: "probe", n: n }, (r) => {
        if (chrome.runtime.lastError) return done(null);
        done((r && r.email) || null);
      });
      setTimeout(() => done(null), 40000);
    } catch (e) {
      done(null);
    }
  });
}

async function tabProbe(n, onStatus) {
  if (!chrome.tabs || !chrome.scripting) return null;
  let tabId = null;
  try {
    const tab = await chrome.tabs.create({ url: AI_URL + "?authuser=" + n, active: false });
    tabId = tab && tab.id;
  } catch (e) {
    return null;
  }
  if (typeof tabId !== "number") return null;
  const close = async () => { try { await chrome.tabs.remove(tabId); } catch (e) {} };
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    try {
      const results = await chrome.scripting.executeScript({
        target: { tabId: tabId },
        func: () => {
          const text = Array.from(document.scripts || [])
            .map((s) => s.textContent || "").join("\n");
          const m = text.match(/"oPEP7c":"([^"]+)"/);
          return m ? m[1] : null;
        }
      });
      const email = results && results[0] && results[0].result;
      if (email && String(email).indexOf("@") >= 0) {
        await close();
        return String(email).toLowerCase();
      }
    } catch (e) {

    }
    await sleep(800);
  }
  await close();
  return null;
}



async function discoverAccounts(setStatus) {

  let first = null;
  try { first = await fetchProbe(0); } catch (e) { first = null; }
  if (first) {
    const out = [{ authuser: 0, email: first }];
    for (let n = 1; n <= MAX_AUTHUSER; n++) {
      setStatus("busy", "در حال چکِ جیمیل " + (n + 1) + " …", "ایمیلِ حساب‌های بعدی از AI Studio خوانده می‌شود.");
      let e = null;
      try { e = await fetchProbe(n); } catch (err) { e = null; }
      if (!e || out.some((a) => a.email === e)) break;
      out.push({ authuser: n, email: e });
    }
    return out;
  }


  first = await swProbe(0);
  if (first) {
    const out = [{ authuser: 0, email: first }];
    for (let n = 1; n <= MAX_AUTHUSER; n++) {
      setStatus("busy", "در حال چکِ جیمیل " + (n + 1) + " …", "از پس‌زمینهٔ افزونه ادامه می‌دهیم.");
      let e = await swProbe(n);
      if (!e || out.some((a) => a.email === e)) break;
      out.push({ authuser: n, email: e });
    }
    return out;
  }


  setStatus("busy", "بازکردن AI Studio برای جیمیل ۱ …", "کوکی در fetch ضمیمه نشد — سایت در تب باز و از صفحه خوانده می‌شود.");
  first = await tabProbe(0, setStatus);
  if (first) {
    const out = [{ authuser: 0, email: first }];
    for (let n = 1; n <= MAX_AUTHUSER; n++) {
      setStatus("busy", "بازکردن AI Studio برای جیمیل " + (n + 1) + " …", "تک‌تکِ حساب‌ها در تب چک می‌شوند.");
      let e = await tabProbe(n, setStatus);
      if (!e || out.some((a) => a.email === e)) break;
      out.push({ authuser: n, email: e });
    }
    return out;
  }
  return [];
}



async function getJar(storeId) {
  const query = storeId ? { url: AI_URL, storeId: storeId } : { url: AI_URL };
  try {
    return pickGoogleCookies(await chrome.cookies.getAll(query));
  } catch (e) {
    return [];
  }
}



function setStatus(kind, title, detail) {
  document.getElementById("statusDot").className = "dot " + kind;
  document.getElementById("statusTitle").textContent = title;
  document.getElementById("statusDetail").textContent = detail || "";
}

function toast(message, isError) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = isError ? "err" : "";
  setTimeout(() => el.classList.add("hidden"), 4000);
}

function renderAccounts(accounts) {
  const box = document.getElementById("accountList");
  if (!accounts.length) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = accounts.map((a) => {
    const name = a.email || "بدون نام";
    const au = (typeof a.authuser === "number") ? a.authuser : 0;
    return '<div class="acc"><span>' + name.replace(/[<>&]/g, "") + "</span>"
      + '<span class="meta">authuser ' + au + " · " + (a.cookies || []).length + " کوکی</span></div>";
  }).join("");
}

function toBase64(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}



async function grabAll(setStatus) {
  const jar = await getJar();
  if (!jar.length || !hasLogin(jar)) {
    return { accounts: [], jar: jar };
  }
  const found = await discoverAccounts(setStatus);
  if (!found.length) {

    return { accounts: [{ email: "", authuser: 0, cookies: jar }], jar: jar };
  }
  return {
    accounts: found.map((a) => ({ email: a.email, authuser: a.authuser, cookies: jar })),
    jar: jar
  };
}

async function runCapture() {
  const button = document.getElementById("btnGrab");
  const out = document.getElementById("out");
  button.disabled = true;
  setStatus("busy", "در حال دریافت همهٔ جیمیل‌ها…",
           "سایت باز می‌شود، حساب‌ها تک‌تک چک می‌شوند — چند لحظه صبر کن.");
  try {
    if (!chrome.cookies) {
      setStatus("bad", "دسترسی به کوکی نیست",
               "این مرورگر به chrome.cookies دسترسی نمی‌دهد — از کرومِ دسکتاپ یا کاناریِ اندروید استفاده کن.");
      return;
    }
    const r = await grabAll(setStatus);
    const accounts = r.accounts;
    if (!accounts.length) {
      let detail = "هیچ کوکیِ لاگین گوگل در این مرورگر پیدا نشد.";
      if (r.jar.length) {
        detail = r.jar.length + " کوکیِ گوگل پیدا شد اما کوکیِ لاگین (SID/SAPISID) میان آن‌ها نیست.";
      }
      detail += " اول در همین مرورگر وارد aistudio.google.com شو و دوباره بزن.";
      setStatus("bad", "جیمیلی پیدا نشد", detail);
      out.value = "";
      renderAccounts([]);
      return;
    }
    renderAccounts(accounts);
    const payload = { v: 3, accounts: accounts };
    const b64 = toBase64(JSON.stringify(payload));
    out.value = b64;
    const names = accounts.map((a) => a.email).filter(Boolean);
    let copied = false;
    try {
      await navigator.clipboard.writeText(b64);
      copied = true;
    } catch (e) {}
    const label = names.length
      ? accounts.length + " جیمیل: " + names.join("، ")
      : "۱ جیمیل (بدون نام — در اپ «حساب ۱» دیده می‌شود)";
    setStatus("ok", accounts.length + " جیمیل گرفته و " + (copied ? "کپی شد" : "آماده شد"), label);
    toast((copied ? "کپی شد — " : "") + accounts.length + " جیمیل");
  } catch (e) {
    setStatus("bad", "خطا", String((e && e.message) || e));
  } finally {
    button.disabled = false;
  }
}

document.getElementById("btnGrab").addEventListener("click", runCapture);
