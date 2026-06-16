"""ClipCache Updater — replaces the old exe with the new one.

Usage:
    1. Extract the update zip to your ClipCache installation directory.
    2. You should see: ClipCache.exe (old), ClipCache_Updater.exe, ClipCache_new.exe
    3. Run ClipCache_Updater.exe — it will replace the old exe with the new one.
"""

import os
import sys
import subprocess
import time
from pathlib import Path

EXE_NAME = "ClipCache.exe"
NEW_EXE_NAME = "ClipCache_new.exe"
BACKUP_SUFFIX = ".old"


def find_app_dir() -> Path:
    """Find the directory where ClipCache.exe lives."""
    updater_dir = Path(sys.executable).parent
    if (updater_dir / EXE_NAME).exists() or (updater_dir / NEW_EXE_NAME).exists():
        return updater_dir
    parent = updater_dir.parent
    if (parent / EXE_NAME).exists() or (parent / NEW_EXE_NAME).exists():
        return parent
    return updater_dir


def kill_clipcache():
    """Kill all running ClipCache processes."""
    try:
        result = subprocess.run(
            ["taskkill", "/F", "/IM", EXE_NAME],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            print(f"  -> 已关闭正在运行的 ClipCache")
        else:
            print(f"  -> ClipCache 未在运行，无需关闭")
    except subprocess.TimeoutExpired:
        print(f"  [!] 关闭进程超时")
    except FileNotFoundError:
        print("  [!] 无法执行 taskkill 命令")


def wait_for_process_exit(timeout: int = 5) -> bool:
    """Wait for ClipCache process to fully exit."""
    for _ in range(timeout * 10):
        result = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}"],
            capture_output=True, text=True
        )
        if EXE_NAME.lower() not in result.stdout.lower():
            return True
        time.sleep(0.1)
    return False


def clean_old_backups(app_dir: Path):
    """Remove any .old backup files from previous updates."""
    for f in app_dir.glob(f"{EXE_NAME}{BACKUP_SUFFIX}*"):
        try:
            f.unlink()
            print(f"  -> 已清理旧备份: {f.name}")
        except OSError:
            pass


def perform_update():
    """Main update logic."""
    app_dir = find_app_dir()
    old_exe = app_dir / EXE_NAME
    new_exe = app_dir / NEW_EXE_NAME
    backup_exe = app_dir / f"{EXE_NAME}{BACKUP_SUFFIX}"

    print(f"  更新目录: {app_dir}")
    print()

    # Verify new exe exists
    if not new_exe.exists():
        print("  [!] 错误: 找不到 ClipCache_new.exe")
        print("  [!] 请确保将更新包中的文件全部解压到此目录")
        print()
        return False

    # Step 1: Kill running ClipCache
    print("  [1/5] 关闭 ClipCache...")
    kill_clipcache()

    # Step 2: Wait for process to exit
    print("  [2/5] 等待进程退出...")
    if not wait_for_process_exit():
        print("  [!] 警告: 进程可能未完全退出，尝试继续...")
    else:
        print("  -> 进程已退出")

    # Step 3: Remove old backup if exists
    print("  [3/5] 清理旧备份...")
    if backup_exe.exists():
        try:
            backup_exe.unlink()
            print(f"  -> 已删除旧备份: {backup_exe.name}")
        except OSError:
            print(f"  [!] 无法删除旧备份，尝试覆盖...")

    # Step 4: Rename old exe → backup, rename new exe → ClipCache.exe
    print("  [4/5] 替换文件...")
    if old_exe.exists():
        try:
            old_exe.rename(backup_exe)
            print(f"  -> 旧版本已备份为: {backup_exe.name}")
        except OSError as e:
            print(f"  [!] 备份旧版本失败: {e}")
            print("  [!] 尝试直接覆盖...")
            try:
                old_exe.unlink()
            except OSError:
                print("  [!] 无法替换文件，请手动关闭 ClipCache 后重试")
                return False

    try:
        new_exe.rename(old_exe)
        print(f"  -> 新版本已就位: {old_exe.name}")
    except OSError as e:
        print(f"  [!] 替换失败: {e}")
        return False

    # Step 5: Launch new ClipCache
    print("  [5/5] 启动新版本...")
    try:
        subprocess.Popen([str(old_exe)], cwd=str(app_dir))
        print("  -> ClipCache 已启动!")
    except OSError as e:
        print(f"  [!] 启动失败: {e}")
        print(f"  [!] 请手动运行: {old_exe}")

    # Clean up backup after successful launch
    time.sleep(1)
    clean_old_backups(app_dir)

    return True


def main():
    print()
    print("  ====================================")
    print("    黏黏 ClipCache 更新器")
    print("  ====================================")
    print()

    success = perform_update()

    print()
    if success:
        print("  更新成功!")
    else:
        print("  更新失败，请检查错误信息")

    print()
    input("  按回车键退出...")
    print()


if __name__ == "__main__":
    main()
