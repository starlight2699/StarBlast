# Deployment and Maintenance Workflow

This document outlines the standard operating procedures for managing the modernized, Python-based StarBlast software deployed on the shared Ubuntu server.

## 1. Directory Structure

The modernized application is deployed securely to the server under the primary user directory:
`/home/melvin/starblast_modern/`

- **`config/strings.json`**: The master dictionary of all extracted Asterisk voice prompts.
- **`tts/tts_updater.py`**: The OpenAI audio generation script.
- **`imap/imap_idle.py`**: The real-time email-to-task parsing daemon.
- **`agi/starblast_main.py`**: The core Asterisk Gateway Interface hook.
- **`venv/`**: A self-contained Python Virtual Environment containing isolated copies of the required third-party libraries (`openai`, `imapclient`, `pyst2`).

## 2. Pushing Updates to the Server

Whenever changes are made to the code locally on Windows, they should be securely transferred via SSH/SCP.

**Standard Update Command (PowerShell):**
```powershell
scp -i C:\Users\User\.ssh\fdroid_melvin_openssh -r C:\Users\User\StudioProjects\StarBlast\starblast_modern melvin@5.161.103.45:/home/melvin/
```
*Note: This command recursively overwrites the remote files with the local ones. Do not keep local environment variables or passwords directly in these python scripts before SCP transfer; use `.env` files locally that are ignored during transfer, or rely on system environmental variables on the server.*

### Post-Update Required Commands (CRITICAL)
Because Windows OpenSSH `scp -r` often overwrites Linux file permissions (setting them to `700`) and can introduce Windows line endings (`\r\n`), Asterisk will be locked out and crash with a "File does not exist" error unless you fix the permissions and line endings immediately after **every** upload.

Run these commands on the server via SSH after every `scp` transfer:

```bash
# 1. Fix folder and file permissions so the 'asterisk' user can traverse and execute
sudo chmod 755 /home/melvin
sudo chmod 755 /home/melvin/starblast_modern
sudo chmod 755 /home/melvin/starblast_modern/agi
sudo chmod 755 /home/melvin/starblast_modern/agi/starblast_main.py

# 2. Strip hidden Windows carriage returns from the AGI script
sudo dos2unix /home/melvin/starblast_modern/agi/starblast_main.py
```

## 3. Managing the Python Virtual Environment (venv)

Because the server runs other applications, **you must never run `pip install` globally** on this server. All Python tasks related to StarBlast must explicitly use the isolated `venv`.

**Installing a new package (e.g., `pyst2`):**
```bash
# Connect to the server
ssh -i C:\Users\User\.ssh\fdroid_melvin_openssh melvin@5.161.103.45

# Install the package DIRECTLY into the virtual environment using the venv pip binary:
/home/melvin/starblast_modern/venv/bin/pip install pyst2
```

**Executing a script manually (e.g., generating new TTS audio):**
```bash
# Always call the script using the python binary from inside the venv:
/home/melvin/starblast_modern/venv/bin/python3 /home/melvin/starblast_modern/tts/tts_updater.py
```

## 4. System Integration & Daemonization

For scripts that need to run continuously (like `imap_idle.py`), they should be wrapped in standard Ubuntu `systemd` services. This ensures they start automatically when the server reboots and restart themselves if they crash.

### Example Systemd Setup for IMAP IDLE
Create a file at `/etc/systemd/system/starblast-imap.service`:

