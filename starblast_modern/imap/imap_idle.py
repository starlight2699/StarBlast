import os
import email
import logging
import time
import smtplib
import subprocess
import re
from email.policy import default
from email.message import EmailMessage
from email.utils import parseaddr

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import database as db

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from imapclient import IMAPClient
except ImportError:
    print("Please install imapclient: pip install imapclient")
    exit(1)

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("IMAP-IDLE")

# IMAP & SMTP Configuration
IMAP_HOST = os.getenv('IMAP_HOST', 'imap.starlightnw.net')
IMAP_USER = os.getenv('IMAP_USER', 'starblast@example.com')
IMAP_PASS = os.getenv('IMAP_PASS', 'your-app-password')
IMAP_FOLDER = os.getenv('IMAP_FOLDER', 'INBOX')

SMTP_HOST = os.getenv('SMTP_HOST', IMAP_HOST.replace('imap', 'smtp'))
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
SMTP_USER = os.getenv('SMTP_USER', IMAP_USER)
SMTP_PASS = os.getenv('SMTP_PASS', IMAP_PASS)

def generate_dynamic_tts(text, filename_base):
    if not OpenAI:
        logger.warning("OpenAI not installed, skipping dynamic TTS generation.")
        return
    try:
        client = OpenAI()
        wav_path = f"/tmp/{filename_base}.wav"
        ul_path = f"/var/lib/asterisk/sounds/starblast/{filename_base}.ul"
        
        # Make sure directory exists
        os.makedirs(os.path.dirname(ul_path), exist_ok=True)
        
        response = client.audio.speech.create(
            model="tts-1",
            voice="onyx",
            input=text,
            response_format="wav"
        )
        response.stream_to_file(wav_path)
        subprocess.run(["sox", "-r", "48000", wav_path, "-r", "8000", "-c", "1", ul_path])
        if os.path.exists(wav_path):
            os.remove(wav_path)
    except Exception as e:
        logger.error(f"TTS generation failed: {e}")

# ---------------------------------------------------------
# EMAIL PARSING HELPERS
# ---------------------------------------------------------
def send_email_response(to_address, subject, body):
    try:
        msg = EmailMessage()
        msg.set_content(body)
        msg['Subject'] = subject
        msg['From'] = SMTP_USER
        msg['To'] = to_address

        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)
        server.quit()
        logger.info(f"Successfully sent response email to {to_address} with subject '{subject}'")
    except Exception as e:
        logger.error(f"Failed to send email response to {to_address}: {e}")

def parse_key_value(lines, keys):
    result = {}
    for line in lines:
        if ':' in line:
            k, v = line.split(':', 1)
            k = k.strip().lower()
            v = v.strip()
            for expected_key in keys:
                if expected_key in k:
                    result[expected_key] = v
    return result

def parse_phone(phone_str):
    digits = re.sub(r'\D', '', phone_str)
    if digits.startswith('1') and len(digits) > 10:
        digits = digits[1:]
    phone = digits[:10]
    ext = digits[10:]
    return phone, ext

# ---------------------------------------------------------
# CORE LOGIC HANDLERS
# ---------------------------------------------------------
def handle_add_account(sender, lines):
    logger.info("Handling Add Account command")
    data = parse_key_value(lines, ["account #", "name", "manager phone", "contact phone", "address", "pin"])
    
    acct = re.sub(r'\D', '', data.get('account #', ''))
    name = data.get('name', '')
    mgr_phone_raw = data.get('manager phone', '')
    contact_phone_raw = data.get('contact phone', '')
    address = data.get('address', '')
    pin = re.sub(r'\D', '', data.get('pin', ''))

    if not acct or not name or not mgr_phone_raw or not contact_phone_raw or not address or not pin:
        send_email_response(sender, "ERROR", "ERROR 101: INCOMPLETE DATA\nMissing required fields.")
        return

    mgr_phone, mgr_ext = parse_phone(mgr_phone_raw)
    contact_phone, contact_ext = parse_phone(contact_phone_raw)

    success = db.create_account(
        acct_num=acct,
        name=name,
        mgr_phone=mgr_phone,
        mgr_ext=mgr_ext,
        contact_phone=contact_phone,
        contact_ext=contact_ext,
        address=address,
        pin=pin
    )

    if not success:
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nAccount number {acct} already exists.")
        return

    response = f"Account: {acct}\nPIN: {pin}\n{name}\n{address}\nManager Phone: {mgr_phone} x{mgr_ext}\nContact Phone: {contact_phone} x{contact_ext}"
    send_email_response(sender, "SUCCESS", response)

