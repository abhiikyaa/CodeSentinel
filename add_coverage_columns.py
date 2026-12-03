import sqlite3

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("ALTER TABLE changed_files ADD COLUMN has_test_file INTEGER")
cur.execute("ALTER TABLE changed_files ADD COLUMN test_in_pr INTEGER")

conn.commit()
conn.close()
print("Dono columns add ho gaye!")