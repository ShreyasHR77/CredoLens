# CredoLens Chrome Extension

The extension adds a floating **C** button to ordinary HTTP/HTTPS pages. Select text on a page or copy the readable page text into the side panel, review it, and explicitly choose **Check credibility** to submit it to your CredoLens Flask server.

## Load it in Chrome

1. Pull the latest repository changes.
2. Open `chrome://extensions` in Chrome.
3. Turn on **Developer mode**.
4. Select **Load unpacked**.
5. Choose the repository's `extension` folder.
6. Open a news article. The floating CredoLens button should appear near the bottom-right corner.
7. Open the panel and set **CredoLens server URL** to your running app, for example `http://127.0.0.1:5000`, or your deployed HTTPS URL. Select **Save server**.
8. Use **Use selected text** or **Use current page**, review the extracted text, then choose **Check credibility**.

You can also open the side panel from the CredoLens toolbar icon.

## Notes

- The extension uses the existing `POST /api/v1/analysis/evaluate` endpoint. It does not create a separate verdict engine.
- Nothing is submitted until the user chooses **Check credibility**.
- Page extraction is best-effort. Paywalled pages, dynamically rendered articles, browser-internal pages, and some protected sites may not expose readable text.
- The extension asks for access to HTTP and HTTPS pages so it can show the floating button and connect to the server URL configured by the user.
- For local testing, keep the Flask server running. For use on other devices, configure a deployed HTTPS CredoLens server.
- This is an unpacked developer installation, not a Chrome Web Store publication.
