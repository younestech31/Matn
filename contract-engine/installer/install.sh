#!/usr/bin/env bash
# تثبيت محلي (بلا جذر) لمحرّك العقود مع الواجهة الموحّدة على جهاز المستخدم.
set -euo pipefail

APP_NAME="contract-engine"
PREFIX="${PREFIX:-$HOME/.local}"
RUNTIME_DIR="${RUNTIME_DIR:-$PREFIX/lib/$APP_NAME}"
DATA_DIR="${DATA_DIR:-$HOME/.local/share/contract-engine}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$SRC_DIR/.." && pwd)"
VENV="$RUNTIME_DIR/venv"

echo "==> مجلد البرنامج: $RUNTIME_DIR"
echo "==> مجلد بيانات المكتب: $DATA_DIR"
mkdir -p "$RUNTIME_DIR" "$DATA_DIR"

echo "==> بيئة بايثون معزولة"
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python" -m pip install -r "$SRC_DIR/requirements.txt"

echo "==> تثبيت النواة"
"$VENV/bin/python" -m pip install -e "$SRC_DIR"

echo "==> التحقق من مكتبة القوالب الأصلية (manifest_matn.json + assets/templates/matn)"
"$VENV/bin/python" "$SRC_DIR/tools/build_matn_templates.py" --verify || {
  echo "خطأ: مكتبة قوالب مَتْن الأصلية غير مكتملة أو بصماتها لا تطابق البيان" >&2
  exit 1
}

echo "==> تثبيت القوالب المملوكة في مكتب البيانات"
if ! LIB_JSON=$("$VENV/bin/python" "$SRC_DIR/tools/cli.py" --data-dir "$DATA_DIR" library); then
  echo "خطأ: فشل تشغيل أداة تثبيت المكتبة (tools/cli.py library)" >&2
  exit 1
fi
echo "$LIB_JSON"
if ! echo "$LIB_JSON" | "$VENV/bin/python" -c 'import json, sys; r = json.load(sys.stdin); sys.exit(0 if r.get("installed", 0) > 0 else "خطأ: لم يُثبَّت أي قالب مملوكة — راجع assets/templates/matn")'; then
  echo "خطأ: مكتبة مَتْن فارغة بعد التثبيت — يُرفض إكمال التثبيت" >&2
  exit 1
fi

echo "==> بناء أو التحقق من حزمة الواجهة الموحّدة (web/dist/index.html)"
if [ -f "$ROOT_DIR/web/build_web.py" ]; then
  "$VENV/bin/python" "$ROOT_DIR/web/build_web.py" >/dev/null
elif [ -f "$SRC_DIR/desktop_runtime/web/dist/index.html" ]; then
  echo "   استخدام الحزمة المضمّنة: $SRC_DIR/desktop_runtime/web/dist/index.html"
else
  echo "خطأ: حزمة الواجهة الموحّدة غير موجودة (web/build_web.py أو desktop_runtime/web/dist/index.html)" >&2
  exit 1
fi

echo "==> التحقق من توفر Qt WebEngine للواجهة الموحّدة"
"$VENV/bin/python" -c "from PySide6.QtWebEngineWidgets import QWebEngineView; from PySide6.QtWebChannel import QWebChannel" >/dev/null

echo "==> أمر التشغيل (الواجهة الموحّدة web_main.py)"
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/$APP_NAME" <<LAUNCH
#!/usr/bin/env bash
exec "$VENV/bin/python" "$SRC_DIR/apps/desktop/web_main.py" --data-dir "$DATA_DIR" "\$@"
LAUNCH
chmod +x "$PREFIX/bin/$APP_NAME"

echo "==> قائمة التطبيقات"
mkdir -p "$PREFIX/share/applications"
sed -e "s|@EXEC@|$PREFIX/bin/$APP_NAME|g" -e "s|@ICON@|utilities-terminal|g" \
  "$SRC_DIR/installer/contract-engine.desktop" > "$PREFIX/share/applications/$APP_NAME.desktop"

cat <<DONE

تم. شغّل:  $APP_NAME
بيئة التشغيل في: $RUNTIME_DIR
بيانات المكتب في: $DATA_DIR
لإزالة البرنامج دون المساس ببيانات المكتب، احذف:
  $RUNTIME_DIR و $PREFIX/bin/$APP_NAME و $PREFIX/share/applications/$APP_NAME.desktop
(تبقى قاعدة البيانات والأرشيف والنسخ الاحتياطية محفوظة داخل $DATA_DIR)
DONE
