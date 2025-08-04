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
                cursor = conn.cursor()
                cursor.execute(query, params)
                if commit:
                    conn.commit()
                if fetch == 'one':
                    return cursor.fetchone()
                if fetch == 'all':
                    return cursor.fetchall()
        except sqlite3.Error as e:
            logger.error(f"Database error on {db_path}: {e}")
            return None

    def init_database(self, db_path):
        schema = [
            '''CREATE TABLE IF NOT EXISTS chat_history (id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, username TEXT, first_name TEXT, last_name TEXT, user_message TEXT NOT NULL, bot_response TEXT NOT NULL, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP, compressed_data BLOB)''',
            '''CREATE TABLE IF NOT EXISTS user_profiles (user_id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, username TEXT, first_name TEXT, last_name TEXT, total_messages INTEGER DEFAULT 0, first_seen DATETIME DEFAULT CURRENT_TIMESTAMP, last_seen DATETIME DEFAULT CURRENT_TIMESTAMP, relationship_level TEXT DEFAULT 'stranger', UNIQUE(user_id, chat_id))''',
            '''CREATE TABLE IF NOT EXISTS bot_stats (id INTEGER PRIMARY KEY, total_messages INTEGER DEFAULT 0, total_users INTEGER DEFAULT 0)'''
        ]
        for statement in schema:
            self._execute(db_path, statement, commit=True)
        if not self._execute(db_path, "SELECT id FROM bot_stats WHERE id=1", fetch='one'):
             self._execute(db_path, "INSERT INTO bot_stats (id) VALUES (1)", commit=True)

    def get_daily_conversations_for_report(self):
        query = "SELECT user_message, bot_response FROM chat_history ORDER BY timestamp ASC"
        return self._execute(self.daily_db_path, query, fetch='all') or []

    def get_user_profile(self, user_id, chat_id):
        query = "SELECT username, first_name, total_messages, relationship_level FROM user_profiles WHERE user_id = ? AND chat_id = ?"
        result = self._execute(self.main_db_path, query, (user_id, chat_id), fetch='one')
        if result:
            return {'username': result[0], 'first_name': result[1], 'total_messages': result[2], 'relationship_level': result[3]}
        return None

    def save_conversation(self, chat_id, user_id, username, first_name, last_name, user_message, bot_response):
        profile_query = "SELECT total_messages FROM user_profiles WHERE user_id = ? AND chat_id = ?"
        result = self._execute(self.main_db_path, profile_query, (user_id, chat_id), fetch='one')

        if result:
            total_messages = result[0] + 1
            if total_messages >= 100: relationship = 'regular'
            elif total_messages >= 25: relationship = 'familiar'
            elif total_messages >= 5: relationship = 'acquaintance'
            else: relationship = 'stranger'
            update_query = "UPDATE user_profiles SET username=?, first_name=?, last_name=?, total_messages=?, relationship_level=?, last_seen=CURRENT_TIMESTAMP WHERE user_id=? AND chat_id=?"
            self._execute(self.main_db_path, update_query, (username, first_name, last_name, total_messages, relationship, user_id, chat_id), commit=True)
        else:
            total_messages = 1
            insert_query = "INSERT INTO user_profiles (user_id, chat_id, username, first_name, last_name, total_messages) VALUES (?, ?, ?, ?, ?, ?)"
            self._execute(self.main_db_path, insert_query, (user_id, chat_id, username, first_name, last_name, total_messages), commit=True)
            self._execute(self.main_db_path, "UPDATE bot_stats SET total_users = total_users + 1 WHERE id=1", commit=True)

        compressed_data = gzip.compress(json.dumps({'user_message': user_message, 'bot_response': bot_response}).encode('utf-8'))
        history_query = '''INSERT INTO chat_history (chat_id, user_id, username, first_name, last_name, user_message, bot_response, compressed_data) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'''
        params = (chat_id, user_id, username, first_name, last_name, user_message, bot_response, compressed_data)
        
        self._execute(self.main_db_path, history_query, params, commit=True)
        self._execute(self.daily_db_path, history_query, params, commit=True)
        
        self._execute(self.main_db_path, "UPDATE bot_stats SET total_messages = total_messages + 1 WHERE id=1", commit=True)

    def get_bot_statistics(self):
        stats_q = "SELECT total_messages, total_users FROM bot_stats WHERE id=1"
        top_users_q = "SELECT username, first_name, total_messages FROM user_profiles ORDER BY total_messages DESC LIMIT 5"
        
        stats = self._execute(self.main_db_path, stats_q, fetch='one')
        top_users = self._execute(self.main_db_path, top_users_q, fetch='all')

        return {
            "total_messages": stats[0] if stats else 0,
            "total_users": stats[1] if stats else 0,
            "top_users": top_users or []
        }
        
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
        try:
            self._execute(self.main_db_path, "VACUUM;", commit=True)
            self._execute(self.daily_db_path, "VACUUM;", commit=True)
            logger.info("Databases optimized successfully.")
            return True
        except Exception as e:
            logger.error(f"Error optimizing databases: {e}")
            return False