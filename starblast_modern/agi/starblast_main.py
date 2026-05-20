#!/home/melvin/starblast_modern/venv/bin/python3
import sys
import logging
import os
from asterisk.agi import AGI

# Add parent directory to sys.path to import database
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import database

logging.basicConfig(filename='/var/log/asterisk/starblast_agi.log', level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("StarBlastAGI")

def handle_main_menu(agi):
    """
    Replaces the [StarMainMenu] dialplan context.
    """
    agi.verbose("Entering Main Menu")
    
    account_id = agi.get_variable("Acct")
    account = database.get_account(account_id)
    if not account:
        return
    
    while True:
        # Check credits and low balance
        calls_avail = account['calls_avail']
        low_alert = account['low_alert']
        if calls_avail < low_alert:
            # Inform user of low balance
            agi.stream_file("starblast/calls-avail")
            # Logic to handle payment goes here (omitted for now to focus on main loop)
            pass

        # Play main menu prompt
        digit = agi.stream_file("starblast/welcome-main-menu", escape_digits="12345680#*")
        
        if not digit:
            digit = agi.wait_for_digit(5000)
            
        if digit == '1':
            agi.verbose("User selected Send New Broadcast")
            handle_send_new(agi)
        elif digit == '2':
            agi.verbose("User selected Group Menu")
            handle_groups_menu(agi)
        elif digit == '3':
            agi.verbose("User selected Settings")
            handle_settings(agi)
        elif digit == '4':
            agi.verbose("User selected Calls Remaining")
            # Play calls remaining
            agi.stream_file(f"digits/{calls_avail}")
            agi.stream_file("starblast/calls-avail")
        elif digit == '6':
            agi.verbose("User selected Log Out")
            # Re-authenticate
            return
        elif digit == '0':
            agi.verbose("User selected Operator")
            # Dial operator logic
            return
        elif digit == '#':
            # Skip/next prompt logic
            pass
        else:
            if digit:
                agi.stream_file("starblast/invalid-entry-try-now")

def handle_send_new(agi):
    """
    Replaces the [StarSendNew] dialplan context.
    """
    agi.verbose("Entering Send New Menu")
    account_id = agi.get_variable("Acct")
    account = database.get_account(account_id)

    if account['calls_avail'] < 1:
        agi.stream_file("starblast/account-empty-refill")
        return

    groups_to_send = []
    total_outbound = 0

    while True:
        group_num = agi.get_data("starblast/enter-group-number", timeout=3000, max_digits=10)
        if not group_num:
            break
        
        if len(group_num) == 10:
            # 10 digit number handling (ad-hoc)
            ext = agi.get_data("starblast/enter-extension-number", timeout=3000, max_digits=5)
            groups_to_send.append({'type': 'adhoc', 'phone': group_num, 'ext': ext})
            total_outbound += 1
            break
        else:
            # Look up group
            members = database.get_group_members(account_id, group_num)
            if not members:
                agi.stream_file("starblast/group-not-exist")
                continue
            
            group_outbound = len(members)
            if group_outbound == 0:
                agi.stream_file("starblast/group-is-empty")
                continue
            
            if total_outbound + group_outbound > account['calls_avail']:
                agi.stream_file("starblast/group-number")
                agi.stream_file(f"digits/{group_num}")
                agi.stream_file("starblast/exceeds-avail")
                continue

            groups_to_send.append({'type': 'group', 'group_num': group_num, 'members': members})
            total_outbound += group_outbound
            agi.stream_file("starblast/group-number")
            agi.stream_file(f"digits/{group_num}")
            break # in real logic we might loop for more groups

    if not groups_to_send:
        return

    # Proceed to record message
    handle_record_message(agi, account_id, groups_to_send, total_outbound)

def handle_record_message(agi, account_id, groups_to_send, total_outbound):
    """
    Replaces the [StarRecordMessage] dialplan context.
    """
    agi.verbose("Entering Record Message Menu")
    msg_file = f"/starblast/msg-{account_id}-{agi.env.get('agi_uniqueid', 'unique')}"
    
    while True:
        agi.stream_file("starblast/record-message", escape_digits="*#")
        # Record file
        agi.record_file(msg_file, format="ul", escape_digits="#", timeout=-1, offset=0, beep=True, silence=3)
        
        agi.stream_file("starblast/message-recorded")
        
        # Delivery options
        digit = agi.get_data("starblast/delivery-options", timeout=3000, max_digits=1)
        if digit == '1':
            # Review
            agi.stream_file("starblast/review")
            agi.stream_file(msg_file)
        elif digit == '2':
            # Append - in python we'd just record again and append with sox, handle later
            pass
        elif digit == '3':
            # Rerecord
            try:
                os.remove(f"{msg_file}.ul")
            except:
                pass
            continue
        elif digit == '4':
            # Add another group
            break
        elif digit == '#':
            # Send message
            handle_message_dialout(agi, account_id, groups_to_send, total_outbound, msg_file)
            break
        elif digit == '*':
            # Delete and cancel
            try:
                os.remove(f"{msg_file}.ul")
            except:
                pass
            agi.stream_file("starblast/message-deleted")
            break

def handle_message_dialout(agi, account_id, groups_to_send, total_outbound, msg_file):
    """
    Replaces the [StarMessageDialout] dialplan context.
    """
    agi.verbose("Entering Message Dialout")
    # Decrement available credits
    # In a real app we'd dispatch tasks to Celery or Asterisk Call files
    database.add_credits(account_id, -total_outbound)
    
    # Just mock saying it's sent
    agi.stream_file("starblast/msg-being-sent")

def handle_groups_menu(agi):
    """
    Replaces the [StarGroupsMenu] dialplan context.
    """
    agi.verbose("Entering Groups Menu")
    account_id = agi.get_variable("Acct")
    
    while True:
        groups_count = database.get_group_count(account_id)
        if groups_count == 0:
            status = "nogroups"
        elif groups_count == 1:
            status = "group"
        else:
            status = "groups"
            
        digit = agi.get_data(f"starblast/{status}-menu", timeout=3000, max_digits=1)
        
        if digit == '1':
            handle_add_group(agi, account_id)
        elif digit == '2':
            if status == "nogroups":
                agi.stream_file("starblast/invalid-entry-try-now")
                continue
            handle_edit_group(agi, account_id)
        elif digit == '3':
            if status == "nogroups":
                agi.stream_file("starblast/invalid-entry-try-now")
                continue
            handle_delete_group(agi, account_id)
        elif digit == '*':
            break
        else:
            if digit:
                agi.stream_file("starblast/invalid-entry-try-now")

def handle_list_groups(agi, account_id):
    """
    Replaces the [StarListGroups] dialplan context.
    """
    groups = database.get_groups(account_id)
    groups_count = len(groups)
    
    if groups_count == 0:
        return
        
    agi.stream_file("starblast/you-have")
    agi.stream_file(f"digits/{groups_count}")
    if groups_count == 1:
        agi.stream_file("starblast/group")
    else:
        agi.stream_file("starblast/groups")
        
    digit = agi.get_data("starblast/now-read-through-them-select-1-skip-#", timeout=3000, max_digits=1)
    if digit == '*':
        return
        
    for group in groups:
        group_num = group['group_num']
        
        agi.appexec("SayNumber", group_num)
        name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-name"
        if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
            agi.stream_file(f"starblast/{account_id}-group-{group_num}-name")
            
        digit = agi.get_data("starblast/select-group-1-skip-#", timeout=1000, max_digits=1)
        if digit == '1':
            return group_num
        elif digit == '*':
            return None
            
    agi.stream_file("starblast/end-of-groups")
    return None

def handle_add_group(agi, account_id):
    """
    Replaces the [StarAddGroup] dialplan context.
    """
    group_num = agi.get_data("starblast/enter-group-or-#-avail", timeout=3000, max_digits=3)
    if not group_num:
        return
        
    if group_num == '#':
        # Find available group number logic
        groups = database.get_groups(account_id)
        existing_nums = [g['group_num'] for g in groups]
        for i in range(1, 1000):
            if str(i) not in existing_nums:
                group_num = str(i)
                break
        if group_num == '#':
            agi.stream_file("starblast/no-group-avail")
            return
            
    # Check if group already exists
    groups = database.get_groups(account_id)
    if str(group_num) in [g['group_num'] for g in groups]:
        agi.stream_file("starblast/group-already-exists")
        return
        
    agi.stream_file(f"digits/{group_num}")
    
    # Record group name
    name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-name"
    agi.stream_file("starblast/record-new-group-name")
    agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
    
    database.add_group(account_id, group_num, "Recorded Group")
    agi.stream_file("starblast/group-created")
    handle_edit_group_direct(agi, account_id, group_num)

def handle_edit_group(agi, account_id):
    """
    Replaces the [StarEditGroup] dialplan context.
    """
    group_num = agi.get_data("starblast/enter-group-to-edit-or-#-list", timeout=3000, max_digits=3)
    if not group_num:
        return
        
    if group_num == '#':
        group_num = handle_list_groups(agi, account_id)
        if not group_num:
            return
        
    handle_edit_group_direct(agi, account_id, group_num)

def handle_edit_group_direct(agi, account_id, group_num):
    groups = database.get_groups(account_id)
    if str(group_num) not in [g['group_num'] for g in groups]:
        agi.stream_file("starblast/group-not-exist")
        return
        
    # Edit group logic
    while True:
        members = database.get_group_members(account_id, group_num)
        entries_count = len(members)
        
        agi.stream_file("starblast/group-number")
        agi.stream_file(f"digits/{group_num}")
        agi.stream_file(f"starblast/{account_id}-group-{group_num}-name")
        agi.stream_file("starblast/has")
        agi.stream_file(f"digits/{entries_count}")
        if entries_count == 1:
            agi.stream_file("starblast/entry")
        else:
            agi.stream_file("starblast/entries")
            
        digit = agi.get_data("starblast/edit-group-menu", timeout=3000, max_digits=1)
        if digit == '1':
            handle_add_entry(agi, account_id, group_num)
        elif digit == '2':
            handle_edit_entry(agi, account_id, group_num)
        elif digit == '3':
            handle_delete_entry(agi, account_id, group_num)
        elif digit == '4':
            handle_list_entries(agi, account_id, group_num)
        elif digit == '5':
            handle_fax_list(agi, account_id, group_num)
        elif digit == '6':
            # Edit Group Name
            name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-name"
            agi.stream_file("starblast/record-new-group-name")
            agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
            agi.stream_file("starblast/new-recording-saved")
        elif digit == '*':
            break
            
def handle_add_entry(agi, account_id, group_num):
    """
    Replaces the [StarAddEntry] dialplan context.
    """
    entry_id = agi.get_data("starblast/enter-new-entry-number", timeout=3000, max_digits=3)
    
    if not entry_id or entry_id == '#':
        # Find next available
        members = database.get_group_members(account_id, group_num)
        existing_ids = [m['entry_id'] for m in members]
        for i in range(1, 1000):
            if str(i) not in existing_ids:
                entry_id = str(i)
                break
        if not entry_id or entry_id == '#':
            agi.stream_file("starblast/no-entries-avail")
            return
            
    if database.get_group_member(account_id, group_num, entry_id):
        agi.stream_file("starblast/entry-already-exists")
        return
        
    agi.stream_file("starblast/entry-number")
    agi.stream_file(f"digits/{entry_id}")
    
    # Record entry name
    name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{entry_id}-name"
    agi.stream_file("starblast/record-new-entry-name")
    agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
    
    # Get phone
    phone = agi.get_data("starblast/enter-new-phone-number", timeout=3000, max_digits=10)
    if len(phone) < 10:
        agi.stream_file("starblast/invalid-phone-#")
        return
    agi.stream_file("starblast/new-phone-number-saved")
        
    # Get extension
    ext = agi.get_data("starblast/enter-new-extension-number", timeout=3000, max_digits=5)
    if ext:
        agi.stream_file("starblast/new-extension-number-saved")
    
    database.add_group_member(account_id, group_num, entry_id, phone, ext, "Recorded Entry")
    agi.stream_file("starblast/entry-saved")

def handle_edit_entry(agi, account_id, group_num):
    """
    Replaces the [StarEditEntry] and parts of [StarEntryWorksheet]
    """
    members = database.get_group_members(account_id, group_num)
    if not members:
        agi.stream_file("starblast/no-entries")
        return
        
    entry_id = agi.get_data("starblast/enter-entry-number-to-edit-or-#-list", timeout=3000, max_digits=3)
    if not entry_id:
        return
        
    if entry_id == '#':
        handle_list_entries(agi, account_id, group_num)
        return
        
    member = database.get_group_member(account_id, group_num, entry_id)
    if not member:
        agi.stream_file("starblast/entry-not-exist")
        return
        
    while True:
        agi.stream_file("starblast/entry-number")
        agi.stream_file(f"digits/{entry_id}")
        
        name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{entry_id}-name"
        if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
            agi.stream_file(f"starblast/{account_id}-group-{group_num}-entry-{entry_id}-name")
            
        agi.stream_file("starblast/phone-number")
        agi.appexec("SayAlpha", member['phone'])
        
        if member['ext']:
            agi.stream_file("starblast/extension")
            agi.appexec("SayAlpha", member['ext'])
            
        digit = agi.get_data("starblast/edit-entry-menu", timeout=3000, max_digits=1)
        
        if digit == '1':
            # Change ID
            new_id = agi.get_data("starblast/enter-new-entry-number", timeout=3000, max_digits=3)
            if new_id and not database.get_group_member(account_id, group_num, new_id):
                database.move_group_member(account_id, group_num, entry_id, new_id)
                # move audio file
                new_name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{new_id}-name"
                try:
                    if os.path.exists(f"{name_file}.ulaw"):
                        os.rename(f"{name_file}.ulaw", f"{new_name_file}.ulaw")
                    elif os.path.exists(f"{name_file}.ul"):
                        os.rename(f"{name_file}.ul", f"{new_name_file}.ul")
                except:
                    pass
                entry_id = new_id
                member = database.get_group_member(account_id, group_num, entry_id)
                agi.stream_file("starblast/entry-number-changed")
            else:
                agi.stream_file("starblast/entry-already-exists")
        elif digit == '2':
            # Re-record name
            agi.stream_file("starblast/record-new-entry-name")
            agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
            agi.stream_file("starblast/new-recording-saved")
        elif digit == '3':
            # Change phone
            new_phone = agi.get_data("starblast/enter-new-phone-number", timeout=3000, max_digits=10)
            if new_phone == '*':
                continue
            if len(new_phone) == 10:
                database.update_group_member(account_id, group_num, entry_id, new_phone, None, None)
                member = database.get_group_member(account_id, group_num, entry_id)
                agi.stream_file("starblast/new-phone-number-saved")
            else:
                agi.stream_file("starblast/invalid-phone-#")
        elif digit == '4':
            # Change extension
            new_ext = agi.get_data("starblast/enter-new-extension-number", timeout=3000, max_digits=5)
            if new_ext == '*':
                continue
            database.update_group_member(account_id, group_num, entry_id, None, new_ext, None)
            member = database.get_group_member(account_id, group_num, entry_id)
            agi.stream_file("starblast/new-extension-number-saved")
        elif digit == '*':
            break

def handle_delete_entry(agi, account_id, group_num):
    """
    Replaces the [StarDeleteEntry] dialplan context.
    """
    members = database.get_group_members(account_id, group_num)
    if not members:
        agi.stream_file("starblast/no-entries")
        return
        
    entry_id = agi.get_data("starblast/enter-entry-number-to-delete-or-#-list", timeout=3000, max_digits=3)
    if not entry_id:
        return
        
    if entry_id == '#':
        handle_list_entries(agi, account_id, group_num)
        return
        
    if not database.get_group_member(account_id, group_num, entry_id):
        agi.stream_file("starblast/entry-not-exist")
        return
        
    agi.stream_file("starblast/entry-number")
    agi.stream_file(f"digits/{entry_id}")
    
    name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{entry_id}-name"
    if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
        agi.stream_file(f"starblast/{account_id}-group-{group_num}-entry-{entry_id}-name")
        
    digit = agi.get_data("starblast/confirm-delete-entry-1", timeout=3000, max_digits=1)
    if digit == '1':
        database.delete_group_member(account_id, group_num, entry_id)
        try:
            if os.path.exists(f"{name_file}.ulaw"):
                os.remove(f"{name_file}.ulaw")
            elif os.path.exists(f"{name_file}.ul"):
                os.remove(f"{name_file}.ul")
        except:
            pass
        agi.stream_file("starblast/entry-deleted")
    else:
        agi.stream_file("starblast/entry-not-deleted")

def handle_list_entries(agi, account_id, group_num):
    """
    Replaces the [StarListEntries] dialplan context.
    """
    members = database.get_group_members(account_id, group_num)
    if not members:
        agi.stream_file("starblast/no-entries")
        return
        
    entries_count = len(members)
    agi.stream_file("starblast/this-group-has")
    agi.stream_file(f"digits/{entries_count}")
    if entries_count == 1:
        agi.stream_file("starblast/entry")
    else:
        agi.stream_file("starblast/entries")
        
    digit = agi.get_data("starblast/now-read-through-them-select-1-skip-#", timeout=1000, max_digits=1)
    if digit == '*':
        return
        
    for member in members:
        entry_id = member['entry_id']
        agi.stream_file("starblast/entry-number")
        agi.stream_file(f"digits/{entry_id}")
        
        name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{entry_id}-name"
        if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
            agi.stream_file(f"starblast/{account_id}-group-{group_num}-entry-{entry_id}-name")
            
        agi.stream_file("starblast/phone-number")
        agi.appexec("SayAlpha", member['phone'])
        
        if member['ext']:
            agi.stream_file("starblast/extension")
            agi.appexec("SayAlpha", member['ext'])
            
        digit = agi.get_data("starblast/select-entry-1-skip-#", timeout=1000, max_digits=1)
        if digit == '1':
            handle_edit_entry_direct(agi, account_id, group_num, entry_id)
            # Continues to the next entry after editing is done
        elif digit == '*':
            return
            
    agi.stream_file("starblast/end-of-entries")

def handle_fax_list(agi, account_id, group_num):
    """
    Replaces the [StarFaxList] dialplan context.
    """
    fax_num = agi.get_data("starblast/enter-fax-#", timeout=3000, max_digits=10)
    if not fax_num or len(fax_num) < 10:
        agi.stream_file("starblast/invalid-phone-#")
        return
        
    agi.appexec("SayAlpha", fax_num)
    digit = agi.get_data("starblast/fax-ok-1-reenter-2", timeout=3000, max_digits=1)
    
    if digit == '1':
        agi.stream_file("starblast/fax-being-sent")
        agi.verbose(f"Would send fax of account {account_id} group {group_num} to {fax_num}")
        # Note: Actual fax generation using efix/tiffcp and SendFax is omitted 
        # as it requires system-level tools and configuration.

def handle_edit_entry_direct(agi, account_id, group_num, entry_id):
    """
    Helper function to bypass prompting for entry_id when jumping from List Entries
    """
    member = database.get_group_member(account_id, group_num, entry_id)
    if not member:
        return
        
    while True:
        agi.stream_file("starblast/entry-number")
        agi.stream_file(f"digits/{entry_id}")
        
        name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{entry_id}-name"
        if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
            agi.stream_file(f"starblast/{account_id}-group-{group_num}-entry-{entry_id}-name")
            
        agi.stream_file("starblast/phone-number")
        agi.appexec("SayAlpha", member['phone'])
        
        if member['ext']:
            agi.stream_file("starblast/extension")
            agi.appexec("SayAlpha", member['ext'])
            
        digit = agi.get_data("starblast/edit-entry-menu", timeout=3000, max_digits=1)
        
        if digit == '1':
            new_id = agi.get_data("starblast/enter-new-entry-number", timeout=3000, max_digits=3)
            if new_id and not database.get_group_member(account_id, group_num, new_id):
                database.move_group_member(account_id, group_num, entry_id, new_id)
                new_name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-entry-{new_id}-name"
                try:
                    if os.path.exists(f"{name_file}.ulaw"):
                        os.rename(f"{name_file}.ulaw", f"{new_name_file}.ulaw")
                    elif os.path.exists(f"{name_file}.ul"):
                        os.rename(f"{name_file}.ul", f"{new_name_file}.ul")
                except:
                    pass
                entry_id = new_id
                member = database.get_group_member(account_id, group_num, entry_id)
                agi.stream_file("starblast/entry-number-changed")
            else:
                agi.stream_file("starblast/entry-already-exists")
        elif digit == '2':
            agi.stream_file("starblast/record-new-entry-name")
            agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
            agi.stream_file("starblast/new-recording-saved")
        elif digit == '3':
            new_phone = agi.get_data("starblast/enter-new-phone-number", timeout=3000, max_digits=10)
            if new_phone == '*':
                continue
            if len(new_phone) == 10:
                database.update_group_member(account_id, group_num, entry_id, new_phone, None, None)
                member = database.get_group_member(account_id, group_num, entry_id)
                agi.stream_file("starblast/new-phone-number-saved")
            else:
                agi.stream_file("starblast/invalid-phone-#")
        elif digit == '4':
            new_ext = agi.get_data("starblast/enter-new-extension-number", timeout=3000, max_digits=5)
            if new_ext == '*':
                continue
            database.update_group_member(account_id, group_num, entry_id, None, new_ext, None)
            member = database.get_group_member(account_id, group_num, entry_id)
            agi.stream_file("starblast/new-extension-number-saved")
        elif digit == '*':
            break

def handle_delete_group(agi, account_id):
    """
    Replaces the [StarDeleteGroup] dialplan context.
    """
    group_num = agi.get_data("starblast/enter-group-to-delete-or-#-list", timeout=3000, max_digits=3)
    if not group_num:
        return
        
    if group_num == '#':
        group_num = handle_list_groups(agi, account_id)
        if not group_num:
            return

    groups = database.get_groups(account_id)
    if str(group_num) not in [g['group_num'] for g in groups]:
        agi.stream_file("starblast/group-not-exist")
        return
        
    name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-group-{group_num}-name"
    if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
        agi.stream_file(f"starblast/{account_id}-group-{group_num}-name")
        
    digit = agi.get_data("starblast/confirm-delete-group-1", timeout=3000, max_digits=1)
    if digit == '1':
        if database.delete_group(account_id, group_num):
            agi.stream_file("starblast/group-deleted")
        else:
            agi.stream_file("starblast/group-not-deleted")
    else:
        agi.stream_file("starblast/group-not-deleted")

def handle_settings(agi):
    """
    Replaces the [StarSettings] dialplan context.
    """
    agi.verbose("Entering Settings Menu")
    account_id = agi.get_variable("Acct")
    
    while True:
        digit = agi.get_data("starblast/settings-menu", timeout=3000, max_digits=1)
        
        if digit == '1':
            # Change PIN
            new_pin = agi.get_data("starblast/enter-new-user-pin", timeout=3000, max_digits=14)
            if new_pin and len(new_pin) >= 4:
                confirm_pin = agi.get_data("starblast/reenter-new-user-pin", timeout=3000, max_digits=14)
                if new_pin == confirm_pin:
                    database.update_pin(account_id, new_pin)
                    agi.stream_file("starblast/new-user-pin-saved")
                else:
                    agi.stream_file("starblast/pins-not-match")
            else:
                agi.stream_file("starblast/pin-too-short")
        elif digit == '2':
            # Record Account Name
            name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-name"
            agi.stream_file("starblast/record-acct-name")
            agi.record_file(name_file, format="ul", escape_digits="#", timeout=10000, offset=0, beep=True, silence=3)
            agi.stream_file("starblast/new-recording-saved")
        elif digit == '3':
            # Manager Phone
            account = database.get_account(account_id)
            # Say current phone
            agi.stream_file("starblast/mgr-phone-is")
            # This is simplified. Proper logic should stream digits one by one.
            # agi.stream_file(account['mgr_phone'])
            digit2 = agi.get_data("starblast/change-1-keep-2", timeout=3000, max_digits=1)
            if digit2 == '1':
                new_phone = agi.get_data("starblast/enter-manager-phone-#", timeout=3000, max_digits=10)
                if len(new_phone) == 10:
                    new_ext = agi.get_data("starblast/enter-manager-ext-#", timeout=3000, max_digits=5)
                    database.update_mgr_phone(account_id, new_phone, new_ext)
                    agi.stream_file("starblast/manager-saved")
                else:
                    agi.stream_file("starblast/invalid-phone-#")
        elif digit == '4':
            # Toggle reports
            # In DB we could toggle status_ok or another boolean field
            pass
        elif digit == '*':
            break
        else:
            if digit:
                agi.stream_file("starblast/invalid-entry-try-now")

def main():
    agi = AGI()
    agi.verbose("StarBlast AGI Started")
    
    caller_id = agi.env.get('agi_callerid', 'Unknown')
    logger.info(f"Incoming call from {caller_id}")
    
    agi.answer()
    
    account_id = None
    account = None
    
    # 1. Account loop (up to 3 tries)
    for acct_attempt in range(3):
        if acct_attempt == 0:
            digit = agi.stream_file("starblast/welcome-to-starblast", escape_digits="0123456789*#")
        else:
            digit = ""
        
        if digit and digit != '':
            rest = agi.get_data("starblast/enter-your-acct-pound", timeout=8000, max_digits=9)
            account_id = digit + (rest if rest else "")
        else:
            account_id = agi.get_data("starblast/enter-your-acct-pound", timeout=8000, max_digits=10)
        
        if account_id and account_id.endswith('#'):
            account_id = account_id[:-1]
            
        if account_id:
            account = database.get_account(account_id)
            if account:
                break
                
        # Failed to find account
        if acct_attempt < 2:
            agi.stream_file("starblast/invalid-acct-try-now")
            
    if not account:
        logger.warning(f"Failed authentication for Account {account_id}.")
        agi.stream_file("starblast/invalid-acct-try-later")
        agi.hangup()
        return

    agi.set_variable("Acct", account_id)
    
    # 2. Play Account Name or spell out the ID
    name_file = f"/var/lib/asterisk/sounds/starblast/{account_id}-name"
    if os.path.exists(f"{name_file}.ulaw") or os.path.exists(f"{name_file}.ul"):
        agi.stream_file(f"starblast/{account_id}-name")
    else:
        agi.appexec("SayAlpha", account_id)
        
    # 3. PIN loop (up to 3 tries)
    authenticated = False
    for pin_attempt in range(3):
        pin = agi.get_data("starblast/enter-pin", timeout=5000, max_digits=6)
        
        if pin and pin.endswith('#'):
            pin = pin[:-1]
            
        if pin == account['pin']:
            authenticated = True
            break
            
        if pin_attempt < 2:
            agi.stream_file("starblast/invalid-pin-try-now")

    if authenticated:
        logger.info(f"Account {account_id} authenticated successfully.")
        while True:
            handle_main_menu(agi)
    else:
        logger.warning(f"Failed PIN authentication for Account {account_id}.")
        agi.stream_file("starblast/invalid-pin-try-later")
        agi.hangup()

if __name__ == "__main__":
    main()
