# 验证工作流

[中文](workflow.md) | [English](workflow.en.md)

本文档演示如何生成测试用 GPG 密钥、转换成二维码、显示在屏幕上或打印出来、扫码得到文本分片，再重组并验证。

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
head -n 5 /tmp/privatekey.asc
```

## 3. 将私钥转换成二维码

```bash
mkdir -p /tmp/gpg-qr-images
gpg-qr encode --input /tmp/privatekey.asc --output /tmp/gpg-qr-images --write-manifest
ls -1 /tmp/gpg-qr-images
```

`manifest.json` 只是可选校验文件。

## 4. 在屏幕上显示或打印二维码

你可以直接把生成的二维码图片显示在电脑屏幕上，也可以再打印到纸上。对于人工端到端测试来说，用手机扫描屏幕上的二维码就是完全有效的验证方式。
如果这些图片或后续导出的 PDF 只是为了打印到纸上，打印完成后应尽快从电脑中删除，不要长期保留。

## 5. 用设备扫描二维码

下一步使用手机、电脑或其他设备的扫码功能，逐张扫描这些二维码，并把每次扫描得到的文本分别保存下来。
这些扫码结果本身是 JSON 文本；像 `payload-001.txt` 这样的文件，保存的就是每次扫码得到的一段 JSON。

例如，把每一段扫码文本各自保存成一个文件：

```text
/tmp/scanned-payloads/
├── payload-001.txt
├── payload-002.txt
└── payload-003.txt
```

这些文本分片不需要按顺序命名；只要同一组分片完整存在即可。

## 6. 重组私钥

```bash
gpg-qr assemble --input /tmp/scanned-payloads --output /tmp/restored.asc --output-format armor --manifest /tmp/gpg-qr-images/manifest.json
```

没有 `manifest.json` 时：

```bash
gpg-qr assemble --input /tmp/scanned-payloads --output /tmp/restored.asc --output-format armor
```

## 7. 验证结果

```bash
diff -u /tmp/privatekey.asc /tmp/restored.asc
cmp /tmp/privatekey.asc /tmp/restored.asc
gpg-qr verify --input /tmp/scanned-payloads --key /tmp/privatekey.asc --manifest /tmp/gpg-qr-images/manifest.json
```

如果要做打印冷备份 PDF：

```bash
gpg-qr export-pdf --input /tmp/gpg-qr-images --output /tmp/gpg-qr-backup.pdf --manifest /tmp/gpg-qr-images/manifest.json --title "GPG Cold Backup"
```

## 8. 二进制格式验证

```bash
gpg --export-secret-keys FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.gpg
mkdir -p /tmp/gpg-qr-binary-images
gpg-qr encode --input /tmp/privatekey.gpg --input-format binary --output /tmp/gpg-qr-binary-images
gpg-qr assemble --input /tmp/scanned-payloads-binary --output /tmp/restored.gpg --output-format binary
cmp /tmp/privatekey.gpg /tmp/restored.gpg
```

## 注意事项

- `%no-protection` 会生成没有口令保护的测试密钥，仅适合本地临时验证
- 不要用真实生产私钥做公开截图或分享二维码
- 如果二维码图片、PDF 或导出的私钥文件只是中间产物，用完后应及时删除
- 私钥通常较大，生成多张二维码是正常现象
