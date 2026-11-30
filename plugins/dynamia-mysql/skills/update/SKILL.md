---
name: update
description: Runs one SQL UPDATE with a WHERE on a local MySQL, Percona or MariaDB connection (localhost, 127.0.0.1, ::1 or a socket) with mysql-tool exec-update, after telling the user in plain text what will change and getting a clear yes. Use when the user asks to change, fix or set data in a local database.
---

# update

`mysql-tool exec-update` runs **one** single-table `UPDATE ... SET ... WHERE ...`. The tool refuses any other host than localhost, a missing or always-true WHERE (`WHERE 1`, `1=1`), stacked statements, secret placeholders, JOINs and the system schemas. The guard hook asks the user before every run and shows the statement. Every run is logged in `exec-update`'s trail (`exec-test.log` next to the secrets). DELETE, INSERT and every other write are not covered: they go to the user as a statement to review.

```
python3 ${CLAUDE_PLUGIN_ROOT}/bin/mysql-tool exec-update <profile> "UPDATE ... WHERE ..." [--db SCHEMA]
```

## Steps
1. **Check the connection** with `conn-list`: it must be local. On any other host, give the user the statement to run by hand.
2. **Look before you change.** Run the same condition as a read-only query: `SELECT COUNT(*) FROM t WHERE <same where>`, and a `LIMIT 5` sample of the rows and the current values.
3. **Explain in plain text**, no tool call yet: the connection and database, the table, which rows (the WHERE in words and how many match), which columns change from what to what, and how to undo it (the old values from step 2; offer to save them first). Show the exact SQL.
4. **Ask for a clear yes** to that exact statement. A vague "ok" earlier, or approval of a different statement, does not count. If the count is far from what the user expected, stop and say so.
5. **Run it** with `exec-update`. The hook then asks once more; that is expected.
6. **Report** the rows updated (the tool prints `rows_updated`) and check with a read-only query that the data now looks right.

Never put a password in the command. Never split a bigger change into several statements to get around a check.
