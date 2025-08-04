# database.py
import sqlite3
import logging
import json
import gzip
import shutil
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

class TwoTierChatStorage:
    def __init__(self, main_db_path: Path, daily_db_path: Path):
        self.main_db_path = main_db_path
        self.daily_db_path = daily_db_path
        self.init_database(self.main_db_path)
        self.init_database(self.daily_db_path)
        logger.info(f"Two-tier database system initialized: {main_db_path.name}, {daily_db_path.name}")

    def _execute(self, db_path, query, params=(), fetch=None, commit=False):
        try:
            with sqlite3.connect(db_path, timeout=10) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute(query, params)
                if commit:
                    conn.commit()
                if fetch == 'one':
                    # Convert the single sqlite3.Row to a dict before returning
                    row = cursor.fetchone()
                    return dict(row) if row else None
                if fetch == 'all':
                    # Convert the list of sqlite3.Row objects to a list of dicts
                    rows = cursor.fetchall()
                    return [dict(row) for row in rows]
                return True
        except sqlite3.Error as e:
            logger.error(f"Database error on {db_path}: {e}")
            return None if fetch else False

    def init_database(self, db_path):
        schema = [
            '''CREATE TABLE IF NOT EXISTS chat_history (id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, username TEXT, first_name TEXT, last_name TEXT, user_message TEXT NOT NULL, bot_response TEXT NOT NULL, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP, compressed_data BLOB)''',
            '''CREATE TABLE IF NOT EXISTS user_profiles (user_id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, username TEXT, first_name TEXT, last_name TEXT, total_messages INTEGER DEFAULT 0, first_seen DATETIME DEFAULT CURRENT_TIMESTAMP, last_seen DATETIME DEFAULT CURRENT_TIMESTAMP, relationship_level TEXT DEFAULT 'stranger', notes TEXT, is_blocked BOOLEAN DEFAULT FALSE, UNIQUE(user_id, chat_id))''',
            '''CREATE TABLE IF NOT EXISTS bot_stats (id INTEGER PRIMARY KEY, total_messages INTEGER DEFAULT 0, total_users INTEGER DEFAULT 0)'''
        ]
        for statement in schema:
            # commit=False here since the helper commits on non-fetch calls
            self._execute(db_path, statement, commit=True)
        if not self._execute(db_path, "SELECT id FROM bot_stats WHERE id=1", fetch='one'):
             self._execute(db_path, "INSERT INTO bot_stats (id) VALUES (1)", commit=True)

    def save_conversation(self, chat_id, user_id, username, first_name, last_name, user_message, bot_response):
        profile_query = "SELECT total_messages FROM user_profiles WHERE user_id = ? AND chat_id = ?"
        result = self._execute(self.main_db_path, profile_query, (user_id, chat_id), fetch='one')

        if result:
            total_messages = result['total_messages'] + 1
            if total_messages >= 100: relationship = 'regular'
            elif total_messages >= 25: relationship = 'familiar'
            else: relationship = 'acquaintance'
            update_query = "UPDATE user_profiles SET username=?, first_name=?, last_name=?, total_messages=?, relationship_level=?, last_seen=CURRENT_TIMESTAMP WHERE user_id=? AND chat_id=?"
            self._execute(self.main_db_path, update_query, (username, first_name, last_name, total_messages, relationship, user_id, chat_id), commit=True)
        else:
            self._execute(self.main_db_path, "INSERT INTO user_profiles (user_id, chat_id, username, first_name, last_name, total_messages) VALUES (?, ?, ?, ?, ?, 1)", (user_id, chat_id, username, first_name, last_name), commit=True)
            self._execute(self.main_db_path, "UPDATE bot_stats SET total_users = total_users + 1 WHERE id=1", commit=True)

        compressed_data = gzip.compress(json.dumps({'user_message': user_message, 'bot_response': bot_response}).encode('utf-8'))
        history_query = '''INSERT INTO chat_history (chat_id, user_id, username, first_name, last_name, user_message, bot_response, compressed_data) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'''
        params = (chat_id, user_id, username, first_name, last_name, user_message, bot_response, compressed_data)
        
        self._execute(self.main_db_path, history_query, params, commit=True)
        self._execute(self.daily_db_path, history_query, params, commit=True)
        self._execute(self.main_db_path, "UPDATE bot_stats SET total_messages = total_messages + 1 WHERE id=1", commit=True)

    # --- Methods for Admin Commands ---
    def get_daily_conversations_for_report(self):
        return self._execute(self.daily_db_path, "SELECT user_message, bot_response FROM chat_history ORDER BY timestamp ASC", fetch='all') or []

    def get_user_profile(self, user_id, chat_id):
        # ✅ Ensure all needed columns, like is_blocked, are selected
        return self._execute(self.main_db_path, "SELECT * FROM user_profiles WHERE user_id = ? AND chat_id = ?", (user_id, chat_id), fetch='one')

    def get_full_user_profile(self, user_id):
        return self._execute(self.main_db_path, "SELECT * FROM user_profiles WHERE user_id = ?", (user_id,), fetch='one')

    def get_bot_statistics(self):
        return self._execute(self.main_db_path, "SELECT * FROM bot_stats WHERE id=1", fetch='one')

    def get_top_users(self, limit: int = 5):
        return self._execute(self.main_db_path, "SELECT user_id, username, first_name, total_messages FROM user_profiles ORDER BY total_messages DESC LIMIT ?", (limit,), fetch='all') or []

    def set_block_status(self, user_id: int, is_blocked: bool):
        return self._execute(self.main_db_path, "UPDATE user_profiles SET is_blocked = ? WHERE user_id = ?", (is_blocked, user_id), commit=True)

    def update_user_note(self, user_id: int, note_text: str):
        return self._execute(self.main_db_path, "UPDATE user_profiles SET notes = ? WHERE user_id = ?", (note_text, user_id), commit=True)
        
    def backup_database(self, backup_dir: Path):
        if not backup_dir.exists(): backup_dir.mkdir(parents=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f"niloy_main_backup_{timestamp}.db.gz"
        try:
            with open(self.main_db_path, 'rb') as f_in, gzip.open(backup_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
            logger.info(f"Main database backed up to: {backup_path}")
            return str(backup_path)
        except Exception as e:
            logger.error(f"Error creating backup: {e}")
            return None

    def optimize_databases(self):
        logger.info("Optimizing databases...")
        db_paths = [self.main_db_path, self.daily_db_path]
        try:
            for db_path in db_paths:
                self._execute(db_path, "VACUUM;", commit=True)
            logger.info("Databases optimized successfully.")
            return True
        except Exception as e:
            logger.error(f"Error optimizing databases: {e}")
            return False