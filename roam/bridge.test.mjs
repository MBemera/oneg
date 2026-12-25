import assert from "node:assert/strict";
import test from "node:test";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { spawnSync } from "node:child_process";
import { testPlugin } from "@earendil-works/pi-roam/v1/testing";
import { BACKGROUND_CONTEXT } from "@earendil-works/pi-roam/v1";
import { pump } from "./bridge.ts";

test("Pi loads the server facet and only addressed, pending messages cross the bridge", async () => {
  const folder = mkdtempSync(join(tmpdir(), "oneg-test-"));
  const init = spawnSync("python3", ["-c",
    "import workflow, os, sys; os.chdir(sys.argv[1]); workflow.review('link',{})",folder],
    {cwd:join(import.meta.dirname,"..")});
  assert.equal(init.status,0,init.stderr.toString());
  process.env.ONEG_MEDIA = folder;
  process.env.ONEG_SESSION = "fixture";
  const db = new DatabaseSync(join(folder, ".oneg-review.sqlite3"));
  const host = await testPlugin(import.meta.dirname, {kind:"server"}, BACKGROUND_CONTEXT);
  try {
    await new Promise(done => setTimeout(done, 1800));
    assert.deepEqual(host.unserved(),[]);
    const {target} = db.prepare("SELECT target FROM roam").get();
    await host.close(BACKGROUND_CONTEXT);
    const id = "8".repeat(32);
    db.prepare("INSERT INTO requests VALUES (?, 'clip', '{}', NULL, 'pending')").run(id);
    const add = db.prepare("INSERT INTO messages(request,author,body,at_ms,delivery) VALUES (?,?,'clip',123,?)");
    add.run(id,"editor","local");
    add.run(id,"agent","queued:"+target);
    add.run(id,"editor","queued:"+target);
    const received = [];
    const send = async (...args) => { received.push(args); };
    await pump(folder,"other",send);
    assert.equal(received.length,0);
    await pump(folder,"fixture",send);
    await pump(folder,"fixture",send);
    assert.deepEqual(received,[[id,3]]);
    add.run(id,"editor","queued:"+target);
    await assert.rejects(pump(folder,"fixture",async () => {throw Error("offline")}));
    assert.equal(db.prepare("SELECT delivery FROM messages WHERE seq=4").get().delivery,"failed");
    add.run(id,"editor","queued:"+target);
    db.exec("UPDATE requests SET state='dismissed'");
    await pump(folder,"fixture",send);
    assert.equal(received.length,1);
  } finally {
    db.close();
    rmSync(folder,{recursive:true,force:true});
  }
});
