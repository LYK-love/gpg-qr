# gpg-qr

[中文](README.md) | [English](README.en.md)

`gpg-qr` 是一个离线 CLI 工具，用于把 GPG/OpenPGP 私钥转换成适合打印的二维码，并把设备扫码得到的文本分片重组成完整密钥。

Convert GPG private keys to QR images for paper backup and recovery.

<img src="docs/assets/demo-qrs/demo-privatekey.001-of-001.png" alt="demo qr" width="220" />

上面这张 [demo QR](docs/assets/demo-qrs/demo-privatekey.001-of-001.png) 对应的是这个 [demo `.asc` 文件](docs/assets/demo-privatekey.asc)。仓库里还附带了 [demo payloads](docs/assets/demo-payloads)，用来模拟“设备扫码后得到的文本分片”。它们都只是公开演示用的合成数据。

这个项目是为了方便把 private key 保存到纸张上。之所以有人会选择纸质备份，一个常见原因是：妥善保存的纸张寿命往往远长于磁盘、磁带、U 盘等存储介质。关于为什么要把密钥材料保存到纸上，可以参考 [paperkey](https://github.com/dmshaw/paperkey)。

但如果只是把 armored private key 文本直接打印到纸上，后续再导回电脑会很麻烦：要么依赖 OCR 设备或在线服务，带来识别错误和潜在的数据泄露风险；要么只能靠人眼去辨认和录入超长字符串，实际非常不方便。这个项目的作用，就是把 private key 转成更适合打印到纸上、也更适合之后由设备扫码恢复的二维码。

最短 demo：

```bash
rm -rf /tmp/demo-qrs
gpg-qr encode --input ./docs/assets/demo-privatekey.asc --output /tmp/demo-qrs
# ./docs/assets/demo-payloads 是模拟“设备扫码后得到的文本分片”的示例目录
gpg-qr assemble --input ./docs/assets/demo-payloads --output /tmp/demo-restored.asc --output-format armor
diff -u ./docs/assets/demo-privatekey.asc /tmp/demo-restored.asc
```

运行完后，`/tmp/demo-qrs` 里就是可供显示或打印的二维码图片；你可以把它们显示在屏幕上或打印到纸上，再用设备扫码。
扫码得到的文本本身是 JSON；`demo payloads` 或 `payload-001.txt` 这类文件里保存的就是这些 JSON 文本分片。
这里的 `assemble` 读取的是扫码文本分片示例，不是 QR 图片文件本身。
如果 `diff` 没有输出，就表示“`.asc -> QR -> 扫码文本分片 -> .asc`”这条恢复链路的结果完全一致。

Note:
`manifest.json` 是可选的校验文件；重组私钥时只需要扫码得到的文本分片。
如果一把 key 对应多张二维码，文本分片不需要按顺序命名或排列；只要同一组分片完整存在，工具会按内部的分片编号自动重组。
如果这些二维码图片或导出的 PDF 只是为了打印到纸上，打印完成后应尽快把电脑里的图片、PDF 和其他中间文件删除，不要长期保留。

## 功能

- 支持 ASCII Armor 私钥输入与输出
- 支持二进制私钥输入与输出
- 自动分片，将较大的私钥拆成多张二维码 PNG
- 把设备扫码得到的文本分片重组成完整密钥
- 可选生成 `manifest.json`，用于记录 SHA-256、原始大小和分片数量
- 提供 `inspect` 和 `verify` 子命令，方便核验扫码文本分片
- 提供 `export-pdf` 子命令，用于生成可打印的冷备份 PDF
- 支持 `-h`/`--help` 查看主命令和子命令帮助

## 环境要求

- Python 3.11+

## 安装

在项目根目录执行：

```bash
python -m pip install -e .
```

安装后会自动带上运行所需的 Python 依赖。

安装后可直接使用命令：

```bash
gpg-qr -h
```

如果不安装，也可以这样运行：

```bash
PYTHONPATH=src python -m gpg_qr -h
```

## 常用命令

编码：

```bash
gpg-qr encode --input privatekey.asc --output ./qrs
```

重组：

```bash
gpg-qr assemble --input ./scanned-payloads --output restored.key
```

导出打印用 PDF：

```bash
gpg-qr export-pdf --input ./qrs --output ./backup.pdf --manifest ./qrs/manifest.json --title "GPG Cold Backup" --page-size a4
```

脚本化查看扫码文本元数据：

```bash
gpg-qr inspect --input ./scanned-payloads --json
```

## 测试

执行单元测试：

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions 会在 push 和 pull request 时自动执行测试。

完整演示与人工验证流程见 [docs/workflow.md](docs/workflow.md)。
容量与分片说明见 [docs/capacity.md](docs/capacity.md)。
命令帮助可直接查看 `gpg-qr -h`。
版本信息可查看 `gpg-qr --version`。

## License

本项目使用 MIT License，详见 [LICENSE](LICENSE)。

本项目由 AI 和人类共同编写。
