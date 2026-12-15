import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

/** Drain the real local email worker and read only the requested test recipient's link. */
export function deliveredLink(
  recipient: string,
  page: "verify-email" | "reset-password" | "accept-invitation",
) {
  const state = JSON.parse(
    readFileSync(
      resolve("node_modules/.cache/mayaflow/e2e-state.json"),
      "utf8",
    ),
  ) as {
    backend: string;
    environment: Record<string, string>;
  };
  const python = process.env.PYTHON_BINARY || "python";
  const options = {
    cwd: state.backend,
    env: { ...process.env, ...state.environment },
    encoding: "utf8" as const,
  };
  execFileSync(python, ["-m", "app.worker", "--once"], options);
  const script = `
from email import policy
from email.parser import BytesParser
from pathlib import Path
import os, re, sys
for path in sorted(Path(os.environ['DEV_OUTBOX_DIR']).glob('*.eml'), key=lambda p:p.stat().st_mtime, reverse=True):
    mail = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    if str(mail['To']).lower() != sys.argv[1].lower():
        continue
    body = mail.get_body(preferencelist=('plain',)).get_content()
    match = re.search(r'http://127[.]0[.]0[.]1:4173/' + re.escape(sys.argv[2]) + r'[?]token=[A-Za-z0-9_-]+', body)
    if match:
        print(match.group(0))
        break
else:
    raise SystemExit('Requested test email was not delivered')
`;
  return execFileSync(python, ["-c", script, recipient, page], options).trim();
}
