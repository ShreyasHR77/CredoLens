const dialog = document.getElementById("auth-dialog");
const authForm = document.getElementById("auth-form");
const authMessage = document.getElementById("auth-message");
const authTitle = document.getElementById("auth-title");
const authDescription = document.getElementById("auth-description");
const authSubmit = document.getElementById("auth-submit");
const authSwitch = document.getElementById("auth-switch");
const switchButton = document.getElementById("switch-auth");
const accountLabel = document.getElementById("account-label");
const loginOpen = document.getElementById("login-open");
const registerOpen = document.getElementById("register-open");
const logoutButton = document.getElementById("logout-button");
let authMode = "login";
let csrfToken = "";

async function getCsrf() {
  const response = await fetch("/api/v1/csrf", { credentials: "same-origin" });
  if (!response.ok) throw new Error("Could not start a secure session. Refresh and try again.");
  const data = await response.json();
  csrfToken = data.csrf_token;
  return csrfToken;
}
function showAuth(mode) {
  authMode = mode;
  const registering = mode === "register";
  authTitle.textContent = registering ? "Create your account." : "Welcome back.";
  authDescription.textContent = registering ? "Save your reading desk and keep your checks together." : "Sign in to your CredoLens account.";
  authSubmit.innerHTML = registering ? "Create account <span aria-hidden='true'>→</span>" : "Log in <span aria-hidden='true'>→</span>";
  document.getElementById("auth-password").autocomplete = registering ? "new-password" : "current-password";
  authSwitch.innerHTML = registering ? "Already have an account? <button type='button' id='switch-auth'>Log in</button>" : "New to CredoLens? <button type='button' id='switch-auth'>Create an account</button>";
  document.getElementById("switch-auth").addEventListener("click", () => showAuth(registering ? "login" : "register"));
  authMessage.textContent = "";
  authForm.reset();
  if (!dialog.open) dialog.showModal();
}
loginOpen.addEventListener("click", () => showAuth("login"));
registerOpen.addEventListener("click", () => showAuth("register"));
switchButton.addEventListener("click", () => showAuth("register"));

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  authMessage.textContent = "Please wait…";
  authSubmit.disabled = true;
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/" + authMode, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({
        email: document.getElementById("auth-email").value.trim(),
        password: document.getElementById("auth-password").value
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || data.message || "Unable to complete this request.");
    if (authMode === "register") {
      authMessage.textContent = data.message || "Account created. Check your email to verify it.";
      return;
    }
    authMessage.textContent = "Signed in successfully.";
    await refreshAccount();
    window.setTimeout(() => dialog.close(), 650);
  } catch (error) {
    authMessage.textContent = error.message;
  } finally {
    authSubmit.disabled = false;
  }
});

async function refreshAccount() {
  try {
    const response = await fetch("/api/v1/auth/me", { credentials: "same-origin" });
    const data = await response.json();
    const user = data.user;
    if (user) {
      accountLabel.textContent = user.email;
      loginOpen.classList.add("hidden");
      registerOpen.classList.add("hidden");
      logoutButton.classList.remove("hidden");
    } else {
      accountLabel.textContent = "Not signed in";
      loginOpen.classList.remove("hidden");
      registerOpen.classList.remove("hidden");
      logoutButton.classList.add("hidden");
    }
  } catch (_) {
    accountLabel.textContent = "Account status unavailable";
  }
}
logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/logout", {
      method: "POST", credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken }
    });
    if (!response.ok) throw new Error("Sign out failed. Please try again.");
    await refreshAccount();
  } catch (error) {
    accountLabel.textContent = error.message;
  } finally {
    logoutButton.disabled = false;
  }
});

