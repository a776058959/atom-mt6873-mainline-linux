# A single CR in `init` costs an hour

## Symptom

`Run /init as init process` is the last line, immediately followed by:

```
Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00
```

`0x7f00` is exit code **127** shifted left by 8 — "command not found". Not a
single line of the init script's own logging appears, so it looks like the
kernel or the initramfs is broken.

## Cause

The script started with `#!/bin/busybox sh\r` instead of `#!/bin/busybox sh`.
The kernel takes everything after `#!` up to `\n` as the interpreter path, so
it tries to exec `sh\r`. That does not exist → 127 → panic.

Editing a shell script with a tool that normalises line endings to CRLF
(Windows editors, some Python `open(..., 'w')` paths, git `autocrlf` on
checkout) introduces this silently.

## Fix

Byte-level conversion, then verify inside the packed archive:

```sh
python -c "p='init'; d=open(p,'rb').read().replace(b'\r\n', b'\n'); open(p,'wb').write(d)"
python - <<'PY'
b = open('path/to/initramfs.cpio','rb').read()
# locate the 'init' entry and assert 0x0d does not appear in its body
PY
```

Note the busybox **binary** legitimately contains `0x0d` bytes; only the
script entry must be CR-free.

## Guard

Make the packer refuse to build when the first line is not exactly
`#!/bin/busybox sh\n`. Cheap check, saves a flash cycle.

Related packaging trap: the `newc` cpio header is `110 bytes + namesize`
aligned as a whole to 4 bytes. Aligning only `namesize` makes every entry
after the first drift, and the symptom is again "init not found".
