import json
import os
import threading

DB_FILE = 'database.json'
db_lock = threading.Lock()

def load_db():
    """Load the JSON database, running migration if the file does not exist."""
    with db_lock:
        if not os.path.exists(DB_FILE):
            return migrate_old_data_internal()
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {"users": {}, "shoot_dragon_gate_pool": 0}

def save_db(data):
    """Save the JSON database to disk."""
    with db_lock:
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

def migrate_old_data_internal():
    """Migrates all historical text file records into the unified JSON format."""
    db = {"users": {}, "shoot_dragon_gate_pool": 0}
    
    # 1. Migrate register.txt
    if os.path.exists('register.txt'):
        try:
            with open('register.txt', 'r', encoding='utf-8') as f:
                for line in f:
                    if '=' in line:
                        parts = line.split('= ')
                        if len(parts) == 2:
                            user_id = parts[0].strip()
                            info_parts = parts[1].replace('\n', '').split(',')
                            if len(info_parts) >= 5:
                                db["users"][user_id] = {
                                    "username": info_parts[0],
                                    "display_name": info_parts[1],
                                    "funds": int(float(info_parts[2])),
                                    "exp": int(info_parts[3]),
                                    "level": int(info_parts[4]),
                                    "debt": 0,
                                    "work_cooldown": 0.0,
                                    "daily_cooldown": ""
                                }
        except Exception as e:
            print(f"Error migrating register.txt: {e}")

    # 2. Migrate bank_debt.txt
    if os.path.exists('bank_debt.txt'):
        try:
            with open('bank_debt.txt', 'r', encoding='utf-8') as f:
                for line in f:
                    if '=' in line:
                        parts = line.split('= ')
                        user_id = parts[0].strip()
                        debt_str = parts[1].strip()
                        if user_id in db["users"]:
                            db["users"][user_id]["debt"] = int(float(debt_str))
        except Exception as e:
            print(f"Error migrating bank_debt.txt: {e}")

    # 3. Migrate work_cooldown.txt
    if os.path.exists('work_cooldown.txt'):
        try:
            with open('work_cooldown.txt', 'r', encoding='utf-8') as f:
                for line in f:
                    if '=' in line:
                        parts = line.split('= ')
                        user_id = parts[0].strip()
                        ts_str = parts[1].strip()
                        if user_id in db["users"]:
                            db["users"][user_id]["work_cooldown"] = float(ts_str)
        except Exception as e:
            print(f"Error migrating work_cooldown.txt: {e}")

    # 4. Migrate ShootDragonGate.txt
    if os.path.exists('ShootDragonGate.txt'):
        try:
            with open('ShootDragonGate.txt', 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if content:
                    try:
                        db["shoot_dragon_gate_pool"] = int(float(content))
                    except ValueError:
                        pass
        except Exception as e:
            print(f"Error migrating ShootDragonGate.txt: {e}")

    # Save to JSON
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=4)
        
    # Rename old files to backups to avoid re-triggering migration
    for filename in ['register.txt', 'bank_debt.txt', 'work_cooldown.txt', 'ShootDragonGate.txt']:
        if os.path.exists(filename):
            try:
                os.rename(filename, filename + '.bak')
                print(f"Successfully migrated and backed up {filename}")
            except Exception as e:
                print(f"Failed to backup {filename}: {e}")
                
    return db

# Public API

def get_user(user_id):
    """Retrieve user dictionary data by ID."""
    db = load_db()
    return db["users"].get(str(user_id))

def update_user(user_id, **kwargs):
    """Update specific fields of a user."""
    db = load_db()
    uid = str(user_id)
    if uid in db["users"]:
        for key, val in kwargs.items():
            if key in ["funds", "exp", "level", "debt"]:
                db["users"][uid][key] = int(float(val))
            elif key == "work_cooldown":
                db["users"][uid][key] = float(val)
            else:
                db["users"][uid][key] = val
        save_db(db)
        return True
    return False

def register_user(user_id, username, display_name, funds=1000, exp=0, level=0):
    """Register a new user in the database."""
    db = load_db()
    uid = str(user_id)
    if uid not in db["users"]:
        db["users"][uid] = {
            "username": username,
            "display_name": display_name,
            "funds": int(funds),
            "exp": int(exp),
            "level": int(level),
            "debt": 0,
            "work_cooldown": 0.0,
            "daily_cooldown": ""
        }
        save_db(db)
        return True
    return False

def get_all_users():
    """Retrieve all users in the database."""
    db = load_db()
    return db["users"]

def update_multiple_users(updates):
    """Perform updates on multiple users in a single save transaction."""
    db = load_db()
    for uid, kwargs in updates.items():
        uid_str = str(uid)
        if uid_str in db["users"]:
            for key, val in kwargs.items():
                if key in ["funds", "exp", "level", "debt"]:
                    db["users"][uid_str][key] = int(float(val))
                elif key == "work_cooldown":
                    db["users"][uid_str][key] = float(val)
                else:
                    db["users"][uid_str][key] = val
    save_db(db)

def get_dragon_gate_pool():
    """Retrieve the current jackpot pool for Shoot Dragon Gate."""
    db = load_db()
    return db.get("shoot_dragon_gate_pool", 0)

def set_dragon_gate_pool(pool):
    """Set the jackpot pool for Shoot Dragon Gate."""
    db = load_db()
    db["shoot_dragon_gate_pool"] = int(pool)
    save_db(db)

async def setup(bot):
    """Placeholder setup function to allow discord.py to load this module as an extension."""
    pass