def handle_delete_account(sender, lines):
    logger.info("Handling Delete Account command")
    data = parse_key_value(lines, ["account #", "name", "contact phone"])
    acct = re.sub(r'\D', '', data.get('account #', ''))
    name = data.get('name', '').lower()
    contact_phone_raw = data.get('contact phone', '')
    
    if not acct or not name or not contact_phone_raw:
        send_email_response(sender, "ERROR", "ERROR 101: INCOMPLETE DATA")
        return
        
    account = db.get_account(acct)
    if not account:
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nAccount # {acct} does not exist.")
        return
        
    db_name = account['name'] or ""
    db_contact = account['contact_phone'] or ""
    
    if re.sub(r'[^a-z0-9]', '', name) != re.sub(r'[^a-z0-9]', '', db_name.lower()):
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nName does not match name on file.")
        return
        
    contact_phone, _ = parse_phone(contact_phone_raw)
    if contact_phone != db_contact:
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nContact phone does not match.")
        return
        
    db.delete_account(acct)
    send_email_response(sender, "SUCCESS", f"Account # {acct} has been deleted!")

def handle_add_group(sender, lines):
    logger.info("Handling Add Group command")
    data = parse_key_value(lines, ["account #", "group #", "group name"])
    acct = re.sub(r'\D', '', data.get('account #', ''))
    group = re.sub(r'\D', '', data.get('group #', ''))
    group_name = data.get('group name', '')
    
    if not acct or not group or not group_name:
        send_email_response(sender, "ERROR", "ERROR 101: INCOMPLETE DATA")
        return
        
    if not db.get_account(acct):
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nAccount # {acct} does not exist.")
        return
        
    if not db.add_group(acct, group, group_name):
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nGroup # {group} already exists.")
        return
    
    generate_dynamic_tts(group_name, f"{acct}-group-{group}-name")
    
    members_added = []
    members_count = 0
    for line in lines:
        # Matches formats like: "01: John Doe 555-123-4567 x123"
        match = re.search(r'(\d+)\s*:\s*(.*?)\s+(\d{3}[-\s]?\d{3}[-\s]?\d{4}(?:\s*x\d+)?)', line, re.IGNORECASE)
        if match and not any(k in line.lower() for k in ["account #", "group #", "group name"]):
            entry_id = match.group(1).zfill(3)
            member_name = match.group(2).strip()
            phone, ext = parse_phone(match.group(3))
            
            db.add_group_member(acct, group, entry_id, phone, ext, member_name)
            generate_dynamic_tts(member_name, f"{acct}-group-{group}-entry-{entry_id}-name")
            
            members_count += 1
            members_added.append(f"Successfully added {entry_id}: {member_name} {phone} x{ext}")
            
    resp = f"Group # {group} has been added as follows:\nAccount #: {acct}\nGroup Name: {group_name}\n"
    resp += "\n".join(members_added)
    send_email_response(sender, "SUCCESS", resp)

