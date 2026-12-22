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
  document.getElementById("google-signin-wrap").classList.remove("hidden");
  document.getElementById("auth-divider").classList.remove("hidden");
  document.getElementById("auth-divider").textContent = registering ? "or sign up with email" : "or use your email";
  document.getElementById("email-otp-controls").classList.remove("hidden");
  otpSendButton.classList.toggle("hidden", registering);
  otpSendButton.textContent = registering ? "Resend verification code" : "Email me a sign-in code";
  otpVerifyButton.textContent = registering ? "Verify email and continue" : "Verify code";
  document.getElementById("password-login-fields").classList.remove("hidden");
  document.getElementById("forgot-password-open").classList.toggle("hidden", registering);
  document.getElementById("auth-password").required = true;
  document.getElementById("auth-password").autocomplete = registering ? "new-password" : "current-password";
  authSwitch.innerHTML = registering ? "Already have an account? <button type='button' id='switch-auth'>Log in</button>" : "New to CredoLens? <button type='button' id='switch-auth'>Create an account</button>";
  document.getElementById("switch-auth").addEventListener("click", () => showAuth(registering ? "login" : "register"));
  authMessage.textContent = "";
  document.getElementById("forgot-password-panel").classList.add("hidden");
  authForm.classList.remove("hidden");
  authSwitch.classList.remove("hidden");
  authForm.reset();
  otpPanel.classList.add("hidden");
  document.getElementById("otp-code").value = "";
  if (!dialog.open) dialog.showModal();
}
const otpSendButton = document.getElementById("otp-send-button");
const otpVerifyButton = document.getElementById("otp-verify-button");
const otpResendButton = document.getElementById("otp-resend-button");
const otpPanel = document.getElementById("otp-verify-panel");

function showForgotPassword() {
  document.getElementById("auth-title").textContent = "Reset your password.";
  document.getElementById("auth-description").textContent = "Enter your account email and we will send reset instructions if an account matches.";
  document.getElementById("google-signin-wrap").classList.add("hidden");
  document.getElementById("auth-divider").classList.add("hidden");
  authForm.classList.add("hidden");
  document.getElementById("email-otp-controls").classList.add("hidden");
  authSwitch.classList.add("hidden");
  document.getElementById("forgot-password-panel").classList.remove("hidden");
  document.getElementById("forgot-email").value = document.getElementById("auth-email").value;
  authMessage.textContent = "";
  document.getElementById("forgot-email").focus();
}
document.getElementById("forgot-password-open").addEventListener("click", showForgotPassword);
document.getElementById("forgot-password-back").addEventListener("click", () => showAuth("login"));
document.getElementById("forgot-password-submit").addEventListener("click", async () => {
  const forgotEmail = document.getElementById("forgot-email");
  const email = forgotEmail.value.trim();
  if (!email || !forgotEmail.validity.valid) {
    authMessage.textContent = "Enter a valid email address first.";
    forgotEmail.focus();
    return;
  }
  const button = document.getElementById("forgot-password-submit");
  button.disabled = true;
  authMessage.textContent = "Sending reset instructions…";
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/forgot-password", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ email })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not request a password reset.");
    authMessage.textContent = data.message || "If an active account matches, reset instructions will be sent.";
  } catch (error) { authMessage.textContent = error.message; }
  finally { button.disabled = false; }
});

async function requestEmailOtp() {
  const email = document.getElementById("auth-email").value.trim();
  if (!email) { authMessage.textContent = "Enter your email address first."; return; }
  otpSendButton.disabled = true;
  authMessage.textContent = authMode === "register" ? "Requesting a verification code…" : "Requesting a sign-in code…";
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/otp/request", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ email })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not send a sign-in code.");
    otpPanel.classList.remove("hidden");
    authMessage.textContent = data.message || "If an eligible account exists, a code will be sent.";
  } catch (error) { authMessage.textContent = error.message; }
  finally { otpSendButton.disabled = false; }
}
otpSendButton.addEventListener("click", requestEmailOtp);
otpResendButton.addEventListener("click", requestEmailOtp);
otpVerifyButton.addEventListener("click", async () => {
  const email = document.getElementById("auth-email").value.trim();
  const code = document.getElementById("otp-code").value.trim();
  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    authMessage.textContent = "Enter a valid email address first.";
    document.getElementById("auth-email").focus();
    return;
  }
  if (!/^\d{6}$/.test(code)) {
    authMessage.textContent = "Enter the six-digit code from your email.";
    document.getElementById("otp-code").focus();
    return;
  }
  otpVerifyButton.disabled = true;
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/otp/verify", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ email, code })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "The code could not be verified.");
    authMessage.textContent = "Email verified. Signed in successfully.";
    await refreshAccount();
    window.setTimeout(() => dialog.close(), 650);
  } catch (error) { authMessage.textContent = error.message; }
  finally { otpVerifyButton.disabled = false; }
});

