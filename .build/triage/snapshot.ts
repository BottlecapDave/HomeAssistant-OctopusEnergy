import { execFileSync } from 'child_process';
import { existsSync, mkdirSync, renameSync, rmSync } from 'fs';
import { join } from 'path';
import { REPO_ROOT } from './config';

/*
 * Snapshots of the repo for replaying eval fixtures against the code, docs and changelog as they
 * were when each issue was opened. Used by run/triageEval.ts; the live triage always uses the checked-out repo.
 */

// The live workflow runs on the default branch, so that's the history fixtures are replayed against.
export const DEFAULT_BRANCH = 'develop';
// Only what the triage reads from the repo; the triage code and prompts always come from the working tree.
const SNAPSHOT_PATHS = ['custom_components/octopus_energy', '_docs', 'CHANGELOG.md'];
export const LIVE_ROOT = REPO_ROOT;

function git(args: string[]): string {
  return execFileSync('git', args, { cwd: LIVE_ROOT, encoding: 'utf-8', stdio: ['ignore', 'pipe', 'pipe'] }).trim();
}

/**
 * The repo as it was when an issue was opened: the last default-branch commit before then, extracted
 * once into eval-output/.snapshots/<sha> and reused. Without this, fixtures go stale as their bugs
 * get fixed - the analysis is shown the fixed code (#1967, #1969).
 */
export function snapshotAt(ref: string): { sha: string; root: string } {
  const sha = git(['rev-parse', '--verify', `${ref}^{commit}`]);
  const root = join(__dirname, 'eval-output', '.snapshots', sha);
  if (!existsSync(root)) {
    const tmp = `${root}.tmp`;
    rmSync(tmp, { recursive: true, force: true });
    mkdirSync(tmp, { recursive: true });
    const tar = `${tmp}.tar`;
    git(['archive', '--format=tar', '-o', tar, sha, ...SNAPSHOT_PATHS]);
    execFileSync('tar', ['-xf', tar, '-C', tmp]);
    rmSync(tar);
    renameSync(tmp, root);
  }
  return { sha, root };
}

export function commitBefore(isoDate: string): string {
  const branch = (() => {
    try {
      return git(['rev-parse', '--verify', DEFAULT_BRANCH]) && DEFAULT_BRANCH;
    } catch {
      return 'HEAD';
    }
  })();
  const sha = git(['rev-list', '-1', '--first-parent', `--before=${isoDate}`, branch]);
  if (!sha) throw new Error(`no ${branch} commit before ${isoDate}`);
  return sha;
}
