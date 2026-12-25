import { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import { existsSync, lstatSync } from "node:fs";
import { join } from "node:path";

type Send = (id: string, seq: number) => Promise<void>;

// Scope queued notifications to their original session, including after a restart.
export async function pump(media: string, session: string, send: Send) {
  const path = join(media, ".oneg-review.sqlite3");
  if (!existsSync(path) || !lstatSync(path).isFile()) return;
  const target = createHash("sha256").update(session).digest("hex");
  const db = new DatabaseSync(path);
  try {
    db.exec("PRAGMA busy_timeout=200");
    db.prepare("INSERT OR REPLACE INTO roam VALUES(1,unixepoch(),?)").run(target);
    const row = db.prepare(`SELECT seq,request FROM messages JOIN requests ON request=id
      WHERE author='editor' AND state='pending' AND delivery=? ORDER BY seq LIMIT 1`).get("queued:"+target);
    if (!row || typeof row.request !== "string" || !/^[0-9a-f]{32}$/.test(row.request)
        || typeof row.seq !== "number" || !Number.isSafeInteger(row.seq)) return;
    let result = "failed";
    try {
      await send(row.request, row.seq);
      result = "sent";
    } finally {
      db.prepare("UPDATE messages SET delivery=? WHERE seq=? AND delivery=?")
        .run(result, row.seq, "queued:"+target);
    }
  } finally {
    db.close();
  }
}
