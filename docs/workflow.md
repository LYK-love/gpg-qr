# 验证工作流

[中文](workflow.md) | [English](workflow.en.md)

本文档演示如何生成测试用 GPG 密钥、转换成二维码、再恢复并验证。

## 前提

- 已安装 `gpg`
- 已安装本项目
- 可用 `diff` 或 `cmp`

如果尚未安装本项目：

```bash
cd /path/to/gpg-qr
python -m pip install -e .
```

## 1. 生成测试密钥

下面的命令会用批处理模式生成一个仅用于测试的密钥对：

```bash
cat > /tmp/gpg-qr-batch.txt <<'EOF'
%no-protection
Key-Type: RSA
Key-Length: 2048
Subkey-Type: RSA
Subkey-Length: 2048
Name-Real: gpg-qr test
Name-Email: gpg-qr-test@example.com
Expire-Date: 0
EOF

gpg --batch --generate-key /tmp/gpg-qr-batch.txt
```

查看刚生成的密钥：

```bash
gpg --list-secret-keys --keyid-format long
```

记下输出中的 long key ID，或直接记下 fingerprint：

```text
sec   rsa2048/43E1CB346FDB1D22 2026-03-14 [SC]
      0A5D68CCA2E80D15D70DA4E243E1CB346FDB1D22
uid                 [ultimate] gpg-qr test <gpg-qr-test@example.com>
```

- `43E1CB346FDB1D22` 是 long key ID
- `0A5D68CCA2E80D15D70DA4E243E1CB346FDB1D22` 是 fingerprint

## 2. 导出 ASCII Armor 私钥

```bash
gpg --export-secret-keys --armor FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.asc
```

确认文件内容是 ASCII Armor：

```bash
head -n 5 /tmp/privatekey.asc
```

## 3. 将私钥转换成二维码

```bash
mkdir -p /tmp/gpg-qr-images
gpg-qr encode --input /tmp/privatekey.asc --output /tmp/gpg-qr-images --write-manifest
```

`manifest.json` 只是可选校验文件；只保留二维码图片也可以恢复。多张二维码也不需要按顺序命名或排序。

如果私钥较大，输出目录里会有多张二维码，例如：

```bash
ls -1 /tmp/gpg-qr-images
```

## 4. 从二维码恢复私钥

```bash
gpg-qr decode --input /tmp/gpg-qr-images --output /tmp/restored.asc --output-format armor --manifest /tmp/gpg-qr-images/manifest.json
```

没有 `manifest.json` 时也可以直接恢复：

```bash
gpg-qr decode --input /tmp/gpg-qr-images --output /tmp/restored.asc --output-format armor
```

## 5. 验证恢复结果

直接做文本比对：

```bash
diff -u /tmp/privatekey.asc /tmp/restored.asc
```

也可以用 `cmp` 做二进制级别比对：

```bash
cmp /tmp/privatekey.asc /tmp/restored.asc
```

也可以直接让项目自己验证：

```bash
gpg-qr verify --input /tmp/gpg-qr-images --key /tmp/privatekey.asc --manifest /tmp/gpg-qr-images/manifest.json
```

如果你要做打印冷备份，可以继续导出 PDF：

```bash
gpg-qr export-pdf --input /tmp/gpg-qr-images --output /tmp/gpg-qr-backup.pdf --manifest /tmp/gpg-qr-images/manifest.json --title "GPG Cold Backup"
```

## 6. 二进制格式验证

如果你想验证二进制导出与恢复：

```bash
gpg --export-secret-keys FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.gpg
mkdir -p /tmp/gpg-qr-binary-images
gpg-qr encode --input /tmp/privatekey.gpg --input-format binary --output /tmp/gpg-qr-binary-images
gpg-qr decode --input /tmp/gpg-qr-binary-images --output /tmp/restored.gpg --output-format binary
cmp /tmp/privatekey.gpg /tmp/restored.gpg
```

## 注意事项

- `%no-protection` 会生成没有口令保护的测试密钥，仅适合本地临时验证
- 不要用真实生产私钥做公开截图或分享二维码
- 私钥通常较大，生成多张二维码是正常现象