def handle_edit_group(sender, lines):
    logger.info("Handling Edit Group command")
    data = parse_key_value(lines, ["account #", "group #", "group name"])
    acct = re.sub(r'\D', '', data.get('account #', ''))
    group = re.sub(r'\D', '', data.get('group #', ''))
    group_name = data.get('group name', '')
    
    if not acct or not group:
        send_email_response(sender, "ERROR", "ERROR 101: INCOMPLETE DATA")
        return
        
    if not db.get_account(acct):
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nAccount # {acct} does not exist.")
        return
        
    resp_lines = [f"Group # {group} has been edited as follows:", f"Account # {acct}"]
    if group_name:
        if db.update_group_name(acct, group, group_name):
            generate_dynamic_tts(group_name, f"{acct}-group-{group}-name")
            resp_lines.append(f"Group Name: {group_name}")
        else:
            send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nGroup # {group} does not exist.")
            return

    # Parse Add/Edi/Del/Mov logic for members exactly matching legacy parsing syntax
    # e.g., "add 01: John Doe 555-123-4567 x123"
    #       "del 02:"
    #       "mov 03: 05"
    members_processed = False
    for line in lines:
        match = re.search(r'^\s*(add|edi|del|mov)?\s*(\d+)\s*:\s*(.*)', line, re.IGNORECASE)
        if match:
            cmd = (match.group(1) or "add").lower()[:3]
            entry_id = match.group(2).zfill(3)
            rest = match.group(3).strip()
            
            if cmd == "add":
                match_phone = re.search(r'^(.*?)\s+(\d{3}[-\s]?\d{3}[-\s]?\d{4}(?:\s*x\d+)?)', rest, re.IGNORECASE)
                if match_phone:
                    m_name = match_phone.group(1).strip()
                    m_phone, m_ext = parse_phone(match_phone.group(2))
                    if db.add_group_member(acct, group, entry_id, m_phone, m_ext, m_name):
                        generate_dynamic_tts(m_name, f"{acct}-group-{group}-entry-{entry_id}-name")
                        resp_lines.append(f"   Successfully added {entry_id}: {m_name} {m_phone}" + (f" x{m_ext}" if m_ext else ""))
                    else:
                        resp_lines.append(f">>>ERROR: ALREADY EXISTS   \"{line}\"")
                else:
                    resp_lines.append(f">>>ERROR: INVALID LINE   \"{line}\"")
            
            elif cmd == "edi":
                match_phone = re.search(r'^(.*?)\s+(\d{3}[-\s]?\d{3}[-\s]?\d{4}(?:\s*x\d+)?)', rest, re.IGNORECASE)
                m_name = ""
                m_phone = ""
                m_ext = ""
                if match_phone:
                    m_name = match_phone.group(1).strip()
                    m_phone, m_ext = parse_phone(match_phone.group(2))
                else:
                    m_name = rest
                    
                if db.update_group_member(acct, group, entry_id, m_phone, m_ext, m_name):
                    if m_name:
                        generate_dynamic_tts(m_name, f"{acct}-group-{group}-entry-{entry_id}-name")
                    resp_lines.append(f"   Successfully edited {entry_id}: {m_name} {m_phone}" + (f" x{m_ext}" if m_ext else ""))
                else:
                    resp_lines.append(f">>>ERROR: MEMBER NOT FOUND   \"{line}\"")
                    
            elif cmd == "del":
                if db.delete_group_member(acct, group, entry_id):
                    # In a full migration we would delete the .ul file here too
                    resp_lines.append(f"   Deleted member ID {entry_id}!")
                else:
                    resp_lines.append(f">>>ERROR: MEMBER NOT FOUND   \"{line}\"")
                    
            elif cmd == "mov":
                new_id = re.sub(r'\D', '', rest).zfill(3)
                if db.move_group_member(acct, group, entry_id, new_id):
                    # Also move the TTS audio file in the system 
                    old_path = f"/var/lib/asterisk/sounds/starblast/{acct}-group-{group}-entry-{entry_id}-name.ul"
                    new_path = f"/var/lib/asterisk/sounds/starblast/{acct}-group-{group}-entry-{new_id}-name.ul"
                    if os.path.exists(old_path):
                        os.rename(old_path, new_path)
                    resp_lines.append(f"   Member ID {entry_id} moved to {new_id}")
                else:
                    resp_lines.append(f">>>ERROR: MEMBER ID {new_id} ALREADY EXISTS   \"{line}\"")
                    
            members_processed = True

    if not group_name and not members_processed:
        # Replicating the legacy fallback when no actual data is provided
        resp = f"Account # {acct}, Group # {group}:\n\nNo further data supplied, no changes were made."
        send_email_response(sender, "HMMM...", resp)
        return

    send_email_response(sender, "SUCCESS", "\n".join(resp_lines))

def handle_add_credits(sender, lines):
    logger.info("Handling Add Credits command")
    data = parse_key_value(lines, ["account #"])
    acct = re.sub(r'\D', '', data.get('account #', ''))
    
    credits_to_add = 0
    for line in lines:
        if "add" in line and "credit" in line:
            match = re.search(r'add\s+(\d+)\s+credit', line)
            if match:
                credits_to_add = int(match.group(1))
                break
                
    if not acct or credits_to_add == 0:
        send_email_response(sender, "ERROR", "ERROR 101: INCOMPLETE DATA")
        return
        
    account = db.get_account(acct)
    if not account:
        send_email_response(sender, "ERROR", f"ERROR 102: INVALID DATA\nAccount # {acct} does not exist.")
        return
        
    db.add_credits(acct, credits_to_add)
    
    account = db.get_account(acct) # refresh
    total = account['calls_avail']
    name = account['name'] or ""
    address = account['address'] or ""
    
    resp = f"Successfully added {credits_to_add} credits to account # {acct}:\n\n{name}\n{address}\n\nThis account now has {total} credits total."
    send_email_response(sender, "SUCCESS", resp)