```ini
[Unit]
Description=StarBlast IMAP IDLE Daemon
After=network.target

[Service]
Type=simple
User=melvin
WorkingDirectory=/home/melvin/starblast_modern
# Critical: Use the Python binary directly from the virtual environment
ExecStart=/home/melvin/starblast_modern/venv/bin/python3 /home/melvin/starblast_modern/imap/imap_idle.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**To activate the service:**
```bash
sudo systemctl daemon-reload
sudo systemctl enable starblast-imap.service
sudo systemctl start starblast-imap.service
```

## 5. Security and Credentials (The `.env` File)

Never hardcode email passwords or API keys directly into Python files. Instead, the modern architecture relies on the `python-dotenv` package to securely load credentials from a `.env` file at runtime.

Create a `.env` file at `/home/melvin/starblast_modern/.env` and ensure it is heavily restricted so only the `melvin` user can read it.

```text
# Example .env configuration
IMAP_HOST=imap.starlightnw.net
IMAP_USER=starblast@example.com
IMAP_PASS=your-real-imap-app-password
SMTP_HOST=smtp.starlightnw.net
SMTP_PORT=587
SMTP_USER=starblast@example.com
SMTP_PASS=your-real-smtp-app-password
```

Because `WorkingDirectory=/home/melvin/starblast_modern` is declared in the systemd service, the Python daemon will automatically find and load this `.env` file when it starts up. Ensure this file is explicitly ignored in your version control systems.

## 6. Troubleshooting and Logging

If the system isn't responding as expected, you can monitor the real-time logs of the Python scripts or the systemd daemons to identify the issue.

**To check the status of the background IMAP listener:**
```bash
sudo systemctl status starblast-imap.service
```

**To view the live, scrolling logs of the background IMAP listener:**
```bash
sudo journalctl -u starblast-imap.service -f
```

**To view the Asterisk AGI logs:**
```bash
sudo cat /var/log/asterisk/starblast_agi.log
```

**To test the IMAP listener manually (foreground):**
Stop the background service first, then run the script manually from the virtual environment:
```bash
sudo systemctl stop starblast-imap.service
/home/melvin/starblast_modern/venv/bin/python3 /home/melvin/starblast_modern/imap/imap_idle.py
```

## 7. Managing Voice Prompts (Text-to-Speech)

The system automatically generates its audio files using OpenAI's TTS service and converts them directly to Asterisk's native `.ul` (ulaw) format using `sox`.

### Updating the Audio Prompts
1. Open `config/strings.json` and add or modify the text strings.
2. Push the updated `strings.json` file to the server (using SCP as shown in Section 2).
3. Connect to the server via SSH.
4. Run the TTS updater script from the virtual environment:
```bash
sudo /home/melvin/starblast_modern/venv/bin/python3 /home/melvin/starblast_modern/tts/tts_updater.py
```
*Note: The script features Change Tracking. It maintains a state file (`tts_state.json`) in the audio output directory. When run, it compares the current text in `strings.json` with its previous run. It will automatically skip generating files that already exist and haven't changed, saving API costs and time. If you modify an existing string's text, it will detect the change and regenerate it automatically.*

## 8. Connecting AGI to Asterisk

The `starblast_main.py` AGI script must be executable, have proper line endings, and point directly to the virtual environment's Python interpreter.

**Script Shebang & Line Endings:**
Ensure the first line of `starblast_main.py` is exactly:
```python
#!/home/melvin/starblast_modern/venv/bin/python3
```
If developed on Windows, ensure it uses UNIX line endings to avoid "No such file or directory" errors:
```bash
sudo apt-get install dos2unix -y
dos2unix /home/melvin/starblast_modern/agi/starblast_main.py
```

**Permissions (Crucial):**
Asterisk runs as the `asterisk` user and needs permission to traverse directories and write to logs:
```bash
chmod 755 /home/melvin
chmod 755 /home/melvin/starblast_modern
chmod 755 /home/melvin/starblast_modern/agi
chmod 755 /home/melvin/starblast_modern/agi/starblast_main.py

sudo touch /var/log/asterisk/starblast_agi.log
sudo chown asterisk:asterisk /var/log/asterisk/starblast_agi.log
sudo chmod 664 /var/log/asterisk/starblast_agi.log
```

**Dialplan Configuration (`/etc/asterisk/extensions.conf`):**
In the Asterisk dialplan, call the AGI script directly. Do NOT pass the Python executable as an argument.
```ini
[StarblastEntry]
exten => _X.,1,Goto(s,1)

exten => s,1,Answer()
 same => n,AGI(/home/melvin/starblast_modern/agi/starblast_main.py)
 same => n,Hangup()
```

## 9. SIP Trunk Configuration (PJSIP)

The modern system uses an IP-authenticated trunk with Virtue VoIP via the `chan_pjsip` driver. The legacy `chan_sip` driver is disabled.

**Firewall (UFW):**
Asterisk requires SIP signaling and RTP audio ports open:
```bash
sudo ufw allow 5060/udp
sudo ufw allow 10000:20000/udp
```

**PJSIP Configuration (`/etc/asterisk/pjsip.conf`):**
```ini
[transport-udp]
type=transport
protocol=udp
bind=0.0.0.0

[virtue_voip_aor]
type=aor
contact=sip:sip01-nj.5060.cloud:5060
contact=sip:sip01-fl.5060.cloud:5060

[virtue_voip]
type=endpoint
transport=transport-udp
context=StarblastEntry
disallow=all
allow=ulaw
allow=alaw
aors=virtue_voip_aor
direct_media=no
from_domain=SipTrunk.starlight

[virtue_voip_identify]
type=identify
endpoint=virtue_voip
match=sip01-nj.5060.cloud
match=sip01-fl.5060.cloud
match=64.21.2.1
match=8.12.10.23
```

## 10. GitHub Collaboration Workflow

This project uses Git and GitHub for version control and collaboration. The repository is hosted at: `https://github.com/starlight2699/StarBlast`

### Cloning the Repository (For New Collaborators)
To get a local copy of the code, a collaborator can clone the repository:
```bash
git clone git@github.com:starlight2699/StarBlast.git
```

### Pulling Updates
Before starting work, always ensure your local repository is up to date with the latest changes from other collaborators:
```bash
git pull origin main
```

### Making and Committing Changes
After modifying or adding files, you need to stage and commit your changes locally:
```bash
# Stage all changes
git add .

# (Optional) Check the status of your changed files
git status

# Commit the changes with a descriptive message
git commit -m "Describe the changes you made here"
```

### Pushing Changes
Once your changes are committed locally, push them to the shared GitHub repository:
```bash
git push origin main
```
*Note: If someone else pushed changes to GitHub while you were working, your push might be rejected. In that case, run `git pull origin main` first to merge their changes with yours, resolve any conflicts if necessary, and then push again.*