async function initializeGoogleSignIn() {
  const buttonHost = document.getElementById("google-signin-button");
  const googleWrap = document.getElementById("google-signin-wrap");
  const divider = document.getElementById("auth-divider");
  if (!buttonHost || !googleWrap) return;

  googleWrap.classList.add("hidden");
  if (divider) divider.classList.add("hidden");

  try {
    const configResponse = await fetch("/api/v1/auth/google-client-config", {
      credentials: "same-origin",
      cache: "no-store"
    });
    if (!configResponse.ok) throw new Error("Google sign-in configuration could not be loaded.");
    const config = await configResponse.json();
    if (!config.client_id) return;

    let initialized = false;
    const drawButton = () => {
      if (initialized || !window.google?.accounts?.id) return false;
      window.google.accounts.id.initialize({
        client_id: config.client_id,
        callback: async (result) => {
          try {
            await getCsrf();
            const response = await fetch("/api/v1/auth/google", {
              method: "POST", credentials: "same-origin",
              headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
              body: JSON.stringify({ credential: result.credential })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Google sign-in failed.");
            authMessage.textContent = "Signed in successfully.";
            await refreshAccount();
            window.setTimeout(() => dialog.close(), 650);
          } catch (error) { authMessage.textContent = error.message; }
        }
      });
      buttonHost.innerHTML = "";
      window.google.accounts.id.renderButton(buttonHost, {
        theme: "outline", size: "large", shape: "rectangular",
        text: "continue_with", width: Math.min(320, Math.max(220, buttonHost.clientWidth || 320))
      });
      initialized = true;
      googleWrap.classList.remove("hidden");
      if (divider) divider.classList.remove("hidden");
      return true;
    };

    if (drawButton()) return;
    const script = document.querySelector('script[src*="accounts.google.com/gsi/client"]');
    if (script) script.addEventListener("load", drawButton, { once: true });
    const startedAt = Date.now();
    const retry = window.setInterval(() => {
      if (drawButton() || Date.now() - startedAt > 12000) {
        window.clearInterval(retry);
      }
    }, 100);
  } catch (error) {
    googleWrap.classList.add("hidden");
    if (divider) divider.classList.add("hidden");
    console.warn("CredoLens Google sign-in initialization:", error);
  }
}
initializeGoogleSignIn();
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
      authMessage.textContent = data.message || "Account created. Enter the code sent to your email.";
      otpPanel.classList.remove("hidden");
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
      if (user.is_admin) {
        document.getElementById("admin-dashboard").classList.remove("hidden");
        loadAdminActivity();
      } else {
        document.getElementById("admin-dashboard").classList.add("hidden");
      }
    } else {
      document.getElementById("admin-dashboard").classList.add("hidden");
      accountLabel.textContent = "Not signed in";
      loginOpen.classList.remove("hidden");
      registerOpen.classList.remove("hidden");
      logoutButton.classList.add("hidden");
    }
  } catch (_) {
    accountLabel.textContent = "Account status unavailable";
    loginOpen.classList.remove("hidden");
    registerOpen.classList.remove("hidden");
    logoutButton.classList.add("hidden");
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
function addReportText(parent, tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = value == null ? "" : String(value);
  parent.appendChild(element);
  return element;
}

function renderCredibilityReport(report, preparedSource = {}) {
  const resultsView = document.getElementById("results-view");
  const reportPanel = resultsView.querySelector(".results-empty");
  reportPanel.replaceChildren();
  document.getElementById("results-intro").textContent =
    "Evidence review completed. Open the original sources before relying on a finding.";

  addReportText(reportPanel, "p", "results-kicker", "CREDOLENS FINDING");
  if (preparedSource.title || preparedSource.type || preparedSource.doi || preparedSource.page_count) {
    const sourceMeta = document.createElement("div");
    sourceMeta.className = "prepared-source-meta";
    const sourceTypeLabels = { pasted_text: "Pasted text", article_url: "Article URL", research_pdf: "Research PDF" };
    const details = [sourceTypeLabels[preparedSource.type] || preparedSource.type, preparedSource.title, preparedSource.doi ? "DOI: " + preparedSource.doi : "", preparedSource.page_count ? preparedSource.page_count + " PDF pages" : ""];
    sourceMeta.textContent = details.filter(Boolean).join("  ·  ");
    reportPanel.appendChild(sourceMeta);
  }
  addReportText(reportPanel, "h3", "report-verdict", report.verdict || "Not enough evidence");
  addReportText(reportPanel, "p", "report-summary", report.summary || report.message || "No conclusive finding was available.");
  addReportText(reportPanel, "p", "report-meta",
    "Sources discovered: " + (report.sources_found ?? 0) +
    "  ·  Relevant candidates: " + (report.relevant_sources_found ?? 0) +
    "  ·  Sources cited: " + (report.sources_verified ?? 0));

  if (Array.isArray(report.claims) && report.claims.length) {
    addReportText(reportPanel, "h4", "report-section-title", "Claim-by-claim review");
    report.claims.forEach((claim, index) => {
      const section = document.createElement("section");
      section.className = "report-claim";
      addReportText(section, "h4", "", (index + 1) + ". " + (claim.claim || "Claim"));
      addReportText(section, "p", "claim-assessment", claim.assessment || "not_enough_evidence");
      addReportText(section, "p", "", claim.explanation || "No further explanation was returned.");
      (claim.evidence || []).forEach((item) => {
        const evidence = document.createElement("div");
        evidence.className = "source-item";
        addReportText(evidence, "strong", "", item.source?.title || "Source record");
        addReportText(evidence, "p", "", "Position: " + (item.stance || "unclear") + ". " + (item.reason || ""));
        if (item.quote) addReportText(evidence, "blockquote", "", "“" + item.quote + "”");
        const url = item.source?.url || (item.source?.doi ? "https://doi.org/" + item.source.doi : "");
        if (url && /^https?:\/\//i.test(url)) {
          const link = document.createElement("a");
          link.href = url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = "Open original source ↗";
          evidence.appendChild(link);
        }
        const assessment = item.source?.source_assessment;
        if (assessment && typeof assessment === "object") {
          const warnings = Array.isArray(assessment.review_warnings)
            ? assessment.review_warnings : [];
          const metadata = assessment.metadata_completeness;
          if (metadata || warnings.length) {
            const quality = document.createElement("div");
            quality.className = "source-assessment";
            if (metadata) {
              addReportText(quality, "p", "source-metadata-status",
                "Record details: " + metadata.replaceAll("_", " "));
            }
            if (warnings.length) {
              addReportText(quality, "strong", "", "Metadata to review");
              const warningLabels = {
                source_title_not_available: "Source title is missing from the record.",
                search_provider_not_identified: "Search provider is not identified.",
                author_not_identified_in_search_record: "Author is not identified in the search record.",
                publication_date_not_available_in_search_record: "Publication date is not available in the search record.",
                source_excerpt_not_available: "No source excerpt is available.",
                source_url_not_available: "No source URL is available.",
                doi_not_available_in_search_record: "DOI is not available in the scholarly record.",
                publication_venue_not_available_in_search_record: "Publication venue is not available in the scholarly record.",
                domain_not_available_for_review: "The domain could not be checked.",
                source_url_uses_unencrypted_http: "The source uses an unencrypted HTTP address."
              };
              const warningList = document.createElement("ul");
              warnings.forEach((warning) => {
                addReportText(warningList, "li", "", warningLabels[warning] || warning.replaceAll("_", " "));
              });
              quality.appendChild(warningList);
            }
            if (assessment.metadata_fields_missing?.length) {
              addReportText(quality, "p", "source-missing-fields",
                "Missing record fields: " + assessment.metadata_fields_missing.join(", ").replaceAll("_", " "));
            }
            if (assessment.domain_indicator) {
              addReportText(quality, "p", "source-domain-indicator",
                "Domain indicator: " + assessment.domain_indicator.replaceAll("_", " "));
            }
            evidence.appendChild(quality);
          }
          if (assessment.limitations) {
            addReportText(evidence, "p", "source-assessment-limitations",
              assessment.limitations);
          }
        }
        section.appendChild(evidence);
      });
      reportPanel.appendChild(section);
    });
  }

  if (!Array.isArray(report.claims) || !report.claims.length) {
    addReportText(reportPanel, "p", "report-no-claims",
      "No individual checkable claims were returned for this submission. Review the source records and limitations below.");
  }

  if (Array.isArray(report.limitations) && report.limitations.length) {
    addReportText(reportPanel, "h4", "report-section-title", "Limitations");
    const list = document.createElement("ul");
    report.limitations.forEach((item) => addReportText(list, "li", "", item));
    reportPanel.appendChild(list);
  }
  addReportText(reportPanel, "p", "report-caveat",
    report.message || "AI-assisted review only. The linked original sources are the evidence; the model's opinion is not proof.");
  resultsView.classList.remove("hidden");
  resultsView.scrollIntoView({ behavior: "smooth", block: "start" });
}

let loadedArticleSource = null;
const loadArticleButton = document.getElementById("load-article-button");
const articleReader = document.getElementById("article-reader");
const readerCompanion = document.getElementById("reader-companion");
const readerContent = document.getElementById("reader-content");
const readerTitle = document.getElementById("reader-title");
const readerSource = document.getElementById("reader-source");
const articleLoadStatus = document.getElementById("article-load-status");
let selectionVerifyButton = null;

function renderReaderText(text) {
  readerContent.replaceChildren();
  const blocks = String(text || "").split(/\n\s*\n/).map(value => value.trim()).filter(Boolean);
  blocks.forEach((block, index) => {
    const element = document.createElement(index === 0 ? "p" : "p");
    element.textContent = block;
    readerContent.appendChild(element);
  });
}

async function loadArticleForReader() {
  const url = articleUrl.value.trim();
  if (!url || !articleUrl.validity.valid || !/^https?:\/\//i.test(url)) {
    articleLoadStatus.textContent = "Enter a valid public article URL first.";
    articleUrl.focus();
    return;
  }
  loadArticleButton.disabled = true;
  articleLoadStatus.textContent = "Loading article text…";
  try {
    await getCsrf();
    const response = await fetch("/api/v1/analysis/prepare", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ type: "url", url })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load this article.");
    loadedArticleSource = data.source;
    readerTitle.textContent = data.source.title || "Article preview";
    readerSource.textContent = data.source.source_url || url;
    renderReaderText(data.source.text);
    articleReader.classList.remove("hidden");
    readerCompanion?.classList.remove("hidden");
    articleLoadStatus.textContent = "Article loaded. Select a passage to verify it.";
    articleReader.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    loadedArticleSource = null;
    articleReader.classList.add("hidden");
    articleLoadStatus.textContent = error.message || "Could not load this article.";
  } finally {
    loadArticleButton.disabled = false;
  }
}
loadArticleButton.addEventListener("click", loadArticleForReader);
let articleAutoLoadTimer = null;
articleUrl.addEventListener("input", () => {
  window.clearTimeout(articleAutoLoadTimer);
  const value = articleUrl.value.trim();
  if (!value || !/^https?:\/\//i.test(value)) return;
  articleAutoLoadTimer = window.setTimeout(() => {
    if (articleUrl.value.trim() === value) loadArticleForReader();
  }, 900);
});
articleUrl.addEventListener("change", () => {
  if (loadedArticleSource && loadedArticleSource.source_url !== articleUrl.value.trim()) {
    loadedArticleSource = null;
    articleReader.classList.add("hidden");
  }
});

let selectedPassageText = "";
let selectedPassageForCheck = false;
let selectedPdfForCheck = false;
const selectedPassageBox = document.getElementById("selected-passage");
const companionVerifyButton = document.getElementById("companion-verify-button");
function updateSelectedPassage(value) {
  selectedPassageText = String(value || "").trim();
  if (!selectedPassageBox || !companionVerifyButton) return;
  if (selectedPassageText.length >= 20) {
    selectedPassageBox.textContent = "“" + selectedPassageText.slice(0, 520) + (selectedPassageText.length > 520 ? "…" : "") + "”";
    companionVerifyButton.disabled = false;
  } else {
    selectedPassageBox.textContent = "Select at least 20 characters in the article. Your passage will appear here.";
    companionVerifyButton.disabled = true;
  }
}
document.addEventListener("selectionchange", () => {
  const selected = window.getSelection();
  if (!selected || selected.isCollapsed || !selected.toString().trim() ||
      !articleReader.contains(selected.anchorNode) || !articleReader.contains(selected.focusNode)) return;
  updateSelectedPassage(selected.toString());
});
companionVerifyButton?.addEventListener("click", () => {
  if (selectedPassageText.length < 20) return;
  claimText.value = selectedPassageText.slice(0, MAX_TEXT_LENGTH);
  claimText.dispatchEvent(new Event("input", { bubbles: true }));
  selectedPassageForCheck = true;
  checkerNotice.textContent = "Your selected passage is being checked. The complete evidence report will appear below.";
  const passageBox = document.getElementById("selected-passage");
  const selectionTip = document.querySelector("#reader-companion .companion-tip");
  if (passageBox) {
    passageBox.textContent = "Verification started. Your complete credibility report and sources will appear below.";
    passageBox.classList.add("verification-started");
  }
  if (selectionTip) selectionTip.hidden = true;
  companionVerifyButton.disabled = true;
  companionVerifyButton.textContent = "Verification started";
  checkButton.click();
  document.getElementById("results-view").scrollIntoView({ behavior: "smooth", block: "start" });
});
document.getElementById("open-pdf-tab")?.addEventListener("click", () => {
  document.getElementById("research-file").click();
});
researchFile.addEventListener("change", () => {
  selectedPdfForCheck = Boolean(researchFile.files && researchFile.files[0]);
  const status = document.getElementById("floating-pdf-name");
  if (status) status.textContent = researchFile.files[0] ? researchFile.files[0].name : "No PDF selected";
});
async function submitForCredibilityCheck(activeTab) {
  let preparedText = claimText.value.trim();
  let preparedSource = { type: "pasted_text", title: "Pasted text" };
  if (activeTab === "url" && loadedArticleSource &&
      loadedArticleSource.source_url === articleUrl.value.trim()) {
    preparedText = loadedArticleSource.text;
    preparedSource = loadedArticleSource;
  } else if (activeTab !== "text") {
    await getCsrf();
    let preparedResponse;
    if (activeTab === "url") {
      preparedResponse = await fetch("/api/v1/analysis/prepare", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({ type: "url", url: articleUrl.value.trim() })
      });
    } else {
      const formData = new FormData();
      formData.append("type", "pdf");
      formData.append("file", researchFile.files[0]);
      preparedResponse = await fetch("/api/v1/analysis/prepare", {
        method: "POST", credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken },
        body: formData
      });
    }
    const prepared = await preparedResponse.json();
    if (!preparedResponse.ok) throw new Error(prepared.error || "Could not prepare this content.");
    preparedText = prepared.source?.text || "";
    preparedSource = prepared.source || { type: activeTab === "url" ? "article_url" : "research_pdf" };
  }

  await getCsrf();
  const response = await fetch("/api/v1/analysis/evaluate", {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
    body: JSON.stringify({ text: preparedText })
  });
  const report = await response.json();
  if (!response.ok) throw new Error(report.error || "Credibility checking could not be completed.");
  renderCredibilityReport(report, preparedSource);
}

