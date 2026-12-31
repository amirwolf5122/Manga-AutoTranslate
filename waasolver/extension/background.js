



const AI_URL = "https://aistudio.google.com/";

function emailFromHtml(html) {
  const text = String(html || "");
  const m = text.match(/"oPEP7c":"([^"]+)"/);
  if (m && m[1] && m[1].indexOf("@") >= 0) return m[1].toLowerCase();
  const found = text.match(/[a-zA-Z0-9._%+\-]+@(gmail|googlemail|google)\.com/g) || [];
  for (const e of found) return e.toLowerCase();
  return null;
}

async function probe(n) {
  const url = AI_URL + "?authuser=" + n;
  const resp = await fetch(url, {
    credentials: "include",
    redirect: "follow"
  });
  const html = await resp.text();
  return emailFromHtml(html);
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.type !== "probe") return;
  probe(msg.n)
    .then((email) => sendResponse({ email: email || null }))
    .catch(() => sendResponse({ email: null }));
  return true;
});
