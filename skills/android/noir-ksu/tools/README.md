# noir-ksu helpers

从 NOIR `report.json` 提取域名并安全打包 KSU/Magisk 模块目录。

## 脚本

| 脚本 | 用途 |
|------|------|
| `audit_to_domains.py` | 从 `apps[].endpoints` 提取主机名；默认丢弃 IP；去重；可选排除名单；输出 domains + evidence CSV |
| `verify_module_scripts.py` | 路径穿越/符号链接逃逸检查；有 bash 时对 `*.sh` 跑 `bash -n`；密钥类文件名告警 |
| `make_module_zip.py` | 目录 → zip；保留相对符号链接；不覆盖 `--template`；可继承模板条目顺序 |

## 快检

```bash
python3 audit_to_domains.py --report report.json --out domains.txt \
  --evidence evidence.csv --exclude-file domains-functional.txt

python3 verify_module_scripts.py ./module-dir
python3 make_module_zip.py --module-dir ./module-dir --out out.zip --template old.zip
python3 make_module_zip.py --selftest
```

不包含用户 hosts 全文、不包含 43MB 模板本体、不发送遥测。
