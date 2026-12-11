import assert from "node:assert/strict";
import test from "node:test";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const directory = mkdtempSync(join(tmpdir(), "spark-ui-test-"));
let compiled;
try {
  execFileSync(fileURLToPath(new URL("../node_modules/.bin/tsc", import.meta.url)), [
    "--ignoreConfig", "--skipLibCheck", "--target", "ES2020", "--module", "ESNext",
    "--outDir", directory, fileURLToPath(new URL("../src/spark-ui.ts", import.meta.url)),
  ]);
  compiled = readFileSync(join(directory, "spark-ui.js"), "utf8");
} finally {
  rmSync(directory, { recursive: true, force: true });
}
const { sparkUiUrl } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);

test("Spark UI points to the authenticated student's proxy", () => {
  for (const username of ["alice", "bob", "admin"]) {
    assert.equal(sparkUiUrl(username), `https://jupyter.dataengineerlab.online/user/${username}/proxy/4040/jobs/`);
  }
});

test("Spark UI does not load a user route before the profile arrives", () => {
  assert.equal(sparkUiUrl(undefined), "about:blank");
  assert.equal(sparkUiUrl(""), "about:blank");
});

test("username is encoded as a single URL segment", () => {
  assert.equal(sparkUiUrl("a/b"), "https://jupyter.dataengineerlab.online/user/a%2Fb/proxy/4040/jobs/");
});
