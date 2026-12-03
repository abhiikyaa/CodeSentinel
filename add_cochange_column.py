import sqlite3

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("ALTER TABLE changed_files ADD COLUMN cochange_score INTEGER")

conn.commit()
conn.close()
print("cochange_score column add ho gaya!")