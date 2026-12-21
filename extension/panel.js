const input = document.getElementById("content");
const status = document.getElementById("status");
const count = document.getElementById("count");
const resultBox = document.getElementById("result");
const serverInput = document.getElementById("server");
const MAX_CHARS = 50000;
input.maxLength = MAX_CHARS;

function cleanServer(value) {
  let cleaned = value.trim();
  while (cleaned.endsWith("/")) cleaned = cleaned.slice(0, -1);
  return cleaned;
}

async function loadServer() {
  try {
    const saved = await chrome.storage.local.get("credolensServer");
    serverInput.value = saved.credolensServer || "http://127.0.0.1:5000";
  } catch (error) {
    serverInput.value = "http://127.0.0.1:5000";
    status.textContent = "Could not load saved server settings.";
  }
}

document.getElementById("save-server").addEventListener("click", async () => {
  const value = cleanServer(serverInput.value);
  if (!/^https?:\/\//i.test(value)) {
    status.textContent = "Enter a valid server URL beginning with http:// or https://.";
    return;
  }
  try {
    await chrome.storage.local.set({ credolensServer: value });
    serverInput.value = value;
    status.textContent = "Server address saved.";
  } catch (error) {
    status.textContent = "Could not save the server address. Check extension permissions.";
  }
});

input.addEventListener("input", () => {
  count.textContent = input.value.length.toLocaleString() + " / " + MAX_CHARS.toLocaleString() + " characters";
});

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) throw new Error("No active page was found.");
  return tab;
}

document.getElementById("selected").addEventListener("click", async () => {
  try {
    const tab = await getActiveTab();
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => window.getSelection()?.toString() || ""
    });
    if (!result.trim()) {
      status.textContent = "Select some text on the page first.";
      return;
    }
    input.value = result.slice(0, MAX_CHARS);
    input.dispatchEvent(new Event("input"));
    status.textContent = "Selected text added. It has not been sent.";
  } catch (error) {
    status.textContent = "This page does not allow text selection access. Try a normal news article tab.";
  }
});

document.getElementById("page").addEventListener("click", async () => {
  try {
    const tab = await getActiveTab();
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        const root = document.querySelector("article") || document.querySelector("main") || document.body;
        return root?.innerText || "";
      }
    });
    input.value = (result || "").slice(0, MAX_CHARS);
    input.dispatchEvent(new Event("input"));
    status.textContent = input.value
      ? "Page text added. Review it before sending."
      : "No readable page text was found.";
  } catch (error) {
    status.textContent = "This page does not allow page text access. Try a normal news article tab.";
  }
});

function addText(parent, tag, text, className) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  el.textContent = text == null ? "" : String(text);
  parent.appendChild(el);
  return el;
}

function renderReport(report) {
  resultBox.replaceChildren();
  resultBox.classList.remove("hidden");
  addText(resultBox, "p", "CREDOLENS FINDING", "eyebrow");
  addText(resultBox, "h2", report.verdict || "Not enough evidence");
  addText(resultBox, "p", report.summary || report.message || "No conclusive finding was available.");
  addText(resultBox, "p",
    "Sources discovered: " + (report.sources_found ?? 0) +
    " · Relevant candidates: " + (report.relevant_sources_found ?? 0) +
    " · Sources cited: " + (report.sources_verified ?? 0), "meta");

  if (Array.isArray(report.claims) && report.claims.length) {
    addText(resultBox, "h3", "Claim-by-claim review");
    report.claims.forEach((claim, index) => {
      const section = document.createElement("article");
      section.className = "claim";
      addText(section, "h4", (index + 1) + ". " + (claim.claim || "Claim"));
      addText(section, "p", claim.assessment || "Not enough evidence", "assessment");
      addText(section, "p", claim.explanation || "");
      (claim.evidence || []).forEach(item => {
        const source = document.createElement("div");
        source.className = "source";
        addText(source, "strong", item.source?.title || "Source record");
        addText(source, "p", "Position: " + (item.stance || "unclear") + ". " + (item.reason || ""));
        if (item.quote) addText(source, "blockquote", "“" + item.quote + "”");
        const url = item.source?.url || (item.source?.doi ? "https://doi.org/" + item.source.doi : "");
        if (url && /^https?:\/\//i.test(url)) {
          const link = document.createElement("a");
          link.href = url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = "Open original source ↗";
          source.appendChild(link);
        }
        section.appendChild(source);
      });
      resultBox.appendChild(section);
    });
  }

  if (Array.isArray(report.limitations) && report.limitations.length) {
    addText(resultBox, "h3", "Limitations");
    const list = document.createElement("ul");
    report.limitations.forEach(item => addText(list, "li", item));
    resultBox.appendChild(list);
  }
  addText(resultBox, "p", report.message || "AI-assisted review only. Open original sources before relying on a finding.", "caveat");
}

async function getCsrfToken(server) {
  const response = await fetch(server + "/api/v1/csrf", {
    credentials: "include",
    cache: "no-store"
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || !data.csrf_token) {
    throw new Error("Could not start a secure session. Check the server URL and allowed origins.");
  }
  return data.csrf_token;
}

document.getElementById("check").addEventListener("click", async () => {
  const text = input.value.trim();
  if (text.length < 20) {
    status.textContent = "Add at least 20 characters before checking.";
    return;
  }
  const server = cleanServer(serverInput.value);
  if (!/^https?:\/\//i.test(server)) {
    status.textContent = "Set a valid CredoLens server URL first.";
    return;
  }

  const button = document.getElementById("check");
  button.disabled = true;
  resultBox.classList.add("hidden");
  status.textContent = "Checking available evidence. This may take a little while…";
  try {
    const csrfToken = await getCsrfToken(server);
    const response = await fetch(server + "/api/v1/analysis/evaluate", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ text })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || "CredoLens could not complete the check (HTTP " + response.status + ").");
    }
    renderReport(data);
    status.textContent = "Evidence review completed. Review the source links and limitations.";
  } catch (error) {
    status.textContent = error.message || "Could not connect to the CredoLens server. Check the server URL and try again.";
  } finally {
    button.disabled = false;
  }
});

loadServer();