def handle_show_accounts(sender, lines, force_show_all=False):
    logger.info("Handling Show Accounts command")
    # First, let's determine if this is a "Show All" request
    is_show_all = force_show_all
    acct = ""
    
    if not is_show_all:
        # Check if any line simply says "account #: all" or similar
        for line in lines:
            if "account" in line and "all" in line:
                is_show_all = True
                break
            
    # If not explicitly "all", try to parse a specific account number
    if not is_show_all:
        data = parse_key_value(lines, ["account #"])
        acct = data.get('account #', '').strip()
        if acct.lower() == "all":
            is_show_all = True
            
    if is_show_all:
        accounts_data = db.get_all_accounts()
        accounts = set()
        for row in accounts_data:
            accounts.add(f"{row['acct_num']} .. {row['name']}")
        
        resp = "Showing account #: all\n\n" + "\n".join(sorted(accounts))
        send_email_response(sender, "SUCCESS", resp)
    else:
        acct = re.sub(r'\D', '', acct)
        account = db.get_account(acct) if acct else None
        if not account:
            send_email_response(sender, "ERROR", f"Account # {acct} does not exist.")
            return
            
        name = account['name']
        address = account['address']
        pin = account['pin']
        avail = account['calls_avail']
        groups_count = db.get_group_count(acct)
        
        # Format Manager Phone
        mgr_phone = account['mgr_phone'] or ""
        mgr_ext = account['mgr_ext'] or ""
        mgr_phone_fmt = f"{mgr_phone[:3]}-{mgr_phone[3:6]}-{mgr_phone[6:]}" if len(mgr_phone) == 10 else mgr_phone
        if mgr_ext:
            mgr_phone_fmt += f" x{mgr_ext}"
            
        # Format Contact Phone
        contact_phone = account['contact_phone'] or ""
        contact_ext = account['contact_ext'] or ""
        contact_phone_fmt = f"{contact_phone[:3]}-{contact_phone[3:6]}-{contact_phone[6:]}" if len(contact_phone) == 10 else contact_phone
        if contact_ext:
            contact_phone_fmt += f" x{contact_ext}"
        
        # Build the exact legacy response format
        resp = f"Showing account #: {acct} (PIN: {pin})\n\n"
        resp += f"Name: {name}\n"
        resp += f"Address: {address}\n\n"
        resp += f"Manager Phone: {mgr_phone_fmt}\n"
        resp += f"Contact Phone: {contact_phone_fmt}\n\n"
        resp += f"{avail} prepaid call credits available.\n"
        resp += f"{groups_count} group lists on account.\n\n"
        
        groups = db.get_groups(acct)
        for group in groups:
            g_num = group['group_num']
            g_name = group['group_name']
            members = db.get_group_members(acct, g_num)
            m_count = len(members)
            
            # Replicate the legacy "s:", ":", "s." logic
            s = "s:" if m_count > 1 else ":" if m_count == 1 else "s."
            resp += f"Group list {g_num} {g_name} has {m_count} member{s}\n"
            
            for member in members:
                entry_id = member['entry_id']
                m_name = member['member_name']
                
                # Format entry ID with periods (approximating legacy length formats)
                entry_fmt = entry_id.ljust(10, '.')
                
                # Format member phone
                m_phone = member['phone'] or ""
                m_ext = member['ext'] or ""
                m_phone_fmt = f"{m_phone[:3]}-{m_phone[3:6]}-{m_phone[6:]}" if len(m_phone) == 10 else m_phone
                if m_ext:
                    m_phone_fmt += f" x{m_ext}"
                    
                resp += f"{entry_fmt} {m_phone_fmt} {m_name}\n"
            
            resp += "\n"
            
        send_email_response(sender, "SUCCESS", resp.strip())

