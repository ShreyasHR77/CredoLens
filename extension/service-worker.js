chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
});
chrome.runtime.onMessage.addListener((message, sender) => {
  if (message?.type === "CREDOLENS_OPEN_PANEL" && sender.tab?.id !== undefined) {
    chrome.sidePanel.open({ tabId: sender.tab.id });
  }
});