#!/usr/bin/env bash
# تثبيت محلي (بلا جذر) لمحرّك العقود على جهاز المستخدم.
set -euo pipefail

APP_NAME="contract-engine"
PREFIX="${PREFIX:-$HOME/.local}"
DATA_DIR="${DATA_DIR:-$HOME/.local/share/contract-engine}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$DATA_DIR/venv"

echo "==> مجلد البيانات: $DATA_DIR"
mkdir -p "$DATA_DIR"

echo "==> بيئة بايثون معزولة"
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python" -m pip install -r "$SRC_DIR/requirements.txt"

echo "==> تثبيت النواة"
"$VENV/bin/python" -m pip install -e "$SRC_DIR"

echo "==> تثبيت المكتبة (17 قالبًا) والتحقق الحرفي"
"$VENV/bin/python" "$SRC_DIR/tools/verify_library.py" >/dev/null || {
  echo "   تحذير: بعض القوالب غير موجودة في assets/templates/source"; }
"$VENV/bin/python" "$SRC_DIR/tools/cli.py" --data-dir "$DATA_DIR" library >/dev/null

echo "==> أمر التشغيل"
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/$APP_NAME" <<LAUNCH
#!/usr/bin/env bash
exec "$VENV/bin/python" "$SRC_DIR/apps/desktop/main.py" --data-dir "$DATA_DIR" "\$@"
LAUNCH
chmod +x "$PREFIX/bin/$APP_NAME"

echo "==> قائمة التطبيقات"
mkdir -p "$PREFIX/share/applications"
sed -e "s|@EXEC@|$PREFIX/bin/$APP_NAME|g" -e "s|@ICON@|utilities-terminal|g" \
  "$SRC_DIR/installer/contract-engine.desktop" > "$PREFIX/share/applications/$APP_NAME.desktop"

cat <<DONE

تم. شغّل:  $APP_NAME
البيانات في: $DATA_DIR
(أزل التثبيت بحذف $DATA_DIR و $PREFIX/bin/$APP_NAME)
DONE