# ---------------------------------------------------------
# MAIN LISTENER LOOP
# ---------------------------------------------------------
def process_email(msg):
    subject = msg.get('subject', '')
    sender_raw = msg.get('from', '')
    sender_name, sender_email = parseaddr(sender_raw)
    
    logger.info(f"Processing new email from: {sender_raw} with subject: {subject}")

    # LEGACY SECURITY REQUIREMENT:
    # Validate sender is either @starlightunlimited.net OR explicitly jayden@starlightunlimited.net
    # If not, forward the entire email text to support/Jayden
    sender_domain = sender_email.split('@')[-1].lower() if '@' in sender_email else ''
    AUTHORIZED_DOMAINS = ['starlightunlimited.net']
    AUTHORIZED_EMAILS = ['jayden@starlightunlimited.net', 'admin@example.com']
    
    body = ""
    if msg.is_multipart():
        for part in msg.iter_parts():
            if part.get_content_type() == 'text/plain':
                body = part.get_content()
                break
    else:
        body = msg.get_content()
        
    if sender_domain not in AUTHORIZED_DOMAINS and sender_email.lower() not in AUTHORIZED_EMAILS:
        logger.warning(f"Unauthorized email blocked from {sender_email}")
        forward_to = os.getenv('UNAUTH_EMAIL', 'jayden@starlightunlimited.net')
        # Replicating the legacy logic that forwards unauthorized emails silently
        send_email_response(forward_to, "Unauthorized", f"Unauthorized email received from: {sender_raw}\n\nSubject: {subject}\n\nBody:\n{body}")
        return

    # In the legacy script, if a PIN string "078469-star" exists in the subject, 
    # it gets wiped entirely along with everything preceding it.
    if "078469-star" in subject.lower():
        subject = re.sub(r'^.*078469-star', '', subject, flags=re.IGNORECASE).strip()

    lines = [line.strip().lower() for line in body.splitlines() if line.strip()]
    
    try:
        if "add account" in subject.lower() or "addaccount" in subject.lower():
            handle_add_account(sender_email, lines)
        elif "delete account" in subject.lower() or "deleteaccount" in subject.lower():
            handle_delete_account(sender_email, lines)
        elif "add group" in subject.lower() or "addgroup" in subject.lower():
            handle_add_group(sender_email, lines)
        elif "edit group" in subject.lower() or "editgroup" in subject.lower():
            handle_edit_group(sender_email, lines)
        elif "add credits" in subject.lower() or "addcredits" in subject.lower():
            handle_add_credits(sender_email, lines)
        elif "show accounts" in subject.lower() or "showaccounts" in subject.lower():
            # Legacy mapping: showaccounts always routes to 'all' logic bypassing body requirements
            handle_show_accounts(sender_email, lines, force_show_all=True)
        elif "show account" in subject.lower() or "showaccount" in subject.lower():
            # Legacy mapping: showaccount strictly reads the body for an account number
            handle_show_accounts(sender_email, lines, force_show_all=False)
        else:
            logger.warning(f"Unrecognized command in subject: {subject}")
            send_email_response(sender_email, "ERROR", f"ERROR 100: COMMAND NOT FOUND: {subject}")
    except Exception as e:
        logger.error(f"Error processing command {subject}: {e}")
        send_email_response(sender_email, "ERROR", f"An internal system error occurred while processing your request:\n{e}")

def main():
    while True:
        try:
            logger.info(f"Connecting to IMAP server {IMAP_HOST}...")
            with IMAPClient(IMAP_HOST) as server:
                server.login(IMAP_USER, IMAP_PASS)
                server.select_folder(IMAP_FOLDER)
                logger.info(f"Logged in and selected folder {IMAP_FOLDER}")

                while True:
                    messages = server.search('UNSEEN')
                    for uid, message_data in server.fetch(messages, 'RFC822').items():
                        msg = email.message_from_bytes(message_data[b'RFC822'], policy=default)
                        process_email(msg)
                        
                        server.set_flags(uid, [b'\\Seen', b'\\Deleted'])
                        logger.info(f"Processed and deleted message UID {uid}")

                    server.expunge()

                    logger.info("Entering IMAP IDLE mode...")
                    server.idle()
                    
                    responses = server.idle_check(timeout=1740)
                    
                    server.idle_done()
                    logger.info(f"IDLE check finished. Events: {responses}")
                    
        except Exception as e:
            logger.error(f"IMAP connection error: {e}")
            logger.info("Reconnecting in 10 seconds...")
            time.sleep(10)

if __name__ == "__main__":
    main()