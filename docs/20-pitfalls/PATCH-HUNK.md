# Do not hand-edit hunk headers in a new-file patch

## Symptom

After editing the body of a `new file mode` patch, `git apply` refuses it:

```
error: corrupt patch at .../0100-soc-mediatek-mt6873-dvfsrc-probe-v6.18.patch:605
```

## Cause

A new-file patch starts with

```
@@ -0,0 +1,538 @@
```

The `538` is the exact number of lines the file will have. Editing the body
without recomputing it leaves the count wrong, and `git apply` reports the
error at the **end of the file**, not at the edit site — which points you at
the wrong place.

Incrementing the number by hand does not converge: after adding lines the
count was 538 → 559 → 561, each guess still wrong, because blank lines and
the trailing-newline rule also count.

## Correct flow

1. Apply the patch to a pristine tree so the real source file exists.
2. Edit the **source file** (not the patch).
3. Regenerate the hunk from the file:

```python
src = open(path, 'rb').read().decode()
lines = src.split('\n')
n = len(lines) - 1 if lines[-1] == '' else len(lines)
hunk = '@@ -0,0 +1,%d @@\n' % n + ''.join('+' + l + '\n' for l in lines[:n])
```

4. Splice it back with the unchanged `diff --git` / `--- /dev/null` /
   `+++ b/...` header lines.
5. `git apply --check` before committing.

## Also

- Keep the file LF-only; a CRLF patch is itself a corruption vector (see
  `INIT-CRLF.md` for the same root cause in a different place).
- `git diff --check` in CI catches trailing whitespace, not hunk arithmetic,
  so the `--check` step in the workflow is necessary but not sufficient.