window.activateCredoLensTab = function (name) {
  const tab = document.querySelector('.tabs .tab[data-tab="' + name + '"]');
  if (!tab) return;
  document.querySelectorAll(".tabs .tab").forEach((item) => {
    const active = item === tab;
    item.classList.toggle("active", active);
    item.setAttribute("aria-selected", String(active));
    item.tabIndex = active ? 0 : -1;
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("hidden", panel.id !== "panel-" + name);
  });
};
const tabList = document.querySelector(".tabs");
function activateTab(tab) {
  if (!tab || !tab.dataset.tab) return;
  document.querySelectorAll(".tabs .tab").forEach((item) => {
    const selected = item === tab;
    item.classList.toggle("active", selected);
    item.setAttribute("aria-selected", String(selected));
    item.tabIndex = selected ? 0 : -1;
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("hidden", panel.id !== "panel-" + tab.dataset.tab);
  });
}
tabList.addEventListener("click", (event) => {
  const tab = event.target.closest(".tab[data-tab]");
  if (tab) activateTab(tab);
});
tabList.addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const tabs = [...tabList.querySelectorAll(".tab")];
  const current = tabs.indexOf(document.activeElement);
  let next = current;
  if (event.key === "ArrowRight") next = (current + 1) % tabs.length;
  if (event.key === "ArrowLeft") next = (current - 1 + tabs.length) % tabs.length;
  if (event.key === "Home") next = 0;
  if (event.key === "End") next = tabs.length - 1;
  event.preventDefault();
  tabs[next].focus();
  activateTab(tabs[next]);
});
const claimText = document.getElementById("claim-text");
claimText.addEventListener("input", () => {
  document.getElementById("text-count").textContent = claimText.value.length + " characters";
});
document.getElementById("research-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  document.getElementById("file-name").textContent = file ? file.name : "No file selected";
});
const checkerNotice = document.getElementById("checker-notice");
const checkButton = document.getElementById("check-button");
const articleUrl = document.getElementById("article-url");
const researchFile = document.getElementById("research-file");
const MAX_TEXT_LENGTH = 50000;
const MAX_FILE_SIZE = 10 * 1024 * 1024;

claimText.setAttribute("maxlength", String(MAX_TEXT_LENGTH));
claimText.addEventListener("input", () => {
  document.getElementById("text-count").textContent = claimText.value.length.toLocaleString() + " / " + MAX_TEXT_LENGTH.toLocaleString() + " characters";
});
researchFile.addEventListener("change", () => {
  const file = researchFile.files[0];
  document.getElementById("file-name").textContent = file ? file.name : "No file selected";
  if (file && (file.type !== "application/pdf" || !file.name.toLowerCase().endsWith(".pdf"))) {
    researchFile.value = "";
    document.getElementById("file-name").textContent = "No file selected";
    checkerNotice.textContent = "Please choose a valid PDF file.";
  } else if (file && file.size > MAX_FILE_SIZE) {
    researchFile.value = "";
    document.getElementById("file-name").textContent = "No file selected";
    checkerNotice.textContent = "The PDF must be 10 MB or smaller.";
  } else if (file) {
    checkerNotice.textContent = "PDF selected. It will not be uploaded until you choose Check credibility.";
  }
});
articleUrl.addEventListener("input", () => {
  if (articleUrl.value && !articleUrl.validity.valid) checkerNotice.textContent = "Enter a valid web address starting with https://.";
  else checkerNotice.textContent = "";
});
checkButton.addEventListener("click", () => {
  const activeTab = document.querySelector(".tab.active").dataset.tab;
  if (activeTab === "text" && !claimText.value.trim()) {
    checkerNotice.textContent = "Paste an article or claim before continuing.";
    claimText.focus();
    return;
  }
  if (activeTab === "text" && claimText.value.trim().length < 20) {
    checkerNotice.textContent = "Please add a little more context (at least 20 characters).";
    claimText.focus();
    return;
  }
  if (activeTab === "url") {
    if (!articleUrl.value.trim() || !articleUrl.validity.valid) {
      checkerNotice.textContent = "Enter a valid article URL before continuing.";
      articleUrl.focus();
      return;
    }
    if (!/^https?:\\/\\//i.test(articleUrl.value.trim())) {
      checkerNotice.textContent = "Use a web address beginning with http:// or https://.";
      articleUrl.focus();
      return;
    }
  }
  if (activeTab === "pdf") {
    const file = researchFile.files[0];
    if (!file) { checkerNotice.textContent = "Choose a research PDF before continuing."; return; }
    if (file.type !== "application/pdf" || !file.name.toLowerCase().endsWith(".pdf") || file.size > MAX_FILE_SIZE) {
      checkerNotice.textContent = "Choose a valid PDF file no larger than 10 MB."; return;
    }
  }
  checkerNotice.textContent = "Your input is valid. The analysis service is not connected yet, so nothing has been sent.";
  document.getElementById("results-view").classList.remove("hidden");
  document.getElementById("results-view").scrollIntoView({behavior:"smooth",block:"start"});
});
document.getElementById("new-check-button").addEventListener("click", () => {
  document.getElementById("results-view").classList.add("hidden");
  document.getElementById("checker").scrollIntoView({behavior:"smooth"});
});
document.getElementById("year").textContent = new Date().getFullYear();
document.getElementById("menu-toggle").addEventListener("click", (event) => {
  const open = document.querySelector(".main-nav").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
refreshAccount();