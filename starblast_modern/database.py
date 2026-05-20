import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'starblast.db')

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enable foreign keys for cascading deletes
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS accounts (
                acct_num TEXT PRIMARY KEY,
                name TEXT,
                mgr_phone TEXT,
                mgr_ext TEXT,
                contact_phone TEXT,
                contact_ext TEXT,
                address TEXT,
                pin TEXT,
                calls_avail INTEGER DEFAULT 0,
                low_alert INTEGER DEFAULT 0,
                used INTEGER DEFAULT 0,
                status_ok INTEGER DEFAULT 1,
                cid TEXT DEFAULT '8882425278'
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS groups (
                acct_num TEXT,
                group_num TEXT,
                group_name TEXT,
                PRIMARY KEY (acct_num, group_num),
                FOREIGN KEY (acct_num) REFERENCES accounts(acct_num) ON DELETE CASCADE
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS group_members (
                acct_num TEXT,
                group_num TEXT,
                entry_id TEXT,
                phone TEXT,
                ext TEXT,
                member_name TEXT,
                PRIMARY KEY (acct_num, group_num, entry_id),
                FOREIGN KEY (acct_num, group_num) REFERENCES groups(acct_num, group_num) ON DELETE CASCADE
            )
        ''')
        conn.commit()

def create_account(acct_num, name, mgr_phone, mgr_ext, contact_phone, contact_ext, address, pin):
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO accounts (acct_num, name, mgr_phone, mgr_ext, contact_phone, contact_ext, address, pin)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (acct_num, name, mgr_phone, mgr_ext, contact_phone, contact_ext, address, pin))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

def get_account(acct_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts WHERE acct_num = ?', (acct_num,))
        return cursor.fetchone()

def delete_account(acct_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM accounts WHERE acct_num = ?', (acct_num,))
        conn.commit()
        return cursor.rowcount > 0

def add_group(acct_num, group_num, group_name):
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO groups (acct_num, group_num, group_name)
                VALUES (?, ?, ?)
            ''', (acct_num, group_num, group_name))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

def add_group_member(acct_num, group_num, entry_id, phone, ext, member_name):
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO group_members (acct_num, group_num, entry_id, phone, ext, member_name)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (acct_num, group_num, entry_id, phone, ext, member_name))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

def update_group_member(acct_num, group_num, entry_id, phone, ext, member_name):
    with get_connection() as conn:
        cursor = conn.cursor()
        # Fetch existing to merge if fields are missing
        cursor.execute('SELECT * FROM group_members WHERE acct_num=? AND group_num=? AND entry_id=?', (acct_num, group_num, entry_id))
        row = cursor.fetchone()
        if not row:
            return False
        
        new_phone = phone if phone is not None else row['phone']
        new_ext = ext if ext is not None else row['ext']
        new_name = member_name if member_name is not None else row['member_name']
        
        cursor.execute('''
            UPDATE group_members 
            SET phone=?, ext=?, member_name=? 
            WHERE acct_num=? AND group_num=? AND entry_id=?
        ''', (new_phone, new_ext, new_name, acct_num, group_num, entry_id))
        conn.commit()
        return True

def delete_group_member(acct_num, group_num, entry_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM group_members WHERE acct_num=? AND group_num=? AND entry_id=?', (acct_num, group_num, entry_id))
        conn.commit()
        return cursor.rowcount > 0

def move_group_member(acct_num, group_num, old_entry_id, new_entry_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('UPDATE group_members SET entry_id=? WHERE acct_num=? AND group_num=? AND entry_id=?', (new_entry_id, acct_num, group_num, old_entry_id))
            conn.commit()
            return cursor.rowcount > 0
        except sqlite3.IntegrityError:
            return False

def update_group_name(acct_num, group_num, group_name):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE groups SET group_name = ? WHERE acct_num = ? AND group_num = ?
        ''', (group_name, acct_num, group_num))
        conn.commit()
        return cursor.rowcount > 0

def add_credits(acct_num, credits_to_add):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE accounts SET calls_avail = calls_avail + ? WHERE acct_num = ?
        ''', (credits_to_add, acct_num))
        conn.commit()
        return cursor.rowcount > 0

def get_all_accounts():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts')
        return cursor.fetchall()

def get_group_count(acct_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM groups WHERE acct_num = ?', (acct_num,))
        return cursor.fetchone()[0]

def get_groups(acct_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM groups WHERE acct_num = ? ORDER BY group_num', (acct_num,))
        return cursor.fetchall()

def get_group_members(acct_num, group_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM group_members WHERE acct_num = ? AND group_num = ? ORDER BY entry_id', (acct_num, group_num))
        return cursor.fetchall()

def get_group_member(acct_num, group_num, entry_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM group_members WHERE acct_num = ? AND group_num = ? AND entry_id = ?', (acct_num, group_num, entry_id))
        return cursor.fetchone()

def update_pin(acct_num, new_pin):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE accounts SET pin = ? WHERE acct_num = ?', (new_pin, acct_num))
        conn.commit()
        return cursor.rowcount > 0

def update_mgr_phone(acct_num, phone, ext):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE accounts SET mgr_phone = ?, mgr_ext = ? WHERE acct_num = ?', (phone, ext, acct_num))
        conn.commit()
        return cursor.rowcount > 0

def update_account_name(acct_num, name):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE accounts SET name = ? WHERE acct_num = ?', (name, acct_num))
        conn.commit()
        return cursor.rowcount > 0

def delete_group(acct_num, group_num):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM groups WHERE acct_num = ? AND group_num = ?', (acct_num, group_num))
        conn.commit()
        return cursor.rowcount > 0

# Run initialization when module is imported
init_db()
