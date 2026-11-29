import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, readFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { generateWebSocketEvents } from "./generate-websocket-events.mjs";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const frontendRoot = resolve(scriptDir, "..");
const repoRoot = resolve(frontendRoot, "..");
const checkedOpenApi = resolve(frontendRoot, "contracts/generated-ts/openapi.ts");
const checkedWs = resolve(frontendRoot, "contracts/generated-ts/websocket-events.ts");
const openApiSource = resolve(repoRoot, "backend/contracts/openapi.json");

let tempDir;
try {
  tempDir = mkdtempSync(join(tmpdir(), "genesis-contract-drift-"));
  const generatedOpenApi = join(tempDir, "openapi.ts");
  const generatedWs = join(tempDir, "websocket-events.ts");

  const result = spawnSync("npx", ["--yes", "openapi-typescript@7.13.0", openApiSource, "-o", generatedOpenApi], {
    stdio: "pipe",
    encoding: "utf8",
    shell: process.platform === "win32",
  });
  if (result.status !== 0) {
    process.stderr.write(result.stderr || result.stdout || "openapi-typescript failed\n");
    process.exit(1);
  }

  generateWebSocketEvents(generatedWs);

  for (const [checked, generated, label] of [
    [checkedOpenApi, generatedOpenApi, "openapi.ts"],
    [checkedWs, generatedWs, "websocket-events.ts"],
  ]) {
    if (!existsSync(checked)) {
      console.error(`STALE: missing checked-in file ${checked}`);
      process.exit(1);
    }
    const a = readFileSync(checked);
    const b = readFileSync(generated);
    if (a.length !== b.length || !a.equals(b)) {
      console.error(`STALE: ${label} differs from regenerated output`);
      const aText = a.toString("utf8").split(/\r?\n/);
      const bText = b.toString("utf8").split(/\r?\n/);
      const max = Math.max(aText.length, bText.length);
      for (let i = 0; i < max; i++) {
        if (aText[i] !== bText[i]) {
          console.error(`  first difference at line ${i + 1}`);
          console.error(`  checked: ${aText[i] ?? "<EOF>"}`);
          console.error(`  regenerated: ${bText[i] ?? "<EOF>"}`);
          break;
        }
      }
      process.exit(1);
    }
  }

  console.log("Contract artifacts are up to date.");
} finally {
  if (tempDir) rmSync(tempDir, { recursive: true, force: true });
}
