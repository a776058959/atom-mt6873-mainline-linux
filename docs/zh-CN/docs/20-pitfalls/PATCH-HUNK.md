> 本文对应英文原文：[docs/20-pitfalls/PATCH-HUNK.md](../../../../docs/20-pitfalls/PATCH-HUNK.md)

# 不要手改 new-file 补丁的 hunk 头

## 症状

改了 `new file mode` 补丁的正文之后，`git apply` 拒绝：

```
error: corrupt patch at .../0100-soc-mediatek-mt6873-dvfsrc-probe-v6.18.patch:605
```

## 原因

new-file 补丁开头是

```
@@ -0,0 +1,538 @@
```

这个 `538` 是文件最终的行数。改了正文却不重算它，计数就是错的，
而 `git apply` 报错的位置在**文件末尾**，不是改动处 —— 于是你会去看错的地方。

手改数字也收敛不了：加完行之后计数依次试过 538 → 559 → 561，每次仍然不对，
因为空行和「末尾换行」规则也算在内。

## 正确流程

1. 先把补丁应用到干净的树上，让真实源文件存在。
2. 编辑**源文件**（不是补丁）。
3. 从文件重新生成 hunk：

```python
src = open(path, 'rb').read().decode()
lines = src.split('\n')
n = len(lines) - 1 if lines[-1] == '' else len(lines)
hunk = '@@ -0,0 +1,%d @@\n' % n + ''.join('+' + l + '\n' for l in lines[:n])
```

4. 连同未改动的 `diff --git` / `--- /dev/null` / `+++ b/...` 头行拼回去。
5. 提交前跑 `git apply --check`。

## 另外

- 文件必须是纯 LF；CRLF 补丁本身就是一种损坏来源（与 `INIT-CRLF.md` 同一个根因，只是换了地方）。
- CI 里的 `git diff --check` 只抓行尾空白，不抓 hunk 算术，所以工作流里那步 `--check` 是必要的，
  但不充分。
