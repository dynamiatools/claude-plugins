# dynamia-secrets

Development secrets that Claude can use but never sees: the password of a local test account, a sandbox API key. 1 skill, 1 guard hook, and the `dev-secret` tool.

```
/plugin install dynamia-secrets@dynamia-tools
```

Needs Python 3.11+. Handing a secret over from a phone also needs the `openssl` program (Git for Windows includes it).

## Hand over a secret

| Where you are | How |
|---|---|
| At the computer | `! python3 <plugin>/bin/dev-secret set NAME` asks for it without showing it |
| On your phone | Ask Claude for it. You get a private page, type the value, and paste the encrypted text it gives you in the chat |

The page encrypts the value in your browser (RSA-OAEP, 3072 bits) for a key that only your computer has. That key is deleted after one use or 30 minutes, so what stays in the chat history cannot be read later.

## Use it

- `dev-secret run --env VAR={NAME} -- command` puts it in the command's environment and hides it in the output.
- `dev-secret offer NAME --origin http://app.localhost:8080` gives it once to a page of a local site, to fill in a login.

`dev-secret list` shows names, never values.

## What it does not protect from

- Values are stored in clear text in `~/.config/dynamia-secrets/secrets.env`, readable only by your user. Programs you run can read them.
- The guard hook stops mistakes. It is not a sandbox: an agent that sets out to read a value can.
- For development only. Names with `PROD` or `LIVE` and well-known real tokens are refused, but the tool cannot tell in general.
