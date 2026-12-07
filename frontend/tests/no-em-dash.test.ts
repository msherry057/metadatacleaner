import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

function collectSourceFiles(dir: string): string[] {
  const results: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectSourceFiles(full));
    } else if (/\.(ts|tsx|css)$/.test(entry.name)) {
      results.push(full);
    }
  }
  return results;
}

function resolveFrontendSrcDir(): string {
  const candidates = [
    path.resolve(__dirname, "../src"),
    path.resolve(process.cwd(), "src"),
    path.resolve(process.cwd(), "frontend/src"),
  ];
  for (const candidate of candidates) {
    if (
      fs.existsSync(candidate) &&
      fs.statSync(candidate).isDirectory() &&
      collectSourceFiles(candidate).length > 0
    ) {
      return candidate;
    }
  }
  return candidates[0];
}

test("frontend/src contains zero em-dash characters", () => {
  const resolvedRoot = resolveFrontendSrcDir();
  const files = collectSourceFiles(resolvedRoot);
  assert.ok(files.length > 0, `Expected frontend source files in ${resolvedRoot}`);

  const violations: string[] = [];
  for (const file of files) {
    const lines = fs.readFileSync(file, "utf8").split(/\r?\n/);
    lines.forEach((line, idx) => {
      if (line.includes("\u2014")) {
        violations.push(
          `${path.relative(resolvedRoot, file)}:${idx + 1}: ${line.trim()}`
        );
      }
    });
  }

  assert.deepEqual(violations, []);
});
