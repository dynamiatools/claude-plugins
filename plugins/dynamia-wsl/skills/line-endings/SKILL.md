---
name: line-endings
description: Finds and fixes CRLF versus LF line endings, bad git autocrlf settings, missing .gitattributes and lost executable bits when a repo is touched from both Windows and WSL. Use when a shell script fails with "bad interpreter" or ^M, git shows every line as changed, or file modes flip. Triggers on prompts like "el script falla con ^M", "git dice que todo cambio" or "arregla los saltos de linea".
---

# Line endings and file modes

## Recognize it

- `bash\r: No such file or directory`, or `/bin/bash^M: bad interpreter`: a script has CRLF.
- `git diff` shows every line changed, or `git status` lists files nobody edited: autocrlf or an editor on Windows rewrote the endings.
- Files that lose `chmod +x` or show a mode change in `git diff`: the repo lives under `/mnt/c`, or `core.fileMode` differs between the two sides.

## Steps

1. **Inspect, read-only**: `git ls-files --eol | awk '{print $1, $2}' | sort | uniq -c` shows index and working-tree endings (`i/lf w/crlf` is a mismatch). `file script.sh` says "with CRLF line terminators". `git config --show-origin --get-all core.autocrlf` shows where the setting comes from.
2. **Decide the policy with the user**. Recommended: LF in the repo and in WSL, enforced by a `.gitattributes` in the repo so it does not depend on each machine:
   ```
   * text=auto eol=lf
   *.sh text eol=lf
   *.bat text eol=crlf
   *.cmd text eol=crlf
   *.ps1 text eol=crlf
   ```
   Binary files: add `*.png binary` style lines if git guesses wrong.
3. **Set the WSL side**: `git config --global core.autocrlf input` (convert CRLF to LF on commit, never the other way). On the Windows side `core.autocrlf` should not be `true` for a repo that has the `.gitattributes` above; tell the user, do not edit their Windows config.
4. **Fix the files** only after the user confirms, because it rewrites many files:
   - one script: `sed -i 's/\r$//' file` or `dos2unix file` if installed;
   - the whole repo after adding `.gitattributes`: `git add --renormalize .` and review `git diff --cached --stat` before committing. The commit is a separate, confirmed step.
5. **Modes**: if `chmod` does not stick under `/mnt/c`, the clean fix is to keep the repo in `~` (see `paths`). Otherwise the drive needs the `metadata` option in `/etc/wsl.conf` `[automount] options="metadata"` (needs `wsl.exe --shutdown`; see `config`). Setting `git config core.fileMode false` hides the noise but stops git from tracking the executable bit: say so.
6. **Report** how many files were affected, what changed and what was not committed.

## Notes

- Never rewrite endings in binary files or generated folders (`node_modules`, `build`, `.git`).
- `.bat` and `.cmd` must stay CRLF; Windows can misread them with LF.
- A UTF-8 BOM at the start of a script also breaks the shebang: `head -c3 file | xxd` shows `efbbbf`; remove it with `sed -i '1s/^\xEF\xBB\xBF//' file`.
