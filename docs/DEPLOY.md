# Deploying to PythonAnywhere

The web app has two parts:

- **Public demo** (`/`, `/plan`, `/simulate`): made-up example data, open to anyone.
  This is the link for a CV.
- **Private log** (`/log`): password-protected. Real mornings are stored in a
  SQLite file on the server, **outside the repository folder**.

> **Free accounts get one web app.** If another project already uses yours,
> either upgrade, use a separate free account, or host the demo elsewhere.

## 1. Get the code

Open a **Bash console** on PythonAnywhere:

```bash
git clone https://github.com/ma23apq/shelfpace.git
python3.11 -m venv ~/.virtualenvs/shelfpace
source ~/.virtualenvs/shelfpace/bin/activate
pip install -e ~/shelfpace
mkdir -p ~/shelfpace-data
```

## 2. Make the two secrets

Still in the console:

```bash
python -c "import secrets; print(secrets.token_hex(32))"   # secret key
python -m shelfpace hash-password                           # password hash
```

Use a password of at least 12 characters that you don't use anywhere else.
Copy both outputs. **Never commit them or paste them into an issue.**

## 3. Create the web app

**Web** tab → **Add a new web app** → **Manual configuration** → **Python 3.11**.

- **Virtualenv**: `/home/<username>/.virtualenvs/shelfpace`
- **Force HTTPS**: on

Open the **WSGI configuration file** link, delete everything in it, and paste:

```python
import os
import sys

os.environ["SHELFPACE_SECRET_KEY"] = "paste the secret key here"
os.environ["SHELFPACE_PASSWORD_HASH"] = "paste the password hash here"
os.environ["SHELFPACE_DB"] = "/home/<username>/shelfpace-data/shelfpace.db"
os.environ["SHELFPACE_HTTPS"] = "1"

sys.path.insert(0, "/home/<username>/shelfpace")
from wsgi import application  # noqa: E402,F401
```

Replace `<username>` with your PythonAnywhere username. This file lives only on
PythonAnywhere, not in the repository, so the secrets stay out of GitHub.

Click **Reload**. Open `https://<username>.pythonanywhere.com`.

## 4. Updating after a merge

```bash
cd ~/shelfpace && git pull
source ~/.virtualenvs/shelfpace/bin/activate && pip install -e .
```

Then **Reload** on the Web tab. Your log is in `~/shelfpace-data/`, so
`git pull` never touches it.

## 5. Backups

Use **Download CSV** on the Log page now and then, or download
`shelfpace-data/shelfpace.db` from the **Files** tab. Keep backups private.

## Security notes

- Only the owner can log in. There are no other accounts.
- Every form has a CSRF token; session cookies are HTTP-only, `SameSite=Lax`,
  and HTTPS-only when `SHELFPACE_HTTPS=1`.
- After 5 wrong passwords from one address, login is blocked for 15 minutes.
  The counter is kept in memory, so it resets when the app reloads.
- To change the password, make a new hash, paste it into the WSGI file and
  reload. To log out everywhere, change the secret key and reload.
