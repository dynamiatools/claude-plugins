// shortcut: edit this list to change the default whitelist; move it to userConfig if it needs a menu.
export const WATCHED = new Set([
  'mvn', 'mvnw', 'gradle', 'gradlew', 'java', 'node', 'npm', 'npx', 'pnpm', 'yarn', 'bun', 'deno',
  'docker', 'cargo', 'go', 'python', 'python3', 'pytest', 'make', 'tsc', 'vite', 'webpack',
])

// True when any word of the command, minus its directory, is a watched program.
export const isWatched = (command: string): boolean =>
  command
    .split(/[\s;&|()]+/)
    .some(word => WATCHED.has(word.replace(/^.*[\\/]/, '').replace(/\.(exe|cmd|bat)$/i, '')))

// Windows: `C:/x`, `C:\x` and the `/c/x` of Git Bash are all absolute; the last one is spelled as the system reads it.
const isAbsolute = (path: string): boolean => /^(\/|[A-Za-z]:[\\/])/.test(path)
const native = (path: string, cwd: string): string =>
  /^[A-Za-z]:/.test(cwd) ? path.replace(/^\/([A-Za-z])(?=\/|$)/, (_, drive: string) => `${drive.toUpperCase()}:`) : path

// True when the command detaches itself from the shell (`nohup`), so Claude Code makes no
// background task for it and the pane has to follow its log file instead.
export const isDetached = (command: string): boolean => /(^|[\s;&|(])nohup\s/.test(command)

const REDIRECT = /(?:^|[\s;&|)])(?:1?>>?|&>>?)\s*(?!&)([^\s&|;<>()]+)/g

/**
 * The file a detached command writes to: its last `>`, `>>` or `&>` target (not /dev/null),
 * else the `nohup.out` that nohup creates. A relative path is taken from `cwd`, or from the
 * folder of a `cd dir &&` before it. Null when the command is not detached.
 */
export const logFileOf = (command: string, cwd: string): string | null => {
  if (!isDetached(command)) return null
  const targets = [...command.matchAll(REDIRECT)].map(match => match[1]!.replace(/^["']|["']$/g, '')).filter(path => path !== '/dev/null')
  const file = targets.at(-1) ?? 'nohup.out'
  if (isAbsolute(file)) return native(file, cwd)
  const dir = /(?:^|[;&|]\s*)cd\s+("[^"]+"|'[^']+'|[^\s;&|]+)\s*(?:&&|;)/.exec(command)?.[1]?.replace(/^["']|["']$/g, '')
  const base = dir ? (isAbsolute(dir) ? native(dir, cwd) : `${cwd}/${dir}`) : cwd
  return `${base.replace(/[\\/]+$/, '')}/${file.replace(/^\.\//, '')}`
}
