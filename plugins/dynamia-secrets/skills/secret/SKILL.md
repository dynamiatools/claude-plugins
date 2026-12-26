---
name: secret
description: Stores and uses development secrets (a local test account's password, a sandbox API key) that Claude never sees, with dev-secret. The user can hand one over from a phone as encrypted text pasted in the chat. Use when a task needs a dev password or token, when the user is about to type one in the chat, or asks to save, change, list or remove a dev secret. Triggers on prompts like "te paso la clave", "guarda este secreto", "store this dev password".
---

# secret

Development only: local test accounts, sandbox keys, disposable services. Refuse production, bank and personal passwords.

`dev-secret` below means `python3 "${CLAUDE_PLUGIN_ROOT}/bin/dev-secret"`.

## Rules

- A value never appears in a command, a file you write, a script's return value, a screenshot or your answer. Do not open `~/.config/dynamia-secrets`; a guard hook denies it. It guards against mistakes, it is not a sandbox: do not look for another way in.
- If the user types a value in the chat anyway, do not repeat it. Say that it stays in the history and offer the encrypted way for next time.

## Get a secret

Run `dev-secret list` first (names only). If it is missing, pick by where the user is:

- **At the computer:** they run `! python3 "<this plugin's folder>/bin/dev-secret" set NAME`, with the real path written out. It asks for the value without showing it.
- **On a phone or another device:**
  1. `dev-secret request NAME --page <scratch folder>/index.html` (`--replace` to change an existing one). The page holds only a public key.
  2. Read the page, then publish it as a **private** artifact, unchanged, with the title "Encrypt a dev secret". Give the user the link: they type the value there, tap Encrypt, and paste the `dsec1:...` text in the chat. If you cannot publish pages, send them the file, or use the terminal way.
  3. `dev-secret receive "<that text>"`. It is stored and the key is destroyed, so the text in the history is useless. The request works once and for 30 minutes.
- **A new random one:** `dev-secret gen NAME`.

## Use a secret

- **In a command:** `dev-secret run --env DB_PASSWORD={NAME} -- <command>`. The value is only in that command's environment, and its output is redacted. Never run something whose purpose is to print it.
- **In a local login form, with a browser tool:**
  1. In the background: `dev-secret offer NAME --origin http://app.localhost:8080`. It prints a URL that works once, for 2 minutes, and only for that site. Local sites only.
  2. In the page, put it straight into the field and return nothing:
     ```js
     await page.locator('input[type=password]').evaluate(async (el, url) => {
       const r = await fetch(url);
       if (!r.ok) throw new Error('offer not available');
       el.value = await r.text();
       el.dispatchEvent(new Event('input', {bubbles: true}));
       el.dispatchEvent(new Event('change', {bubbles: true}));
     }, offerUrl);
     ```
  3. Submit the form. Never read the field back or take a screenshot with the value visible.

`dev-secret remove NAME` deletes one: confirm the name with the user first.
