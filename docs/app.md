# The EAIAG app

The app is the website itself, put on a phone's home screen. There is no separate app, no app store and no cost. A story that goes live on the website is in the app at once.

- Page for readers: `/app`, with an install button (Android), steps for iPhone, a WhatsApp link to share and, last, a QR code (owner, 27 Dec 2026: all three, but most readers do not scan codes).
- Links to it: the phone menu and the footer.
- Inside Facebook, Instagram and TikTok, phones cannot install apps from a page. The page notices this and says how to open it in the browser.
- Without a connection: the front page, the eight newest stories and any story the reader has opened (up to 60) can be read. On phones set to save data, only opened stories are kept.
- Online, the network always comes first. A story removed from the website is also removed from the phone when the reader next opens it online.
- Files: `eaiag/static/sw.js` (served as `/sw.js`), `MANIFEST` in `eaiag/publish.py`, `eaiag/static/icons/`. The icon uses the website's current mark; replace the four files when the owner sends the final logo.

Not built: notifications. They need a small server to send them.
