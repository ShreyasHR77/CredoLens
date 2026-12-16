const input = document.getElementById("content");
const status = document.getElementById("status");
const count = document.getElementById("count");
const MAX_CHARS = 50000;
input.maxLength = MAX_CHARS;
input.addEventListener("input", () => count.textContent = input.value.length.toLocaleString() + " characters");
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
    if (!result.trim()) { status.textContent = "Select some text on the page first."; return; }
    input.value = result.slice(0, MAX_CHARS);
    input.dispatchEvent(new Event("input"));
    status.textContent = "Selected text added. It has not been sent.";
  } catch (_) { status.textContent = "This page does not allow text selection access."; }
});
document.getElementById("page").addEventListener("click", async () => {
  try {
    const tab = await getActiveTab();
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => document.body?.innerText || ""
    });
    input.value = (result || "").slice(0, MAX_CHARS);
    input.dispatchEvent(new Event("input"));
    status.textContent = input.value ? "Page text added. It has not been sent." : "No readable page text was found.";
  } catch (_) { status.textContent = "This page does not allow page text access."; }
});
document.getElementById("check").addEventListener("click", () => {
  if (input.value.trim().length < 20) {
    status.textContent = "Add at least 20 characters before checking.";
    return;
  }
  status.textContent = "Your text is ready. The analysis service is not connected yet, so nothing has been sent.";
});