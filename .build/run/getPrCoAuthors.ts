/**
 * Prints `Co-authored-by:` trailers for the humans who contributed to one or more pull requests.
 *
 * Includes the person who raised the PR, plus any other commit authors / existing `Co-authored-by:`
 * trailers on the PR's commits. Bots and AI agents (Claude, Copilot, Cursor, Codex, etc.) are excluded.
 *
 * GitHub noreply addresses are used where the contributor can be matched to a GitHub account;
 * otherwise the email from the commit is used as-is.
 *
 * Usage:
 *   npm run pr-co-authors -- 1972
 *   npm run pr-co-authors -- https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/pull/1972 1980
 *
 * Set GITHUB_TOKEN to avoid the unauthenticated rate limit (60 requests/hour).
 */

const DEFAULT_REPO = 'BottlecapDave/HomeAssistant-OctopusEnergy';

/**
 * Matched against the name, email and GitHub login of each contributor.
 * Add to this as new agents turn up.
 */
const AI_AGENT_PATTERNS: RegExp[] = [
  /\[bot\]/i,
  /@anthropic\.com$/i,
  /^claude\b/i,
  /copilot/i,
  /cursor ?agent/i,
  /@cursor\.(com|sh)$/i,
  /^codex\b/i,
  /@openai\.com$/i,
  /^chatgpt\b/i,
  /^devin\b/i,
  /^aider\b/i,
  /^gemini\b/i,
  /^jules\b/i,
  /^amazon ?q\b/i,
  /openhands/i,
  /@all-hands\.dev$/i,
  /^sweep\b/i,
  /^windsurf\b/i,
  /@codeium\.com$/i,
];

interface GithubUserSummary {
  login: string;
  id: number;
  type: string;
}

interface GithubUser extends GithubUserSummary {
  name: string | null;
}

interface PullRequest {
  user: GithubUserSummary;
}

interface PrCommit {
  author: GithubUserSummary | null;
  commit: {
    author: { name: string; email: string };
    message: string;
  };
}

interface Contributor {
  name: string;
  email: string;
  login?: string;
  id?: number;
  type?: string;
}

function parsePrReference(value: string): { repo: string; number: number } {
  const urlMatch = value.match(/github\.com\/([^/]+\/[^/]+)\/pull\/(\d+)/);
  if (urlMatch) {
    return { repo: urlMatch[1], number: Number(urlMatch[2]) };
  }

  const number = Number(value.replace(/^#/, ''));
  if (!Number.isInteger(number) || number <= 0) {
    throw new Error(`Invalid pull request reference: ${value}`);
  }

  return { repo: DEFAULT_REPO, number };
}

async function githubGet<T>(path: string): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
  };
  if (process.env.GITHUB_TOKEN) {
    headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
  }

  const response = await fetch(`https://api.github.com${path}`, { headers });
  if (!response.ok) {
    throw new Error(`GET ${path} failed: ${response.status} ${await response.text()}`);
  }
  return (await response.json()) as T;
}

async function getPrCommits(repo: string, number: number): Promise<PrCommit[]> {
  const commits: PrCommit[] = [];
  for (let page = 1; ; page++) {
    const batch = await githubGet<PrCommit[]>(`/repos/${repo}/pulls/${number}/commits?per_page=100&page=${page}`);
    commits.push(...batch);
    if (batch.length < 100) {
      return commits;
    }
  }
}

function parseCoAuthoredByTrailers(message: string): Contributor[] {
  const result: Contributor[] = [];
  for (const match of message.matchAll(/^co-authored-by:\s*(.+?)\s*<([^>]+)>\s*$/gim)) {
    const name = match[1];
    const email = match[2];

    // Pick up the GitHub account from noreply addresses (e.g. 123+login@users.noreply.github.com)
    const noReply = email.match(/^(?:(\d+)\+)?([^@]+)@users\.noreply\.github\.com$/i);
    result.push({
      name,
      email,
      login: noReply?.[2],
      id: noReply?.[1] ? Number(noReply[1]) : undefined,
    });
  }
  return result;
}

function isAiAgentOrBot(contributor: Contributor): boolean {
  if (contributor.type === 'Bot') {
    return true;
  }

  const values = [contributor.name, contributor.email, contributor.login].filter((v): v is string => !!v);
  return values.some(value => AI_AGENT_PATTERNS.some(pattern => pattern.test(value)));
}

const userCache = new Map<string, GithubUser>();
async function getUser(login: string): Promise<GithubUser> {
  const key = login.toLowerCase();
  if (!userCache.has(key)) {
    userCache.set(key, await githubGet<GithubUser>(`/users/${login}`));
  }
  return userCache.get(key)!;
}

async function toTrailer(contributor: Contributor): Promise<string> {
  if (contributor.login) {
    const user = contributor.id
      ? { login: contributor.login, id: contributor.id, name: contributor.name }
      : await getUser(contributor.login);
    return `Co-authored-by: ${user.name || user.login} <${user.id}+${user.login}@users.noreply.github.com>`;
  }

  return `Co-authored-by: ${contributor.name} <${contributor.email}>`;
}

async function main() {
  const references = process.argv.slice(2);

  if (references.length === 0) {
    console.error('Usage: npm run pr-co-authors -- <pr number or url> [...more]');
    process.exit(1);
  }

  const contributors = new Map<string, Contributor>();
  const excluded = new Set<string>();
  const add = (contributor: Contributor) => {
    const key = (contributor.login ?? contributor.email).toLowerCase();
    if (isAiAgentOrBot(contributor)) {
      excluded.add(`${contributor.name} <${contributor.email}>`);
    } else if (!contributors.has(key)) {
      contributors.set(key, contributor);
    }
  };

  for (const reference of references) {
    const { repo, number } = parsePrReference(reference);
    const pr = await githubGet<PullRequest>(`/repos/${repo}/pulls/${number}`);
    const author = await getUser(pr.user.login);

    // PR author first, using their profile name
    add({
      name: author.name || author.login,
      email: `${author.id}+${author.login}@users.noreply.github.com`,
      login: author.login,
      id: author.id,
      type: author.type,
    });

    for (const commit of await getPrCommits(repo, number)) {
      add({
        name: commit.commit.author.name,
        email: commit.commit.author.email,
        login: commit.author?.login,
        type: commit.author?.type,
      });

      for (const trailer of parseCoAuthoredByTrailers(commit.commit.message)) {
        add(trailer);
      }
    }
  }

  for (const contributor of contributors.values()) {
    console.log(await toTrailer(contributor));
  }

  if (excluded.size > 0) {
    console.error(`\nExcluded (AI agents / bots):\n${[...excluded].map(e => `  ${e}`).join('\n')}`);
  }
}

main().catch(error => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
