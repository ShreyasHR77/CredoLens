(() => {
  if (window.top !== window || document.getElementById("credolens-floating-button")) return;
  const button = document.createElement("button");
  button.id = "credolens-floating-button";
  button.type = "button";
  button.textContent = "C";
  button.title = "Open CredoLens";
  button.setAttribute("aria-label", "Open CredoLens");
  Object.assign(button.style, {
    position: "fixed", right: "22px", bottom: "22px", zIndex: "2147483647",
    width: "48px", height: "48px", border: "0", borderRadius: "50%",
    background: "#a4422f", color: "#fffdf8", font: "600 24px Georgia,serif",
    boxShadow: "0 5px 18px rgba(0,0,0,.22)", cursor: "pointer"
  });
  button.addEventListener("click", () => {
    chrome.runtime.sendMessage({ type: "CREDOLENS_OPEN_PANEL" });
  });
  document.documentElement.appendChild(button);
})();