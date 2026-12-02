// PostToolUse hook for Write and Edit: when the file is an email under campaigns/,
// run `mailroom check` on it. Problems go to standard error with exit 2, so Claude
// sees them right after writing the file. Any other file: exit 0, nothing printed.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

const mailroom = process.env.MAILROOM_BIN ?? "mailroom"; // installed with uv tool install
const call = JSON.parse(readFileSync(0, "utf8"));
const project = process.env.CLAUDE_PROJECT_DIR ?? call.cwd ?? process.cwd();
const file = call.tool_input?.file_path;

if (typeof file !== "string") process.exit(0);
const relative = path.relative(project, path.resolve(project, file)).split(path.sep).join("/");
if (!relative.startsWith("campaigns/") || !relative.endsWith(".md")) process.exit(0);

const check = spawnSync(mailroom, ["check", relative], { cwd: project, encoding: "utf8" });

if (check.error || check.status === null) {
  process.stderr.write(
    `check-email could not run ${mailroom} check on ${relative} (${check.error?.message ?? "no exit code"}).\n`
  );
  process.exit(2);
}
if (check.status !== 0) {
  process.stderr.write(`mailroom check ${relative} found problems:\n${check.stdout}${check.stderr}`);
  process.exit(2);
}
