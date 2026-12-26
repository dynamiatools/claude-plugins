// ms-workspace is a Python script. Windows does not read its `#!` line, so there it is started through python3,
// the same interpreter hooks.json needs.
export function launch(argv: string[]): string[] {
  return /^([A-Za-z]:[\\/]|\\\\)/.test(argv[0] ?? '') ? ['python3', ...argv] : argv
}
