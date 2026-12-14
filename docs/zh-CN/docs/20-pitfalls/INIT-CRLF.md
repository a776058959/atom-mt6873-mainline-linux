> 本文对应英文原文：[docs/20-pitfalls/INIT-CRLF.md](../../../../docs/20-pitfalls/INIT-CRLF.md)

# `init` 里一个 CR 值一小时

## 症状

`Run /init as init process` 是最后一行，紧接着：

```
Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00
```

`0x7f00` 是退出码 **127** 左移 8 位 —— 「命令未找到」。init 脚本自己的日志一行都没出现，
所以看起来像内核或 initramfs 坏了。

## 原因

脚本首行是 `#!/bin/busybox sh\r` 而不是 `#!/bin/busybox sh`。
内核把 `#!` 之后到 `\n` 之前的内容整体当解释器路径，于是它去 exec `sh\r`。
不存在 → 127 → panic。

任何把行尾规范成 CRLF 的编辑方式（Windows 编辑器、某些 Python `open(..., 'w')` 路径、
git 检出时的 `autocrlf`）都会悄悄引入这个问题。

## 修法

逐字节转换，然后在打包产物里校验：

```sh
python -c "p='init'; d=open(p,'rb').read().replace(b'\r\n', b'\n'); open(p,'wb').write(d)"
python - <<'PY'
b = open('path/to/initramfs.cpio','rb').read()
# 定位 'init' 条目并断言其正文里没有 0x0d
PY
```

注意 busybox **二进制**里合法地含有 `0x0d` 字节；只有脚本条目必须无 CR。

## 防护

让打包器在首行不完全是 `#!/bin/busybox sh\n` 时拒绝构建。检查很便宜，省一轮刷机。

相关的打包坑：`newc` cpio 的头是「110 字节 + namesize」**整体**对齐到 4 字节。
只对齐 `namesize` 会让第一个条目之后全部漂移，症状同样是「找不到 init」。
