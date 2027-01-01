#!/usr/bin/env python3
"""把一期 JSON 加入站点并重新生成。
用法: python3 add_issue.py path/to/issue.json [--force] [--allow-duplicates]
      cat issue.json | python3 add_issue.py - [--force] [--allow-duplicates]
URL 与 UE 日报或每日精选已有内容重复时默认拒绝。
同日期已存在时默认拒绝,加 --force 覆盖。校验失败不会写入任何文件。
"""
import json, sys, shutil
from pathlib import Path
import build


def main():
    args = [a for a in sys.argv[1:] if a not in ("--force", "--allow-duplicates")]
    force = "--force" in sys.argv[1:]
    if len(args) != 1:
        sys.exit(__doc__)
    raw = sys.stdin.read() if args[0] == "-" else Path(args[0]).read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        sys.exit(f"[错误] 不是有效 JSON:{e}")
    errs = build.validate(data)
    if errs:
        sys.exit("[错误] 校验失败:\n  - " + "\n  - ".join(errs))
    dest = build.ISSUES_DIR / f'{data["date"]}.json'
    if dest.exists() and not force:
        sys.exit(f"[错误] {dest.name} 已存在;确认覆盖请加 --force")
    dups = build.find_cross_duplicates(data, "issues", build.ISSUES_DIR, build.PICKS_DIR)
    if dups:
        message = "\n  - ".join(f"《{t}》{u} 已在 {where} 收录" for t, u, where in dups)
        if "--allow-duplicates" not in sys.argv[1:]:
            sys.exit("[错误] 与已有内容重复,未写入(换一条,或确认要保留请加 --allow-duplicates):\n  - " + message)
        print("[警告] 与已有内容重复(已按 --allow-duplicates 放行):\n  - " + message)
    build.ISSUES_DIR.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入 {dest}")
    build.main()


if __name__ == "__main__":
    main()