checkButton.addEventListener("click", async () => {
  const activeTab = selectedPassageForCheck ? "text" : (selectedPdfForCheck ? "pdf" : document.querySelector(".tab.active").dataset.tab);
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
    if (!/^https?:\/\//i.test(articleUrl.value.trim())) {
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

  checkButton.disabled = true;
  checkButton.textContent = "Checking evidence…";
  checkerNotice.textContent = "Preparing your content and reviewing available evidence. This may take a little while.";
  try {
    await submitForCredibilityCheck(activeTab);
    checkerNotice.textContent = "Evidence review completed.";
  } catch (error) {
    checkerNotice.textContent = error.message || "Credibility checking could not be completed. Please try again.";
    document.getElementById("results-view").classList.add("hidden");
  } finally {
    checkButton.disabled = false;
    selectedPassageForCheck = false;
    selectedPdfForCheck = false;
    checkButton.innerHTML = 'Check credibility <span aria-hidden="true">→</span>';
  }
});
document.getElementById("new-check-button").addEventListener("click", () => {
  document.getElementById("results-view").classList.add("hidden");
  checkerNotice.textContent = "Ready for another check. Choose a content type and submit when you are ready.";
  document.getElementById("checker").scrollIntoView({behavior:"smooth"});
});
document.getElementById("year").textContent = new Date().getFullYear();
const menuToggle = document.getElementById("menu-toggle");
const mainNav = document.querySelector(".main-nav");
function closeMobileNav() {
  mainNav.classList.remove("open");
  menuToggle.setAttribute("aria-expanded", "false");
  menuToggle.setAttribute("aria-label", "Open navigation");
}
menuToggle.addEventListener("click", () => {
  const open = mainNav.classList.toggle("open");
  menuToggle.setAttribute("aria-expanded", String(open));
  menuToggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
});
mainNav.querySelectorAll("a").forEach((link) => link.addEventListener("click", closeMobileNav));
refreshAccount();

// Add a PDF download action to each completed report. The browser's print
// dialog lets the user save the report as a PDF without a third-party service.
(function addReportDownloadButton() {
  const heading = document.querySelector(".results-heading");
  if (!heading || document.getElementById("download-report-button")) return;
  const button = document.createElement("button");
  button.type = "button";
  button.id = "download-report-button";
  button.className = "button button-quiet";
  button.textContent = "Download report (PDF)";
  button.addEventListener("click", () => window.print());
  const newCheck = document.getElementById("new-check-button");
  newCheck.insertAdjacentElement("afterend", button);
})();

// Account recovery actions use the same CSRF-protected API as sign-in.
document.getElementById("forgot-password").addEventListener("click", async () => {
  const email = document.getElementById("auth-email").value.trim() ||
    window.prompt("Enter the email address for your CredoLens account:");
  if (!email) return;
  const button = document.getElementById("forgot-password");
  button.disabled = true;
  authMessage.textContent = "Requesting password reset…";
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/forgot-password", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ email: email.trim() })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not request a password reset.");
    authMessage.textContent = data.message || "If the account matches, reset instructions will be sent.";
  } catch (error) {
    authMessage.textContent = error.message || "Password reset request failed.";
  } finally {
    button.disabled = false;
  }
});

