"""利用者を追加する（同じ名前があればパスワードを変える）。

    python tools/add_user.py <利用者名>           # パスワードは画面に出さずに聞く
    BUCKET=<バケット名> python tools/add_user.py <利用者名>   # 公開しているサービスの利用者（Cloud Storage に書く）

    python tools/add_user.py <利用者名> --admin   # 管理画面を開ける利用者にする

保存するのはパスワードのハッシュだけ。BUCKET が無ければ手元の ./data/auth/users.json に書く。
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shogi_coach import auth, storage  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--admin"]
    admin = "--admin" in sys.argv or None
    if len(args) != 1:
        sys.exit(__doc__)
    pw = getpass.getpass("パスワード: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    try:
        auth.add_user(args[0], pw, admin=admin)
    except ValueError as e:
        sys.exit(str(e))
    print(f"{args[0]} を{"管理者として" if admin else ""}登録しました（保存先: {storage.where()}/{auth.USERS}）")
