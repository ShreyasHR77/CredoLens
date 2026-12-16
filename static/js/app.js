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

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((item) => {
      item.classList.toggle("active", item === tab);
      item.setAttribute("aria-selected", item === tab ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.add("hidden"));
    document.getElementById("panel-" + tab.dataset.tab).classList.remove("hidden");
  });
});
const claimText = document.getElementById("claim-text");
claimText.addEventListener("input", () => {
  document.getElementById("text-count").textContent = claimText.value.length + " characters";
});
document.getElementById("research-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  document.getElementById("file-name").textContent = file ? file.name : "No file selected";
});
document.getElementById("check-button").addEventListener("click", () => {
  document.getElementById("checker-notice").textContent = "The analysis engine is not connected yet. Your content has not been sent or uploaded.";
});
document.getElementById("year").textContent = new Date().getFullYear();
document.getElementById("menu-toggle").addEventListener("click", (event) => {
  const open = document.querySelector(".main-nav").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
refreshAccount();