document.getElementById("resend-verification").addEventListener("click", async () => {
  const email = document.getElementById("auth-email").value.trim() ||
    window.prompt("Enter the email address you registered with:");
  if (!email) return;
  const button = document.getElementById("resend-verification");
  button.disabled = true;
  authMessage.textContent = "Requesting a verification email…";
  try {
    await getCsrf();
    const response = await fetch("/api/v1/auth/resend-verification", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ email: email.trim() })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not request verification.");
    authMessage.textContent = data.message || "If the account needs verification, an email will be sent.";
  } catch (error) {
    authMessage.textContent = error.message || "Verification request failed.";
  } finally {
    button.disabled = false;
  }
});

 
async function loadAdminActivity() {
  const panel = document.getElementById("admin-dashboard");
  if (!panel || panel.classList.contains("hidden")) return;
  const status = document.getElementById("admin-status");
  status.textContent = "Loading account activity…";
  try {
    const response = await fetch("/api/v1/auth/admin/login-activity", {credentials:"same-origin"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load admin activity.");
    const usersBody = document.getElementById("admin-users");
    const loginsBody = document.getElementById("admin-logins");
    usersBody.replaceChildren();
    loginsBody.replaceChildren();
    const cell = (row, value) => {
      const td = document.createElement("td");
      td.textContent = value == null ? "—" : String(value);
      row.appendChild(td);
    };
    (data.users || []).forEach((user) => {
      const row = document.createElement("tr");
      cell(row, user.email);
      cell(row, (user.active ? "Active" : "Disabled") + (user.verified ? " · Verified" : " · Unverified") + (user.is_admin ? " · Admin" : ""));
      cell(row, user.created_at ? new Date(user.created_at).toLocaleString() : "—");
      cell(row, user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "Never");
      usersBody.appendChild(row);
    });
    (data.login_activity || []).forEach((event) => {
      const row = document.createElement("tr");
      cell(row, event.email);
      cell(row, event.method.replaceAll("_", " "));
      cell(row, event.occurred_at ? new Date(event.occurred_at).toLocaleString() : "—");
      loginsBody.appendChild(row);
    });
    status.textContent = (data.users || []).length + " accounts · " + (data.login_activity || []).length + " recent sign-ins";
  } catch (error) {
    status.textContent = error.message || "Could not load admin activity.";
  }
}
document.getElementById("admin-refresh")?.addEventListener("click", loadAdminActivity);
